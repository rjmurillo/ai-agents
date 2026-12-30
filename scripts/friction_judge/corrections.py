"""Turn repeated owner corrections into eval cases (issue #8207).

The skillopt cue list matched 0 of the 22 messages the owner typed from 2026-12-26 to
2026-12-29, and a judge agent labeled 4 as corrections. So the split is: this module finds the
typed messages and counts, and the judge agent labels each one.

    uv run --frozen python -m scripts.friction_judge.corrections collect --run-dir DIR
    uv run --frozen python -m scripts.friction_judge.corrections report --run-dir DIR
        --labels FILE [--transcript PATH --since ISO]
    uv run --frozen python -m scripts.friction_judge.corrections runs --case NAME
        --result FILE [--result FILE]
    uv run --frozen python -m scripts.friction_judge.corrections check-text --run-dir DIR
        PATH [PATH]

``collect`` writes ``corrections.json`` into the run directory: each message a person typed in
the window, with the agent text before it. The file is private to the host, so the directory
cannot be in a Git checkout. ``report`` reads
the judge's labels and lists each correction that repeats in two or more sessions, with the
eval cases under ``evals/corrections/`` that cover it. ``runs`` counts the host results of a new
case into the ``runs`` object of its ``provenance.json``, so no one has to type a count or a cost.
``check-text`` reads each file or directory that will be public and names the ones that quote a
collected message.

A label is ``{"id": "c1", "correction": false}`` or ``{"id": "c1", "correction": true,
"key": "kebab-key", "rule": "one sentence"}``. ``rule`` is the behavior the owner asked for,
in the judge's words: it can reach a public file, so ``report`` refuses one that quotes the
message.

EXIT CODES (ADR-035):
    0 - Success. For ``report``: every repeated correction has a case.
    1 - Logic: ``report`` found a repeated correction with no case, a label breaks its contract,
        ``runs`` read a result that is partial, repeated, or holds a run that did not finish,
        or ``check-text`` found a quote.
    2 - Usage or configuration: a missing or unreadable file, or a run directory in a checkout.
    3 - External: no source of typed messages could be read.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, TypeAlias, cast

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.eval.skill_cases import CaseTreeError, load_case
from scripts.failure_classifier import redact_text
from scripts.friction_judge.filing import private_file
from scripts.friction_judge.sources import iso_z
from scripts.friction_judge.transcripts import iter_records, run_tokens
from scripts.friction_judge.typed_turns import CorrectionsError, Turn, claude_turns, t3_turns
from scripts.validation.check_correction_cases import KEY_TAG, MIN_SESSIONS, digest
from scripts.validation.correction_case_files import NAME_RE
from scripts.validation.correction_case_types import ARMS
from scripts.validation.correction_cases_held_out import ROOT

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Sequence

    from scripts.friction_judge.correction_records import (
        ArmPasses,
        CollectReport,
        CollectSummary,
        CoveredKey,
        HostCase,
        HostResult,
        HostRun,
        Label,
        LabelReport,
        ModelUsage,
        PooledRuns,
        QuotableTurn,
        QuoteReport,
        RepeatedRow,
        SaidTurn,
        SourceState,
    )
    from scripts.friction_judge.schema import Config, JsonObject, JsonValue
    from scripts.validation.correction_case_types import ArmCounts

    Result: TypeAlias = CollectReport | LabelReport | PooledRuns | QuoteReport

REPO_ROOT = Path(__file__).resolve().parents[2]
CASES_ROOT = REPO_ROOT / ROOT
CONFIG = REPO_ROOT / ".project-toolkit" / "operations" / "friction-judge" / "config.json"
T3_STORE = Path.home() / ".t3" / "userdata" / "statev2.sqlite"
WINDOW_DAYS = 30
# A rule that shares this many words in a row with the message is a quote of it.
QUOTE_WORDS = 6
MAX_RULE = 300
NO_TRACE = "it has no trace; run the case with --keep-temp"
FRESH_TOKENS = ("inputTokens", "outputTokens", "cacheCreationInputTokens")
# A key becomes a branch name and a public tag.
MAX_KEY = 60


def collect(run_dir: Path, store: Path, root: Path, now: datetime, days: int) -> CollectReport:
    """Write ``corrections.json`` and summarize it. A source that fails is named, not hidden.

    Returns:
        The window, each source's state, the message count, and the keys that have a case.

    Raises:
        CorrectionsError: No source could be read.
    """
    config: Config = json.loads(CONFIG.read_text(encoding="utf-8"))
    since, until = now - timedelta(days=days), iso_z(now)
    readers: dict[str, Callable[[], list[Turn]]] = {
        "t3": lambda: t3_turns(store, config["repo"]["name"], iso_z(since), until),
        "claude": lambda: claude_turns(root, config["sources"]["transcripts"], since, until),
    }
    # The write follows a symlink, so check where the file itself ends up.
    output = (run_dir / "corrections.json").resolve()
    if any((folder / ".git").exists() for folder in output.parents):
        message = f"{output} is in a Git checkout; use a directory outside it"
        raise CorrectionsError(message, 2)
    turns: list[Turn] = []
    sources: dict[str, SourceState] = {}
    for name, read in readers.items():
        try:
            found = read()
        except (CorrectionsError, OSError) as exc:
            sources[name] = {"state": f"unavailable: {exc}", "turns": 0}
            continue
        turns += found
        first = min((t.timestamp for t in found), default=None)
        sources[name] = {"state": "ok", "turns": len(found), "first_turn": first}
    if all(s["state"] != "ok" for s in sources.values()):
        message = f"no source of typed messages: {json.dumps(sources)}"
        raise CorrectionsError(message, 3)
    turns.sort(key=lambda t: (t.timestamp, t.session))
    summary: CollectSummary = {
        "window": {"since": iso_z(since), "until": until},
        "sources": sources,
        "known": [{"key": k, "rule": v["rule"]} for k, v in sorted(cases_by_key().items())],
    }
    rows = [{"id": f"c{n}", **turn._asdict()} for n, turn in enumerate(turns, 1)]
    private_file(output, json.dumps({**summary, "turns": rows}, indent=2) + "\n")
    return {**summary, "turns": len(rows)}


def cases_by_key(root: Path | None = None) -> dict[str, CoveredKey]:
    """The committed correction cases, grouped by the correction each one names.

    Returns:
        For each key, the rule its first case states and the case names.
    """
    covered: dict[str, CoveredKey] = {}
    for prompt in sorted((root or CASES_ROOT).glob("*/prompt.md")):
        case = load_case(prompt.parent)
        for tag in case.tags:
            if tag.startswith(KEY_TAG):
                key = tag.removeprefix(KEY_TAG)
                entry = covered.setdefault(key, {"rule": case.expected_outcome, "cases": []})
                entry["cases"].append(case.case_id)
    return covered


def _words(text: str) -> list[str]:
    # JSON and frontmatter write a new line and a curly quote as an escape. Read as text, the
    # letters of the escape join the next word and hide a quote.
    text = re.sub(r"\\u([0-9a-fA-F]{4})", lambda code: chr(int(code[1], 16)), text)
    return re.findall(r"[^\W_]+", re.sub(r"\\[bfnrt]", " ", text).lower())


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


def _rule_problem(rule: str, message: str) -> str:
    if len(rule) > MAX_RULE or redact_text(rule) != rule:
        return f"a rule is one sentence of at most {MAX_RULE} characters, with no credential"
    if quotes(rule, message):
        return "the rule quotes the message; write it in your own words"
    return ""


def _label_problem(label: JsonObject, turn: SaidTurn) -> str:
    match label:
        case {"correction": False}:
            return ""
        case {"correction": True}:
            key, rule = label.get("key"), label.get("rule")
        case _:
            return "correction must be true or false"
    if not (isinstance(key, str) and len(key) <= MAX_KEY and NAME_RE.fullmatch(key)):
        return f"a correction needs a kebab-case key of at most {MAX_KEY} characters"
    if not (isinstance(rule, str) and rule.strip()):
        return "a correction needs a rule"
    return _rule_problem(rule, turn["text"])


def check_labels(labels: JsonValue, turns: Sequence[SaidTurn]) -> list[Label]:
    """The labels, after each message has exactly one valid label.

    Returns:
        The labels, unchanged.

    Raises:
        CorrectionsError: A label is missing, repeated, unknown, or breaks its contract.
    """
    if not isinstance(labels, list) or not all(isinstance(row, dict) for row in labels):
        message = "the labels file must hold a JSON list of objects"
        raise CorrectionsError(message, 1)
    rows = cast("list[JsonObject]", labels)
    by_id = {turn["id"]: turn for turn in turns}
    ids = [str(row.get("id")) for row in rows]
    problems = [f"{i}: no such message" for i in ids if i not in by_id]
    repeats = sorted({i for i in ids if ids.count(i) > 1})
    problems += [f"{i}: labeled more than once" for i in repeats]
    problems += [f"{i}: no label" for i in by_id if i not in ids]
    for name, row in zip(ids, rows, strict=True):
        problem = _label_problem(row, by_id[name]) if name in by_id else ""
        if problem:
            problems.append(f"{name}: {problem}")
    if problems:
        raise CorrectionsError("; ".join(problems), 1)
    return cast("list[Label]", rows)


def repeated(
    labels: Iterable[Label], turns: Sequence[SaidTurn], covered: dict[str, CoveredKey]
) -> list[RepeatedRow]:
    """Corrections that occur in ``MIN_SESSIONS`` or more distinct sessions.

    Returns:
        One row per repeated key, most sessions first, with its cases.
    """
    by_id = {turn["id"]: turn for turn in turns}
    rows: dict[str, RepeatedRow] = {}
    for label in labels:
        if not label["correction"]:
            continue
        turn, key = by_id[label["id"]], label["key"]
        cases = covered[key]["cases"] if key in covered else []
        new: RepeatedRow = {
            "key": key,
            "rule": label["rule"],
            "turns": 0,
            "sessions": {},
            "cases": cases,
        }
        row = rows.setdefault(key, new)
        row["turns"] += 1
        # The date is enough to trace the session; a T3 thread id ends in its distinct part.
        row["sessions"].setdefault(turn["session"][-12:], turn["timestamp"][:10])
    found = [row for row in rows.values() if len(row["sessions"]) >= MIN_SESSIONS]
    return sorted(found, key=lambda row: (-len(row["sessions"]), row["key"]))


def report(run_dir: Path, labels_file: Path, tokens: int | None) -> LabelReport:
    """Count the repeated corrections and the ones with no eval case.

    Returns:
        The counts, the repeated rows, and the token cost for each repeated correction.

    Raises:
        CorrectionsError: The labels are not JSON, or break their contract.
    """
    collected = json.loads((run_dir / "corrections.json").read_text(encoding="utf-8"))
    turns = collected["turns"]
    try:
        loaded = json.loads(labels_file.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:  # The agent can repair this, as it can a bad label.
        message = f"the labels file is not JSON: {exc}"
        raise CorrectionsError(message, 1) from exc
    labels = check_labels(loaded, turns)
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


def _finished_trace(run: HostRun) -> str:
    # The host result holds no token count. Its trace does, and exists only under --keep-temp.
    error, trace = run.get("error"), run.get("tracePath")
    if error or not trace:
        message = f"a run did not finish: {error or NO_TRACE}"
        raise CorrectionsError(message, 1)
    return trace


def _trace_usage(trace: str) -> ModelUsage:
    # A session can report twice. Its usage is cumulative, so the last report holds all of it.
    usage: ModelUsage = {}
    for record in iter_records(Path(trace)):
        if record.get("type") == "result" and record.get("modelUsage"):
            usage = cast("ModelUsage", record["modelUsage"])
    if not usage:
        message = f"no usage in {trace}"
        raise CorrectionsError(message, 1)
    return usage


def _ran_case(result: HostResult, case: str) -> HostCase:
    found = [c for c in result["cases"] if Path(c["dir"]).name == case]
    if result["partial"] or len(found) != 1:
        message = f"a result is partial or does not hold the case {case}"
        raise CorrectionsError(message, 1)
    return found[0]


def count_runs(results: Sequence[HostResult], case: str) -> PooledRuns:
    """Pool every run of ``case`` in the host results.

    Returns:
        The ``runs`` object of ``provenance.json``: pass counts for each arm, the passes of each
        grader, the models, the last date, and the fresh tokens of the runs. The host reports the
        judge's cost in USD only, so ``tokens`` leaves the judge out. ``digest`` names the task
        and graders that ran.

    Raises:
        CorrectionsError: A result is partial, lacks the case, repeats a run, holds a run that
            did not finish, or ran another task or other graders than the first result.
    """
    counts: ArmCounts = {
        "with": {"passed": 0, "total": 0},
        "without": {"passed": 0, "total": 0},
    }
    graders: dict[str, ArmPasses] = {}
    models: set[str] = set()
    tokens = 0
    digests: set[str] = set()
    traces: set[str] = set()
    for result in results:
        ran = _ran_case(result, case)
        key = digest(ran["promptMarkdown"], ran["graders"])
        if digests - {key}:
            message = "the results ran different tasks or graders"
            raise CorrectionsError(message, 1)
        digests.add(key)
        for arm in ARMS:
            for run in ran["arms"][arm]:
                trace = _finished_trace(run)
                usage = _trace_usage(trace)
                used = sum(row[field] for row in usage.values() for field in FRESH_TOKENS)
                if trace in traces:
                    message = f"a run is counted twice: {trace}"
                    raise CorrectionsError(message, 1)
                traces.add(trace)
                tokens += used
                models |= set(usage)
                counts[arm]["total"] += 1
                counts[arm]["passed"] += run["passed"]
                for grader in run["graders"]:
                    passes = graders.setdefault(grader["name"], {"with": 0, "without": 0})
                    passes[arm] += grader["passed"]
    date = max(result["startedAt"] for result in results)[:10]
    return {
        **counts,
        "graders": graders,
        "models": sorted(models),
        "date": date,
        "tokens": tokens,
        "digest": digests.pop(),
    }


def quoted_in(run_dir: Path, paths: list[Path]) -> QuoteReport:
    """Look for collected messages in text that will be public.

    Returns:
        The number of files read, and each file that quotes a message with that message's id. It
        never returns the quoted words.

    Raises:
        CorrectionsError: A file is not UTF-8, so a quote in it could not be found.
    """
    collected = json.loads((run_dir / "corrections.json").read_text(encoding="utf-8"))
    turns: list[QuotableTurn] = collected["turns"]
    files = [f for p in paths for f in (sorted(p.rglob("*")) if p.is_dir() else [p])]
    texts = {}
    for path in (f for f in files if not f.is_dir()):
        try:
            texts[str(path)] = path.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:  # A quote in another encoding would not show.
            message = f"{path}: not UTF-8: {exc}"
            raise CorrectionsError(message, 2) from exc
    return {
        "files": len(texts),
        "quotes": [
            f"{name}: quotes {turn['id']}"
            for name, text in texts.items()
            for turn in turns
            if any(quotes(text, said) for said in (turn["text"], *turn["before"]))
        ],
    }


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
    text = sub.add_parser("check-text", help="find quotes of a collected message in public text")
    text.add_argument("--run-dir", type=Path, required=True)
    text.add_argument("paths", type=Path, nargs="+")
    return parser


def _run_collect(args: argparse.Namespace) -> tuple[Result, int]:
    root = args.transcripts or Path(
        os.environ.get("CLAUDE_CONFIG_DIR", "").strip() or Path.home() / ".claude"
    )
    return collect(args.run_dir, args.t3_store, root, datetime.now(UTC), args.days), 0


def _run_report(args: argparse.Namespace) -> tuple[Result, int]:
    tokens = run_tokens(args.transcript, args.since) if args.transcript else None
    result = report(args.run_dir, args.labels, tokens)
    return result, 1 if result["uncovered"] else 0


def _run_runs(args: argparse.Namespace) -> tuple[Result, int]:
    loaded = [json.loads(path.read_text(encoding="utf-8")) for path in args.result]
    try:
        return count_runs(loaded, args.case), 0
    except (KeyError, TypeError, AttributeError) as exc:
        message = f"not a host result: {exc!r}"
        raise CorrectionsError(message, 1) from exc


def _run_check_text(args: argparse.Namespace) -> tuple[Result, int]:
    result = quoted_in(args.run_dir, args.paths)
    return result, 1 if result["quotes"] else 0


COMMANDS = {
    "collect": _run_collect,
    "report": _run_report,
    "runs": _run_runs,
    "check-text": _run_check_text,
}


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        result, code = COMMANDS[args.command](args)
    except CorrectionsError as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return exc.code
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, CaseTreeError) as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, sort_keys=True))
    return code


if __name__ == "__main__":
    sys.exit(main())
