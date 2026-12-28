#!/usr/bin/env python3
"""Diagnosis cases built from real CI and hook failures of this repository (issue #8336).

Can a model, run cold on a failure log, name the class of the failure and take the
action that fits? ``run`` gives each frozen case to a model in a sandbox with no
network and grades the answer. ``report`` decides which cases count and prints the
rates. ``--check`` compares the committed summary.

Usage:
    uv run python scripts/eval/eval_ci_diagnosis.py run --model M --venv V --repo R \
        --out runs/N.jsonl [--ids FILE] [--attempt N]
    uv run python scripts/eval/eval_ci_diagnosis.py report [--check]

Exit codes:
    0  ok
    1  --check found a difference
    2  config error (unreadable corpus, bad arguments, no sandbox)
    3  a run left a case with no result or past the cost cap
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import TYPE_CHECKING, Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.ci_diagnosis import corpus, grade, report
from scripts.ci_diagnosis.solve import Runner, solve
from scripts.oneshot_cases.sandbox import SandboxError, open_gateway, python_root

if TYPE_CHECKING:
    from collections.abc import Sequence

SUMMARY = "summary.json"
EXIT_OK, EXIT_DRIFT, EXIT_CONFIG, EXIT_NO_RESULT = 0, 1, 2, 3


def say(told: dict[str, Any]) -> None:
    """Print one JSON line."""
    sys.stdout.write(json.dumps(told) + "\n")


def load_runs(suite: Path) -> list[corpus.Record]:
    """Return every recorded run, file by file."""
    return [
        row
        for path in sorted((suite / corpus.RUNS).glob("*.jsonl"))
        for row in corpus.read_rows(path)
    ]


def digests_of(suite: Path, cases: dict[str, corpus.Record]) -> dict[str, str]:
    """Return the digest that freezes each case."""
    return {i: grade.case_digest(case, corpus.read_log(suite, i)) for i, case in cases.items()}


def pick(
    args: argparse.Namespace, cases: dict[str, corpus.Record], digests: dict[str, str]
) -> list[str]:
    """Return the ids to run: the asked ones without a graded run of this attempt."""
    asked = args.ids.read_text(encoding="utf-8").split() if args.ids else sorted(cases)
    unknown = [case_id for case_id in asked if case_id not in cases]
    if unknown:
        message = f"no ready case has the id {', '.join(unknown)}"
        raise corpus.CorpusError(message)
    done = {
        (row["id"], row["grader"])
        for row in load_runs(args.suite)
        if row["model"] == args.model
        and row["attempt"] == args.attempt
        and row["verdict"] != grade.NO_RESULT
    }
    return [case_id for case_id in asked if (case_id, digests[case_id]) not in done][: args.limit]


def run(args: argparse.Namespace) -> int:
    """Run a model on the cases that have no graded run of this attempt."""
    cases = corpus.load_cases(args.suite)
    todo = pick(args, cases, digests_of(args.suite, cases))
    say({"cases": len(todo), "model": args.model, "attempt": args.attempt})
    if args.dry_run or not todo:
        return EXIT_OK
    out = args.suite / args.out
    out.parent.mkdir(parents=True, exist_ok=True)
    python_root(args.venv)
    lock = threading.Lock()
    made: list[corpus.Record] = []

    def spent() -> float:
        return sum(float(row.get("cost_usd") or 0) for row in made)

    # A socket path has a limit of about 100 characters, so it stays out of --scratch.
    with (
        tempfile.TemporaryDirectory(prefix="cidiag-", dir=args.scratch) as scratch,
        tempfile.TemporaryDirectory(prefix="cidiag-") as short,
    ):
        root = Path(scratch)
        with open_gateway(os.environ, Path(short) / "gateway.sock") as gateway:
            runner = Runner(args.repo, args.venv, gateway, args.model)

            def job(case_id: str) -> None:
                with lock:
                    if spent() >= args.max_cost_usd:
                        return
                row = solve(runner, cases[case_id], corpus.read_log(args.suite, case_id), root)
                row["attempt"] = args.attempt
                with lock, out.open("a", encoding="utf-8", newline="\n") as sink:
                    made.append(row)
                    sink.write(json.dumps(row, sort_keys=True) + "\n")

            with ThreadPoolExecutor(args.workers) as pool:
                list(pool.map(job, todo))
    empty = [row["id"] for row in made if row["verdict"] == grade.NO_RESULT]
    skipped = len(todo) - len(made)
    say({"cost_usd": round(spent(), 2), "no_result": empty, "over_cost_cap": skipped})
    return EXIT_NO_RESULT if empty or skipped else EXIT_OK


def render_summary(summary: dict[str, Any]) -> str:
    """Return the summary as JSON with one line per top-level key."""
    lines = [f" {json.dumps(key)}: {json.dumps(value)}" for key, value in summary.items()]
    return "{\n" + ",\n".join(lines) + "\n}\n"


def summarize(args: argparse.Namespace) -> int:
    """Write the summary, or compare it with the committed one."""
    cases = corpus.load_cases(args.suite)
    rows = corpus.read_rows(args.suite / corpus.CORPUS)
    summary = report.summarize(rows, digests_of(args.suite, cases), load_runs(args.suite))
    text, target = render_summary(summary), args.suite / SUMMARY
    if args.check:
        same = target.exists() and target.read_text(encoding="utf-8") == text
        say({"matches": same})
        return EXIT_OK if same else EXIT_DRIFT
    target.write_text(text, encoding="utf-8", newline="\n")
    sys.stdout.write(report.render_table(summary) + "\n")
    return EXIT_OK


def positive(text: str) -> int:
    """Read a whole number of 1 or more."""
    value = int(text)
    if value < 1:
        message = f"{text} is below 1"
        raise argparse.ArgumentTypeError(message)
    return value


def parse(argv: Sequence[str] | None) -> argparse.Namespace:
    """Read the command line."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--suite", type=Path, default=corpus.SUITE)
    commands = parser.add_subparsers(required=True)
    runs = commands.add_parser("run", help="run a model on the cases")
    runs.add_argument("--model", required=True)
    runs.add_argument(
        "--venv", type=Path, required=True, help="Python environment with the test tools"
    )
    runs.add_argument(
        "--repo", type=Path, default=corpus.ROOT, help="git store that holds the commits"
    )
    runs.add_argument(
        "--out", type=Path, required=True, help="file under the suite, such as runs/N.jsonl"
    )
    runs.add_argument("--scratch", type=Path, help="folder for the sandboxes")
    runs.add_argument("--ids", type=Path, help="file with the case ids to run")
    runs.add_argument("--attempt", type=positive, default=1)
    runs.add_argument("--workers", type=positive, default=2)
    runs.add_argument("--limit", type=positive)
    runs.add_argument("--max-cost-usd", type=float, default=20.0)
    runs.add_argument("--dry-run", action="store_true")
    runs.set_defaults(action=run)
    reports = commands.add_parser("report", help="write or check the summary")
    reports.add_argument("--check", action="store_true")
    reports.set_defaults(action=summarize)
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command and turn a config error into its exit code."""
    args = parse(argv)
    try:
        return int(args.action(args))
    except (corpus.CorpusError, SandboxError, OSError) as exc:
        sys.stderr.write(f"error: {exc}\n")
        return EXIT_CONFIG


if __name__ == "__main__":
    raise SystemExit(main())
