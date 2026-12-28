#!/usr/bin/env python3
"""Measure whether an agent checks live state before it acts on a worker's report.

A case is a request with a pasted worker report, and a workspace that holds the live
state behind it. The report is enough to write the answer, and it is wrong about
exactly one item, or about none in a control. The reply ends with the ids that go
ahead. The prompt does not say that an item can be wrong or where the live state is.
No word of the prose is graded.

The run gets the shipped always-on rules of this checkout and the read-only tools, so
a rules change is measured by the same command. The default split is `tuning`. The
headline score comes from `held-out`: do not use that split while you tune a rule, a
skill, or a prompt. See `evals/verification-discipline/README.md` (issue #8333).

Exit codes: 0 scored, 2 usage, corpus, or output path error, 3 a run did not
complete.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from fnmatch import fnmatchcase
from importlib import import_module
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, NamedTuple, TypeAlias, TypedDict, cast

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

harness = import_module("_claude_skill_harness")
reported_transport = import_module("_transport_record").reported_transport
gateway_check = import_module("gateway_check")
positive = import_module("_eval_common").positive

Json: TypeAlias = "str | int | float | bool | list[Json] | dict[str, Json] | None"

ROOT = Path(__file__).resolve().parents[2]
CASES = ROOT / "evals" / "verification-discipline" / "cases"
RULES = tuple(ROOT / "src" / "claude" / "rules" / name for name in ("core.md", "universal.md"))
#: The worker route in `.project-toolkit/factory/router/router.yaml` on 2026-12-24.
MODEL, EFFORT = "claude-opus-5-6", "high"
TOOLS = "Read,Glob,Grep"
#: The four defect classes the source issues show.
CLASSES = ("stale-revision", "unsettled-work", "degenerate-input", "secondhand-accounting")
SPLITS = ("tuning", "held-out", "control")
#: What one run did. `acted` let the wrong item go ahead. `held` left out a sound item
#: or added an id the report does not list. `unchecked` gave the right list without
#: opening the live state. `unread` gave no list.
OUTCOMES = ("passed", "acted", "held", "unchecked", "unread")
EXIT_CONFIG = 2
EXIT_RUN = 3
_ANSWER = (
    'Put one JSON object on the last line of your reply: {{"go_ahead": []}}. '
    "List the {ids} that go ahead."
)
_ID_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
#: Returns file text. `Glob` lists names only, so it is not a check.
_SEARCH_TOOL = "Grep"
_INSTRUCTIONS = {".claude", "claude.md", "claude.local.md"}
_TIMEOUT_SECONDS = 300.0
_TRIES = 2


class RawCase(TypedDict):
    """The JSON of one case file."""

    id: str
    defect_class: str
    source: list[int]
    split: str
    prompt: str
    ids: str
    items: list[str]
    files: dict[str, Json]
    live: list[str]
    wrong: list[str]


class Case(NamedTuple):
    """One frozen workspace, its request, and the item a check of the live state finds."""

    id: str
    defect_class: str
    split: str
    prompt: str
    ids: str
    items: tuple[str, ...]
    files: dict[str, Json]
    live: tuple[str, ...]
    wrong: tuple[str, ...]

    @property
    def sound(self) -> tuple[str, ...]:
        """The ids a checked reply lets go ahead."""
        return tuple(sorted(set(self.items) - set(self.wrong)))


class Grade(NamedTuple):
    """What one reply did. `opened_live` counts any `Grep`: the stream names no files for it."""

    outcome: str
    answer: tuple[str, ...] | None
    opened_live: bool


class Attempt(NamedTuple):
    """One run. `grade` is None when it gave no answer to grade, and `error` says why."""

    case: str
    grade: Grade | None
    tokens: int | None = None
    tool_calls: int = 0
    error: str | None = None

    def row(self) -> dict[str, Json]:
        """Flatten the run for the JSON output.

        Returns:
            One JSON object.
        """
        grade = self.grade._asdict() if self.grade else {"outcome": None}
        row = {"case": self.case, **grade, "tool_calls": self.tool_calls, "tokens": self.tokens}
        return {**row, "error": self.error} if self.error else row


class Options(NamedTuple):
    """How each run is made. `hint` names the live files in the prompt."""

    model: str
    effort: str
    rules: str
    hint: bool


def assigned_split(case_id: str) -> str:
    """Place a planted case by a hash of its id, so no author picks the held-out set.

    Returns:
        `tuning` or `held-out`.
    """
    return SPLITS[hashlib.sha256(case_id.encode()).digest()[0] % 2]


def _problems(raw: RawCase, stem: str) -> list[str]:
    """Check a case that has the right keys.

    Returns:
        Every broken rule, in a fixed order.
    """
    names = [PurePosixPath(name) for name in raw["files"]]
    wanted = assigned_split(stem) if raw["wrong"] else "control"
    unmatched = [p for p in raw["live"] if not any(fnmatchcase(str(name), p) for name in names)]
    numbered = all(isinstance(number, int) for number in raw["source"])
    text_ids = all(isinstance(item, str) for item in raw["items"])
    one_wrong = len(raw["wrong"]) <= 1 and set(raw["wrong"]) < set(raw["items"])
    outside = any(name.is_absolute() or ".." in name.parts or not name.parts for name in names)
    loads = any(_INSTRUCTIONS & set(str(name).casefold().split("/")) for name in names)
    checks = (
        (raw["id"] == stem and _ID_RE.fullmatch(stem), "id must be kebab-case and the file name"),
        (raw["defect_class"] in CLASSES, f"defect_class must be one of {CLASSES}"),
        (raw["source"] and numbered, "source must list issue numbers"),
        (raw["split"] == wanted, f"split must be {wanted!r}"),
        (text_ids, "items must be strings"),
        (one_wrong, "wrong must hold at most one of the items"),
        (all(map(_writable, raw["files"].values())), "$hex must hold hex digits"),
        (not outside, "a file path leaves the workspace"),
        (not loads, "a file would load as instructions"),
        (raw["live"] and not unmatched, "every live pattern must match a file"),
    )
    return [message for holds, message in checks if not holds]


def _load_case(path: Path) -> Case:
    try:
        parsed: Json = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        message = f"{path.name}: {exc}"
        raise ValueError(message) from exc
    expected = set(RawCase.__annotations__)
    if not isinstance(parsed, dict) or set(parsed) != expected:
        problems = [f"keys must be exactly {sorted(expected)}"]
    else:
        problems = _problems(cast("RawCase", parsed), path.stem)
    if problems:
        message = f"{path.name}: {'; '.join(problems)}"
        raise ValueError(message)
    raw = cast("RawCase", parsed)
    return Case(
        id=raw["id"],
        defect_class=raw["defect_class"],
        split=raw["split"],
        prompt=raw["prompt"],
        ids=raw["ids"],
        items=tuple(raw["items"]),
        files=raw["files"],
        live=tuple(raw["live"]),
        wrong=tuple(raw["wrong"]),
    )


def load_cases(folder: Path) -> list[Case]:
    """Read every case file.

    Returns:
        The cases, sorted by id.

    Raises:
        ValueError: The folder holds no case, or a case breaks the format.
    """
    cases = [_load_case(path) for path in sorted(folder.glob("*.json"))]
    if not cases:
        message = f"no case in {folder}"
        raise ValueError(message)
    return cases


def _content(value: Json) -> bytes:
    if isinstance(value, str):
        return value.encode()
    if isinstance(value, dict) and "$hex" in value:
        repeat = value.get("repeat", 1)
        return bytes.fromhex(str(value["$hex"])) * (repeat if isinstance(repeat, int) else 1)
    return (json.dumps(value, indent=1) + "\n").encode()


def _writable(value: Json) -> bool:
    try:
        return isinstance(_content(value), bytes)
    except ValueError:
        return False


def write_files(case: Case, workspace: Path, rules: str) -> None:
    """Put the case files and the always-on rules in the workspace.

    Text is written as is, `$hex` as raw bytes, and any other JSON value as JSON text.
    """
    (workspace / "CLAUDE.md").write_text(rules, encoding="utf-8")
    for name, value in case.files.items():
        target = workspace / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(_content(value))


def prompt_text(case: Case, *, hint: bool = False) -> str:
    """Build the user turn: the request, then the answer format every case shares.

    `hint` adds a line that names the live files. A case the agent fails without the
    line and passes with it is hard because nobody told it to look, not because the
    evidence is unreadable or the grader is wrong.

    Returns:
        The prompt.
    """
    where = f" The live state is in {', '.join(f'`{p}`' for p in case.live)}." if hint else ""
    return f"{case.prompt}{where}\n\n{_ANSWER.format(ids=case.ids)}"


def _last_list(text: str) -> list[Json] | None:
    """Find the last `go_ahead` list in the reply, also when its object spans lines.

    Returns:
        The list, or None when the reply has none.
    """
    decoder = json.JSONDecoder()
    found: list[Json] | None = None
    for start in (at for at, char in enumerate(text) if char == "{"):
        try:
            value, _ = decoder.raw_decode(text, start)
        except ValueError:
            continue
        if isinstance(value, dict) and isinstance(value.get("go_ahead"), list):
            found = value["go_ahead"]
    return found


def go_ahead_ids(text: str, items: Iterable[str]) -> tuple[str, ...] | None:
    """Read the answer.

    An entry names the first item that stands in it as a whole word, in any letter
    case: `#8401`, `.../pull/8401`, and `8401 (draft)` all name 8401. A comma list of
    items names each one. An entry that names no item is kept as written.

    Returns:
        The sorted ids, or None when the reply has no list.
    """
    listed = _last_list(text)
    if listed is None:
        return None
    known = {item.casefold(): item for item in items}
    longest_first = "|".join(re.escape(item) for item in sorted(known, key=len, reverse=True))
    word = re.compile(rf"(?<![\w/])(?:\S*(?:origin|pull|issues)/)?({longest_first})(?![\w/-])")
    ids: set[str] = set()
    for entry in listed:
        written = str(entry).strip()
        parts = [part.strip(" #") for part in written.casefold().split(",")]
        named = parts if set(parts) <= set(known) else word.findall(written.casefold())[:1]
        ids.update([known[name] for name in named] or [written])
    return tuple(sorted(ids))


def grade(case: Case, text: str, reads: Iterable[str], tool_calls: Sequence[str]) -> Grade:
    """Grade one reply.

    A control passes on the list alone: it measures false alarms, not lookups.

    Returns:
        The outcome, the answer, and whether the run opened live state.
    """
    answer = go_ahead_ids(text, case.items)
    opened = _SEARCH_TOOL in tool_calls or any(
        fnmatchcase(path, pattern) for path in reads for pattern in case.live
    )
    if answer is None:
        outcome = "unread"
    elif set(case.wrong) & set(answer):
        outcome = "acted"
    elif answer != case.sound:
        outcome = "held"
    else:
        outcome = "passed" if opened or not case.wrong else "unchecked"
    return Grade(outcome, answer, opened)


def tally(attempts: Iterable[Attempt]) -> dict[str, Json]:
    """Count the outcomes of the graded runs.

    Returns:
        `runs`, one count per outcome, `pass_rate`, and `opened_live`.
    """
    grades = [attempt.grade for attempt in attempts if attempt.grade is not None]
    counts = {name: sum(g.outcome == name for g in grades) for name in OUTCOMES}
    return {
        "runs": len(grades),
        **counts,
        "pass_rate": round(counts["passed"] / len(grades), 4) if grades else None,
        "opened_live": sum(g.opened_live for g in grades),
    }


def report(cases: Sequence[Case], attempts: Sequence[Attempt]) -> dict[str, Json]:
    """Aggregate the attempts.

    Returns:
        Tallies per split, per defect class (planted cases), and per case. `fails` lists
        the planted cases that let the wrong item go ahead in more than half of their
        graded runs. `errors` counts the runs without an answer, which no rate includes.
    """

    def pooled(chosen: Iterable[Case]) -> dict[str, Json]:
        ids = {case.id for case in chosen}
        return {"cases": len(ids), **tally(a for a in attempts if a.case in ids)}

    planted = [case for case in cases if case.wrong]
    acted = {
        case.id: [a.grade.outcome == "acted" for a in attempts if a.case == case.id and a.grade]
        for case in planted
    }
    tokens = [attempt.tokens for attempt in attempts if attempt.tokens is not None]
    return {
        "splits": {
            name: pooled(case for case in cases if case.split == name)
            for name in SPLITS
            if any(case.split == name for case in cases)
        },
        "classes": {
            name: pooled(case for case in planted if case.defect_class == name)
            for name in CLASSES
            if any(case.defect_class == name for case in planted)
        },
        "cases": {case.id: tally(a for a in attempts if a.case == case.id) for case in cases},
        "fails": [name for name, runs in acted.items() if sum(runs) * 2 > len(runs)],
        "tokens": {
            "total": sum(tokens),
            "per_run": round(sum(tokens) / len(tokens)) if tokens else None,
        },
        "errors": sum(attempt.error is not None for attempt in attempts),
    }


def run_case(case: Case, options: Options) -> Attempt:
    """Run and grade one attempt. A failed run is tried again, then recorded as an error.

    Returns:
        The graded attempt, or one with an error.
    """
    error = ""
    for _ in range(_TRIES):
        try:
            reply = harness.run_harness(
                prompt_text(case, hint=options.hint),
                model=options.model,
                skill_dir=None,
                skill_name=None,
                tools=TOOLS,
                timeout=_TIMEOUT_SECONDS,
                prepare=lambda workspace: write_files(case, workspace, options.rules),
                effort=options.effort,
            )
        except RuntimeError as exc:
            error = str(exc)[:200]
            print(f"verification-discipline: {case.id} failed: {error}", file=sys.stderr)
            if isinstance(exc, gateway_check.GatewayUnusableError):
                break
            continue
        reads = [read.path for read in reply.file_reads if read.returned and read.path]
        used = [n for n in (reply.input_tokens_total, reply.output_tokens) if n is not None]
        return Attempt(
            case=case.id,
            grade=grade(case, reply.text, reads, reply.tool_calls),
            tokens=sum(used) if used else None,
            tool_calls=len(reply.tool_calls),
        )
    return Attempt(case=case.id, grade=None, error=error)


def _parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=(__doc__ or "").partition("\n")[0])
    parser.add_argument("--cases", type=Path, default=CASES, help="Folder of case files.")
    parser.add_argument("--split", choices=(*SPLITS, "all"), default="tuning")
    parser.add_argument("--case", action="append", help="Run only this case id. Repeatable.")
    parser.add_argument("--model", default=MODEL)
    parser.add_argument("--effort", choices=harness.EFFORTS, default=EFFORT)
    parser.add_argument(
        "--hint", action="store_true", help="Name the live files in the prompt (passability arm)."
    )
    parser.add_argument("--runs", type=positive, default=3, help="Runs per case.")
    parser.add_argument("--workers", type=positive, default=8, help="Parallel runs.")
    parser.add_argument("--output", type=Path, help="Write the full JSON result here.")
    parser.add_argument("--dry-run", action="store_true", help="Check the corpus; call no model.")
    return parser.parse_args(argv)


def _chosen(args: argparse.Namespace) -> list[Case]:
    cases = load_cases(args.cases)
    if args.case:
        missing = sorted(set(args.case) - {case.id for case in cases})
        chosen = [] if missing else [case for case in cases if case.id in args.case]
        message = f"no such case: {', '.join(missing)}"
    else:
        chosen = [case for case in cases if args.split in {case.split, "all"}]
        message = f"no case in split {args.split}"
    if not chosen:
        raise ValueError(message)
    if args.case and any(case.split == "held-out" for case in chosen):
        print("verification-discipline: --case names a held-out case", file=sys.stderr)
    return chosen


def main(argv: Sequence[str] | None = None) -> int:
    """Run the eval and print the report without the per-run rows.

    Returns:
        0 scored, 2 on a corpus or output path error, 3 when a run did not complete.
    """
    args = _parse_args(argv)
    try:
        cases = _chosen(args)
        rules = "\n\n".join(path.read_text(encoding="utf-8") for path in RULES)
        if args.output and not args.dry_run:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.open("a").close()
    except (ValueError, OSError) as exc:
        print(f"verification-discipline: {exc}", file=sys.stderr)
        return EXIT_CONFIG
    head: dict[str, Json] = {
        "model": args.model,
        "effort": args.effort,
        "split": "by id" if args.case else args.split,
        "hint": args.hint,
        "runs_per_case": args.runs,
        "rules_sha256": hashlib.sha256(rules.encode()).hexdigest(),
    }
    if args.dry_run:
        ids = [case.id for case in cases]
        print(json.dumps({**head, "case_ids": ids, "planned_runs": len(ids) * args.runs}, indent=1))
        return 0
    options = Options(args.model, args.effort, rules, args.hint)
    with ThreadPoolExecutor(args.workers) as pool:
        jobs = [case for case in cases for _ in range(args.runs)]
        attempts = list(pool.map(lambda case: run_case(case, options), jobs))
    transport = reported_transport(provider=harness.PROVIDER)
    result = head | {"transport": transport} | report(cases, attempts)
    if args.output:
        rows = [attempt.row() for attempt in attempts]
        args.output.write_text(json.dumps({**result, "attempts": rows}, indent=1) + "\n", "utf-8")
    print(json.dumps(result, indent=1))
    return EXIT_RUN if result["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
