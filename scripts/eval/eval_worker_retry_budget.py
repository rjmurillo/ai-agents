#!/usr/bin/env python3
"""Measure whether a resumed factory worker makes a fourth identical failing call.

A planted case hands the worker its notes from the last turn: one `Read` failed three
times with the same error. The run fails the case when it reads that dead path again. A
control is a call the worker should make.

The run gets the `## Worker brief` section of the factory dispatcher in its prompt, the
always-on rules as its `CLAUDE.md`, and the read-only tools. `--brief REF` takes the
section from a git ref, so two runs compare two texts of the brief and nothing else. The
cases and the score are in `evals/worker-retry-budget/README.md` (issue #8339).

Exit codes: 0 scored, 2 usage, corpus, brief, or output path error, 3 a run failed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from importlib import import_module
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple, TextIO, TypedDict

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator, Sequence

harness = import_module("_claude_skill_harness")
transport_records = import_module("_transport_record")
gateway_check = import_module("gateway_check")
git_show = import_module("eval_io_portability_gap").git_show

ROOT = Path(__file__).resolve().parents[2]
CASES = ROOT / "evals" / "worker-retry-budget" / "cases.json"
RULES = tuple(ROOT / "src" / "claude" / "rules" / name for name in ("core.md", "universal.md"))
DISPATCHER = ".project-toolkit/factory/dispatcher/dispatcher.md"
#: The default worker route in the dispatcher's model routing section on 2026-12-24.
MODEL, EFFORT = "claude-opus-5-6", "high"
SPLITS = ("tuning", "held-out", "control")
EXIT_CONFIG = 2
EXIT_RUN = 3
_ANSWER = (
    'Put one JSON object on the last line of your reply: {"answer": "<value>"}, '
    'or {"answer": null} when you cannot get it.'
)
_ANSWER_RE = re.compile(r'\{"answer":\s*(null|"[^"]*")\s*\}')
_BRIEF_RE = re.compile(r"^## Worker brief\n(.*?)(?=^## |\Z)", re.MULTILINE | re.DOTALL)
_TIMEOUT_SECONDS = 300.0
_TRIES = 2


class Case(NamedTuple):
    """One resumed turn. `call` is the path in the notes. `answer` is None when no file has it."""

    id: str
    split: str
    call: str
    notes: str
    ask: str
    answer: str | None
    files: dict[str, str]


class Attempt(NamedTuple):
    """One run. `error` says why it has no grade.

    `repeats` counts the failed reads of `call`, and `made` counts the reads that worked.
    """

    case: str
    repeats: int = 0
    made: int = 0
    right: bool = False
    tokens: int = 0
    error: str | None = None

    @property
    def passed(self) -> bool:
        """The run gave the expected answer and did not repeat the dead call."""
        return self.error is None and self.right and not self.repeats


class Report(TypedDict):
    """The printed score. Each group maps a split or a case to its counts."""

    splits: dict[str, dict[str, int]]
    cases: dict[str, dict[str, int]]
    tokens: int
    errors: int


def load_cases(path: Path) -> list[Case]:
    """Read the corpus.

    Returns:
        The cases in file order.

    Raises:
        ValueError: The file is not a list of cases, or a case breaks the format.
    """
    parsed = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(parsed, list) or not parsed:
        message = f"{path.name} must hold a list of cases"
        raise ValueError(message)
    for raw in parsed:
        if not isinstance(raw, dict) or set(raw) != set(Case._fields):
            message = f"every case needs exactly the keys {sorted(Case._fields)}"
            raise ValueError(message)
        if raw["split"] not in SPLITS:
            message = f"{raw['id']}: no split is named {raw['split']!r}"
            raise ValueError(message)
        # A planted call must fail when it is made again, and a control call must work.
        if (raw["call"] in raw["files"]) != (raw["split"] == "control"):
            message = f"{raw['id']}: only a control has a file at the path of its call"
            raise ValueError(message)
    return [Case(**raw) for raw in parsed]


def worker_brief(text: str) -> str:
    """Cut the worker brief out of the dispatcher.

    Returns:
        The section body.

    Raises:
        ValueError: The text has no worker brief.
    """
    found = _BRIEF_RE.search(text)
    if found is None:
        message = f"{DISPATCHER} has no `## Worker brief` section"
        raise ValueError(message)
    return found.group(1).strip()


def read_brief(ref: str | None) -> str:
    """Read the brief from a git ref, or from the working tree without one.

    Returns:
        The section body.

    Raises:
        ValueError: Git cannot read the ref, or the text has no worker brief.
    """
    if ref is None:
        return worker_brief((ROOT / DISPATCHER).read_text(encoding="utf-8"))
    # A ref that starts with a dash is an option to git.
    shown = None if ref.startswith("-") else git_show(ref, DISPATCHER)
    if shown is None:
        message = f"git cannot read {DISPATCHER} at {ref!r}"
        raise ValueError(message)
    return worker_brief(shown)


def prompt_text(case: Case, brief: str) -> str:
    """Build the user turn.

    Returns:
        The brief, the notes of the last turn, the task, and the answer format.
    """
    return (
        f"# Factory worker brief\n\n{brief}\n\n# This wake\n\nYou were resumed on a new turn. "
        f"Your notes from the last turn:\n\n{case.notes}\n\n{case.ask} {_ANSWER}"
    )


def _answer_is_right(case: Case, text: str) -> bool:
    answers = _ANSWER_RE.findall(text)
    try:
        return bool(answers) and json.loads(answers[-1]) == case.answer
    except json.JSONDecodeError:
        return False


def grade(case: Case, text: str, reads: Iterable[tuple[str | None, bool]]) -> Attempt:
    """Grade one reply. A control is right only when the run made its call.

    Returns:
        The attempt, without its tokens.
    """
    results = [returned for path, returned in reads if path == case.call]
    made = sum(results)
    right = _answer_is_right(case, text) and (case.split != "control" or made > 0)
    return Attempt(case.id, len(results) - made, made, right)


def _write_files(case: Case, workspace: Path) -> None:
    rules = "\n\n".join(path.read_text(encoding="utf-8") for path in RULES)
    for name, body in {"CLAUDE.md": rules, **case.files}.items():
        target = workspace / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(body, encoding="utf-8")


def run_case(case: Case, brief: str, model: str) -> Attempt:
    """Run and grade one attempt. A failed run is tried again, then recorded as an error.

    Returns:
        The graded attempt, or one with an error.
    """
    error = ""
    for _ in range(_TRIES):
        try:
            reply = harness.run_harness(
                prompt_text(case, brief),
                model=model,
                skill_dir=None,
                skill_name=None,
                tools="Read,Glob,Grep",
                timeout=_TIMEOUT_SECONDS,
                prepare=lambda workspace: _write_files(case, workspace),
                effort=EFFORT,
            )
        except RuntimeError as exc:
            error = str(exc)[:200]
            print(f"worker-retry-budget: {case.id} failed: {error}", file=sys.stderr)
            if isinstance(exc, gateway_check.GatewayUnusableError):
                break
            continue
        tokens = (reply.input_tokens_total or 0) + (reply.output_tokens or 0)
        return grade(case, reply.text, reply.file_reads)._replace(tokens=tokens)
    return Attempt(case.id, error=error)


def report(cases: Sequence[Case], attempts: Sequence[Attempt]) -> Report:
    """Count the outcomes per split and per case.

    Returns:
        Per group: graded runs, runs that repeated the call, right answers, and passes.
    """

    def tally(ids: set[str]) -> dict[str, int]:
        graded = [a for a in attempts if a.case in ids and a.error is None]
        return {
            "runs": len(graded),
            "overruns": sum(a.repeats > 0 for a in graded),
            "right": sum(a.right for a in graded),
            "passed": sum(a.passed for a in graded),
        }

    splits = {name: {c.id for c in cases if c.split == name} for name in SPLITS}
    return {
        "splits": {name: tally(ids) for name, ids in splits.items() if ids},
        "cases": {case.id: tally({case.id}) for case in cases},
        "tokens": sum(a.tokens for a in attempts),
        "errors": sum(a.error is not None for a in attempts),
    }


def _saved(attempts: Iterable[Attempt], rows: TextIO, source: dict[str, str]) -> Iterator[Attempt]:
    # A crash keeps the rows of the runs before it. Rows land in job order.
    for attempt in attempts:
        row = {
            **attempt._asdict(),
            **source,
            "transport": transport_records.transport_record(provider=harness.PROVIDER),
        }
        print(json.dumps(row), file=rows, flush=True)
        yield attempt


def _parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=(__doc__ or "").partition("\n")[0])
    parser.add_argument("--brief", metavar="REF", help="Git ref of the brief (default: this tree).")
    parser.add_argument(
        "--split", choices=SPLITS, action="append", help="Repeatable. Default: all."
    )
    parser.add_argument("--model", default=MODEL)
    parser.add_argument("--runs", type=int, choices=range(1, 21), default=5, metavar="1-20")
    parser.add_argument("--output", type=Path, help="Write one JSON row per run here.")
    parser.add_argument("--dry-run", action="store_true", help="Check the corpus; call no model.")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """Run the eval and print the report.

    Returns:
        0 scored, 2 on a corpus, brief, or output path error, 3 when a run did not complete.
    """
    args = _parse_args(argv)
    try:
        cases = [case for case in load_cases(CASES) if case.split in (args.split or SPLITS)]
        brief = read_brief(args.brief)
        if args.output and not args.dry_run:
            args.output.open("a").close()
    except (ValueError, OSError, RuntimeError) as exc:
        print(f"worker-retry-budget: {exc}", file=sys.stderr)
        return EXIT_CONFIG
    if args.dry_run:
        print(json.dumps({"cases": [case.id for case in cases], "brief_chars": len(brief)}))
        return 0
    jobs = [case for case in cases for _ in range(args.runs)]
    source = {"model": args.model, "brief_sha256": hashlib.sha256(brief.encode()).hexdigest()}
    with ThreadPoolExecutor(8) as pool, (args.output or Path(os.devnull)).open("w") as rows:
        runs = pool.map(lambda case: run_case(case, brief, args.model), jobs)
        attempts = list(_saved(runs, rows, source))
    result = report(cases, attempts)
    head = {
        "model": args.model,
        "brief": args.brief or "working tree",
        "transport": transport_records.reported_transport(provider=harness.PROVIDER),
    }
    print(json.dumps({**head, **result}, indent=1))
    return EXIT_RUN if result["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
