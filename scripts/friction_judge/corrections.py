"""Turn repeated owner corrections into eval cases (issue #8207).

A cue list cannot find corrections: over 30 days it matched none of the messages the owner
typed. So the split is: this module finds the typed messages and counts, and the judge
agent labels each one.

    uv run --frozen python -m scripts.friction_judge.corrections collect --run-dir DIR
    uv run --frozen python -m scripts.friction_judge.corrections report --run-dir DIR
        --labels FILE [--transcript PATH --since ISO]
    uv run --frozen python -m scripts.friction_judge.corrections runs --case NAME
        --result FILE [--result FILE]

``collect`` writes ``corrections.json`` into the run directory: each message a person typed in
the window, with the agent text before it. The file is private to the host. ``report`` reads
the judge's labels and lists each correction that repeats in two or more sessions, with the
eval cases under ``evals/corrections/`` that cover it. ``runs`` counts the host results of a new
case into the ``runs`` object of its ``provenance.json``, so no one types a count or a cost.

A label is ``{"id": "c1", "correction": false}`` or ``{"id": "c1", "correction": true,
"key": "kebab-key", "rule": "one sentence"}``. ``rule`` is the behavior the owner asked for,
in the judge's words: it can reach a public file, so ``report`` refuses one that quotes the
message.

EXIT CODES (ADR-035):
    0 - Success. For ``report``: every repeated correction has a case.
    1 - Logic: ``report`` found a repeated correction with no case, a label breaks its contract,
        or ``runs`` read a result that is partial or holds a run that did not finish.
    2 - Usage or configuration: a missing or unreadable file.
    3 - External: no source of typed messages could be read.
"""

from __future__ import annotations

import argparse
import json
import mmap
import os
import re
import sqlite3
import sys
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.eval.skill_cases import CaseTreeError, load_case
from scripts.failure_classifier import redact_text
from scripts.friction_judge.filing import private_file
from scripts.friction_judge.sources import iso_z
from scripts.friction_judge.transcripts import (
    TranscriptsUnavailableError,
    is_eval_session,
    iter_records,
    run_tokens,
    transcript_files,
)

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator

REPO_ROOT = Path(__file__).resolve().parents[2]
CASES_ROOT = REPO_ROOT / "evals" / "corrections"
CONFIG = REPO_ROOT / ".project-toolkit" / "operations" / "friction-judge" / "config.json"
T3_STORE = Path.home() / ".t3" / "userdata" / "statev2.sqlite"
KEY_TAG = "correction:"
KEY_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
REPEAT_SESSIONS = 2
WINDOW_DAYS = 30
CONTEXT_MESSAGES = 3
MAX_TEXT = 2000
_TYPED_MARK = re.compile(rb'"promptSource"\s*:\s*"typed"')
# A rule that shares this many words in a row with the message is a quote of it.
QUOTE_WORDS = 6

_T3_TYPED = """
SELECT m.thread_id, m.created_at, json_extract(m.payload_json, '$.text')
FROM orchestration_v2_projection_messages AS m
JOIN orchestration_v2_projection_threads AS t ON t.thread_id = m.thread_id
JOIN projection_projects AS p ON p.project_id = t.project_id
WHERE m.role = 'user' AND json_extract(m.payload_json, '$.createdBy') = 'user'
  AND m.created_at >= ? AND m.created_at < ? AND p.title = ?
ORDER BY m.created_at
"""
_T3_BEFORE = """
SELECT json_extract(payload_json, '$.text')
FROM orchestration_v2_projection_messages
WHERE thread_id = ? AND role = 'assistant' AND created_at < ?
ORDER BY created_at DESC LIMIT ?
"""


class CorrectionsError(Exception):
    """A step cannot continue. ``code`` is the exit code."""

    def __init__(self, message: str, code: int) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class Turn:
    """One message a person typed, with the agent text before it."""

    source: str
    session: str
    timestamp: str
    text: str
    before: list[str]


def _clip(text: str) -> str:
    return redact_text(text)[:MAX_TEXT]


def t3_turns(store: Path, project: str, since: str, until: str) -> list[Turn]:
    """Messages typed in T3 Code threads of ``project``. The store is opened read-only.

    Returns:
        The typed messages, oldest first.

    Raises:
        CorrectionsError: The store is absent or cannot be read.
    """
    if not store.is_file():
        message = f"no T3 store at {store}"
        raise CorrectionsError(message, 3)
    try:
        db = sqlite3.connect(f"{store.resolve().as_uri()}?mode=ro", uri=True, timeout=10)
        try:
            rows = db.execute(_T3_TYPED, (since, until, project)).fetchall()
            return [
                Turn(
                    source="t3",
                    session=str(thread),
                    timestamp=stamp,
                    text=_clip(text or ""),
                    before=[
                        _clip(row[0] or "")
                        for row in reversed(
                            db.execute(_T3_BEFORE, (thread, stamp, CONTEXT_MESSAGES)).fetchall()
                        )
                    ],
                )
                for thread, stamp, text in rows
            ]
        finally:
            db.close()
    except sqlite3.Error as exc:
        message = f"cannot read the T3 store: {exc}"
        raise CorrectionsError(message, 3) from exc


def _text(record: dict[str, Any]) -> str:
    message = record.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return ""
    blocks = (b.get("text") for b in content if isinstance(b, dict) and b.get("type") == "text")
    return "\n".join(b for b in blocks if isinstance(b, str))


def _typed(record: dict[str, Any]) -> bool:
    # Claude Code marks a terminal prompt "typed". A T3 prompt reads "sdk" whether a person or
    # an agent wrote it, so those come from the T3 store.
    return (
        record.get("type") == "user"
        and record.get("promptSource") == "typed"
        and "forkedFrom" not in record
    )


def _may_hold_typed(path: Path) -> bool:
    # Transcripts reach gigabytes and few hold a typed message, so scan the bytes before
    # decoding any line. An empty file cannot be mapped.
    if path.stat().st_size == 0:
        return False
    with path.open("rb") as handle, mmap.mmap(handle.fileno(), 0, access=mmap.ACCESS_READ) as data:
        return _TYPED_MARK.search(data) is not None


def session_turns(path: Path, since: str, until: str) -> Iterator[Turn]:
    """Messages typed at a terminal in one Claude Code transcript.

    Yields:
        Each typed message in the window.
    """
    before: list[str] = []
    for record in iter_records(path):
        text = _text(record).strip()
        if not text:
            continue
        if record.get("type") == "assistant":
            before = [*before, _clip(text)][-CONTEXT_MESSAGES:]
        elif _typed(record) and since <= str(record.get("timestamp") or "") < until:
            yield Turn("claude", path.stem, str(record["timestamp"]), _clip(text), before)


def claude_turns(root: Path, config: dict[str, Any], since: datetime, until: str) -> list[Turn]:
    """Messages typed at a terminal in the factory's Claude Code sessions.

    Returns:
        The typed messages, by file and then by time.

    Raises:
        CorrectionsError: ``root`` holds no transcripts of the project.
    """
    try:
        files = transcript_files(root, config["slug_contains"], since)
    except TranscriptsUnavailableError as exc:
        raise CorrectionsError(exc.reason, 3) from exc
    prefixes, patterns = config["exclude_branch_prefixes"], config["exclude_cwd_patterns"]
    return [
        turn
        for path in files
        if _may_hold_typed(path) and not is_eval_session(path, prefixes, patterns)
        for turn in session_turns(path, iso_z(since), until)
    ]


def collect(run_dir: Path, store: Path, root: Path, now: datetime, days: int) -> dict[str, Any]:
    """Write ``corrections.json`` and summarize it. A source that fails is named, not hidden.

    Returns:
        The window, each source's state, the message count, and the keys that have a case.

    Raises:
        CorrectionsError: No source could be read.
    """
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    since, until = now - timedelta(days=days), iso_z(now)
    readers = {
        "t3": lambda: t3_turns(store, config["repo"]["name"], iso_z(since), until),
        "claude": lambda: claude_turns(root, config["sources"]["transcripts"], since, until),
    }
    turns: list[Turn] = []
    sources: dict[str, dict[str, Any]] = {}
    for name, read in readers.items():
        try:
            found = read()
        except CorrectionsError as exc:
            sources[name] = {"state": f"unavailable: {exc}", "turns": 0}
            continue
        turns += found
        first = min((t.timestamp for t in found), default=None)
        sources[name] = {"state": "ok", "turns": len(found), "first_turn": first}
    if all(s["state"] != "ok" for s in sources.values()):
        raise CorrectionsError(f"no source of typed messages: {json.dumps(sources)}", 3)
    turns.sort(key=lambda t: (t.timestamp, t.session))
    summary = {
        "window": {"since": iso_z(since), "until": until},
        "sources": sources,
        "known": [{"key": k, "rule": v["rule"]} for k, v in sorted(cases_by_key().items())],
    }
    rows = [{"id": f"c{n}", **asdict(turn)} for n, turn in enumerate(turns, 1)]
    private_file(
        run_dir / "corrections.json", json.dumps({**summary, "turns": rows}, indent=2) + "\n"
    )
    return {**summary, "turns": len(rows)}


def cases_by_key(root: Path = CASES_ROOT) -> dict[str, dict[str, Any]]:
    """The committed correction cases, grouped by the correction each one names.

    Returns:
        For each key, the rule its first case states and the case names.
    """
    covered: dict[str, dict[str, Any]] = {}
    for prompt in sorted(root.glob("*/prompt.md")):
        case = load_case(prompt.parent)
        for tag in case.tags:
            if tag.startswith(KEY_TAG):
                key = tag.removeprefix(KEY_TAG)
                entry = covered.setdefault(key, {"rule": case.expected_outcome, "cases": []})
                entry["cases"].append(case.case_id)
    return covered


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def quotes(rule: str, message: str) -> bool:
    """Whether ``rule`` repeats a run of ``QUOTE_WORDS`` words from ``message``.

    Returns:
        True for a quote.
    """
    said, wrote = _words(message), _words(rule)
    runs = {tuple(said[i : i + QUOTE_WORDS]) for i in range(len(said) - QUOTE_WORDS + 1)}
    return any(
        tuple(wrote[i : i + QUOTE_WORDS]) in runs for i in range(len(wrote) - QUOTE_WORDS + 1)
    )


def _label_problem(label: dict[str, Any], turn: dict[str, Any]) -> str | None:
    if not isinstance(label.get("correction"), bool):
        return "correction must be true or false"
    if not label["correction"]:
        return None
    key, rule = label.get("key"), label.get("rule")
    if not isinstance(key, str) or not KEY_RE.fullmatch(key):
        return "a correction needs a kebab-case key"
    if not isinstance(rule, str) or not rule.strip():
        return "a correction needs a rule"
    if quotes(rule, turn["text"]):
        return "the rule quotes the message; write it in your own words"
    return None


def check_labels(labels: object, turns: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The labels, after each message has exactly one valid label.

    Returns:
        The labels, unchanged.

    Raises:
        CorrectionsError: A label is missing, repeated, unknown, or breaks its contract.
    """
    if not isinstance(labels, list) or not all(isinstance(row, dict) for row in labels):
        raise CorrectionsError("the labels file must hold a JSON list of objects", 1)
    by_id = {turn["id"]: turn for turn in turns}
    ids = [str(row.get("id")) for row in labels]
    problems = [f"{i}: no such message" for i in ids if i not in by_id]
    repeats = sorted({i for i in ids if ids.count(i) > 1})
    problems += [f"{i}: labeled more than once" for i in repeats]
    problems += [f"{i}: no label" for i in by_id if i not in ids]
    for row in labels:
        turn = by_id.get(str(row.get("id")))
        problem = _label_problem(row, turn) if turn else None
        if problem:
            problems.append(f"{row['id']}: {problem}")
    if problems:
        raise CorrectionsError("; ".join(problems), 1)
    return labels


def repeated(
    labels: Iterable[dict[str, Any]],
    turns: list[dict[str, Any]],
    covered: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    """Corrections that occur in ``REPEAT_SESSIONS`` or more distinct sessions.

    Returns:
        One row per repeated key, most sessions first, with its cases.
    """
    by_id = {turn["id"]: turn for turn in turns}
    rows: dict[str, dict[str, Any]] = {}
    for label in labels:
        if not label["correction"]:
            continue
        turn = by_id[label["id"]]
        row = rows.setdefault(label["key"], {"rule": label["rule"], "turns": 0, "sessions": {}})
        row["turns"] += 1
        # The date is enough to trace the session; a T3 thread id ends in its distinct part.
        row["sessions"].setdefault(turn["session"][-12:], turn["timestamp"][:10])
    found = [
        {"key": key, **row, "cases": covered.get(key, {}).get("cases", [])}
        for key, row in rows.items()
        if len(row["sessions"]) >= REPEAT_SESSIONS
    ]
    return sorted(found, key=lambda row: (-len(row["sessions"]), row["key"]))


def report(run_dir: Path, labels_file: Path, tokens: int | None) -> dict[str, Any]:
    """Count the repeated corrections and the ones with no eval case.

    Returns:
        The counts, the repeated rows, and the token cost for each repeated correction.
    """
    collected = json.loads((run_dir / "corrections.json").read_text(encoding="utf-8"))
    turns = collected["turns"]
    labels = check_labels(json.loads(labels_file.read_text(encoding="utf-8")), turns)
    rows = repeated(labels, turns, cases_by_key())
    return {
        "window": collected["window"],
        "sources": collected["sources"],
        "turns": len(turns),
        "corrections": sum(label["correction"] for label in labels),
        "repeated": rows,
        "uncovered": [row["key"] for row in rows if not row["cases"]],
        "label_tokens": tokens,
        "tokens_per_repeated": tokens // len(rows) if tokens is not None and rows else None,
    }


def _run_usage(run: dict[str, Any]) -> tuple[int, set[str]]:
    # The host result holds no token count. Its trace does, and exists only under --keep-temp.
    if run.get("error") or not run.get("tracePath"):
        raise CorrectionsError(f"a run did not finish: {run.get('error')}", 1)
    for record in iter_records(Path(run["tracePath"])):
        if record.get("type") == "result":
            usage = record["modelUsage"]
            fields = ("inputTokens", "outputTokens", "cacheCreationInputTokens")
            return sum(row[f] for row in usage.values() for f in fields), set(usage)
    raise CorrectionsError(f"no usage in {run['tracePath']}", 1)


def count_runs(results: list[dict[str, Any]], case: str) -> dict[str, Any]:
    """Pool every run of ``case`` in the host results.

    Returns:
        The ``runs`` object of ``provenance.json``: pass counts for each arm, the passes of each
        grader, the models, the last date, and the fresh tokens of the runs. The host reports the
        judge's cost in USD only, so ``tokens`` leaves the judge out.

    Raises:
        CorrectionsError: A result is partial, lacks the case, or holds a run that did not finish.
    """
    counts: dict[str, Any] = {arm: {"passed": 0, "total": 0} for arm in ("with", "without")}
    graders: dict[str, dict[str, int]] = {}
    models: set[str] = set()
    tokens = 0
    for result in results:
        found = [c for c in result["cases"] if Path(c["dir"]).name == case]
        if result["partial"] or len(found) != 1:
            raise CorrectionsError(f"a result is partial or does not hold the case {case}", 1)
        for arm, count in counts.items():
            for run in found[0]["arms"][arm]:
                used, served = _run_usage(run)
                tokens += used
                models |= served
                count["total"] += 1
                count["passed"] += run["passed"]
                for grader in run["graders"]:
                    passes = graders.setdefault(grader["name"], {"with": 0, "without": 0})
                    passes[arm] += grader["passed"]
    date = max(result["startedAt"] for result in results)[:10]
    return {**counts, "graders": graders, "models": sorted(models), "date": date, "tokens": tokens}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="friction_judge.corrections",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = parser.add_subparsers(dest="command", required=True)
    get = sub.add_parser("collect", help="write the messages people typed in the window")
    get.add_argument("--run-dir", type=Path, required=True)
    get.add_argument("--days", type=int, default=WINDOW_DAYS)
    get.add_argument("--t3-store", type=Path, default=T3_STORE)
    get.add_argument("--transcripts", type=Path, help="default: CLAUDE_CONFIG_DIR, else ~/.claude")
    rep = sub.add_parser("report", help="count the repeated corrections with no eval case")
    rep.add_argument("--run-dir", type=Path, required=True)
    rep.add_argument("--labels", type=Path, required=True)
    rep.add_argument("--transcript", type=Path, help="transcript of the labeling run, for its cost")
    rep.add_argument("--since", default="", help="ISO time the labeling started")
    runs = sub.add_parser("runs", help="count the host results of a case for its provenance")
    runs.add_argument("--case", required=True)
    runs.add_argument("--result", type=Path, action="append", required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "collect":
            root = args.transcripts or Path(
                os.environ.get("CLAUDE_CONFIG_DIR", "").strip() or Path.home() / ".claude"
            )
            result = collect(args.run_dir, args.t3_store, root, datetime.now(UTC), args.days)
        elif args.command == "runs":
            loaded = [json.loads(path.read_text(encoding="utf-8")) for path in args.result]
            result = count_runs(loaded, args.case)
        else:
            tokens = run_tokens(args.transcript, args.since) if args.transcript else None
            result = report(args.run_dir, args.labels, tokens)
    except CorrectionsError as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return exc.code
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, CaseTreeError) as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, sort_keys=True))
    return 1 if result.get("uncovered") else 0


if __name__ == "__main__":
    sys.exit(main())
