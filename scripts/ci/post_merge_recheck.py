#!/usr/bin/env python3
"""Recheck a sample of merged pull requests under conditions the pre-merge gates lack.

Each merge gets the definitions of ``evals/post-merge-recheck/definitions.json`` that cover
its files: a restart, data that arrives late, a new clone, or the first scheduled run. A
merge that changed the recheck itself is judged by the copy on its parent.

The Python that starts this must not have the project installed. ``--report`` is the other
half: it reopens the issues of the failed rows and runs no code of a merge. Give it the
``--pr``, or the window, sample, and ``--day``, of the run that wrote the rows. The day
is today or one of the 7 days before it. It refuses other merges.

Usage::

    python scripts/ci/post_merge_recheck.py --since-days 7 --sample 12 --out rows.jsonl
    python scripts/ci/post_merge_recheck.py --pr 8522 --out rows.jsonl
    python scripts/ci/post_merge_recheck.py --pr 8522 --report rows.jsonl

Exit codes: 0 no recheck failed, 1 a check failed, 2 a definition or argument is not
usable, 3 GitHub or git did not answer, 4 ``gh`` has no login. An error on one merge does
not stop the others; its code is the exit code at the end.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import time
from datetime import UTC, date, datetime
from pathlib import Path
from typing import TYPE_CHECKING

#: Last, so that no file at the root can stand in for a standard module.
sys.path.append(str(Path(__file__).resolve().parents[2]))

from scripts.recheck.check import (
    ERROR,
    FAIL,
    NEEDS_PERSON,
    UNCOVERED,
    Merge,
    check_merge,
    named,
)
from scripts.recheck.definitions import changed_files, is_protected
from scripts.recheck.merges import named_merges, repository, sampled_merges
from scripts.recheck.reopen import has_checks, read_rows, report_rows
from scripts.recheck.report import VERDICTS, summary
from scripts.recheck.steps import (
    clone_at,
    refuse_installed_project,
    step_environment,
)
from scripts.recheck.tools import (
    TOKENS,
    LoginError,
    OutsideError,
    RecheckError,
    git,
    no_orders,
    redacted,
    run_process,
    tail,
)

if TYPE_CHECKING:
    from collections.abc import Sequence

    from scripts.recheck.rows import Row

REPO_ROOT = Path(__file__).resolve().parents[2]
EXIT_OK, EXIT_FAILED, EXIT_CONFIG = 0, 1, 2
EXIT_EXTERNAL, EXIT_LOGIN = 3, 4
PARENT_TIMEOUT_SECONDS = 1800
#: The workflow keeps the rows of a run this long.
ROWS_KEPT_DAYS = 7


def exit_code(error: Exception) -> int:
    """
    Returns:
        The exit code for an error that stopped a recheck.
    """
    if isinstance(error, LoginError):
        return EXIT_LOGIN
    return EXIT_EXTERNAL if isinstance(error, (OutsideError, OSError)) else EXIT_CONFIG


def empty_row(merge: Merge, verdict: str, note: str) -> Row:
    """
    Returns:
        The row of a merge that no definition ran on.
    """
    return {
        "pr": merge.pr,
        "merge": merge.commit,
        "merged_at": merge.merged_at,
        "issues": list(merge.issues),
        "checks": [],
        "seconds": 0.0,
        "verdict": verdict,
        "note": redacted(note),
    }


def check_with_parent(repo: Path, merge: Merge, tip: str) -> Row:
    """Judge a merge that changed the recheck with the copy from before it.

    The old copy cannot know an intended change of behavior. So its failure is a question
    for a person, and the run is red until then.

    Returns:
        The row of the merge.

    Raises:
        RecheckError: The copy did not finish or gave no result.
    """
    with tempfile.TemporaryDirectory(prefix="recheck-parent-") as folder:
        tree = clone_at(repo, f"{merge.commit}^1", Path(folder) / "tree")
        command = tree / "scripts/ci/post_merge_recheck.py"
        if not command.is_file():
            note = "it adds the recheck; its parent has none to judge it with"
            return empty_row(merge, UNCOVERED, note)
        out = Path(folder) / "row.jsonl"
        # The origin of the clone is a folder, so gh needs the name of the repository.
        outside = {"GH_REPO": repository()}
        outside |= {name: token for name in TOKENS if (token := os.environ.get(name))}
        try:
            done = run_process(
                [
                    *(sys.executable, "-P", str(command), "--pr", str(merge.pr), "--out", str(out)),
                    *("--repo-root", str(repo.resolve()), "--tip", tip, "--as-parent"),
                ],
                cwd=tree,
                env=step_environment(Path.home()) | outside,
                timeout=PARENT_TIMEOUT_SECONDS,
            )
        except TimeoutError as exc:
            message = f"the parent's recheck of pull request {merge.pr} stopped: {exc}"
            raise RecheckError(message) from exc
        rows = read_rows(out) if out.is_file() else []
        if not rows:
            message = (
                f"the parent's recheck gave no result for pull request {merge.pr}: "
                f"{tail(done.stderr)}"
            )
            raise RecheckError(message)
    row = rows[-1]
    same = (row.get("pr"), row.get("merge")) == (merge.pr, merge.commit)
    known = row.get("verdict") in VERDICTS and isinstance(row.get("seconds"), (int, float))
    if not (same and known and has_checks(row)):
        message = f"the parent's recheck gave no usable row for pull request {merge.pr}"
        raise RecheckError(message)
    row["verdict"] = named(row["verdict"], row["checks"])
    if row["verdict"] == FAIL:
        note = "the merge also changed the recheck, so the old check can be out of date"
        row["verdict"] = NEEDS_PERSON
        row["note"] = "; ".join(filter(None, [row.get("note"), note]))
    return row


def days_or_count(text: str) -> int:
    """
    Returns:
        A whole number that is not negative.

    Raises:
        argparse.ArgumentTypeError: The number is negative.
    """
    value = int(text)
    if value < 0:
        message = f"{value} is negative"
        raise argparse.ArgumentTypeError(message)
    return value


def is_recent(day: date) -> bool:
    """
    Returns:
        Whether a run of that day can still have its rows. Another day is a wrong one.
    """
    return 0 <= (datetime.now(UTC).date() - day).days <= ROWS_KEPT_DAYS


def build_parser() -> argparse.ArgumentParser:
    """Describe the command line.

    Returns:
        The parser of this command.
    """
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--pr", type=int, action="append", default=[], help="a merged pull request")
    parser.add_argument(
        "--since-days", type=days_or_count, help="start of the window, in days before --day"
    )
    parser.add_argument("--until-days", type=days_or_count, default=0, help="end of the window")
    parser.add_argument(
        "--day", type=date.fromisoformat, help="the day that the window counts from; today in UTC"
    )
    parser.add_argument(
        "--sample", type=days_or_count, default=0, help="merges to check; 0 is all of them"
    )
    parser.add_argument("--out", type=Path, help="JSON lines, one per merge")
    parser.add_argument("--tip", default="origin/main", help="commit that holds the definitions")
    parser.add_argument("--repo-root", type=Path, default=REPO_ROOT, help="repository to clone")
    parser.add_argument(
        "--report", type=Path, metavar="ROWS", help="reopen the issues of the failed rows"
    )
    parser.add_argument("--as-parent", action="store_true", help=argparse.SUPPRESS)
    return parser


def check_one(repo: Path, merge: Merge, options: argparse.Namespace) -> Row:
    """Check one merge with the copy of the recheck that it could not change.

    Returns:
        The row of the merge.
    """
    own = any(map(is_protected, changed_files(repo, merge.commit)))
    if own and not options.as_parent:
        return check_with_parent(repo, merge, options.tip)
    return check_merge(repo, merge, options.tip)


def chosen_merges(options: argparse.Namespace) -> list[Merge]:
    """
    Returns:
        The merges that the arguments name. Both halves of a run ask GitHub for them.
    """
    if options.pr:
        return named_merges(options.pr)
    today = options.day or datetime.now(UTC).date()
    return sampled_merges(options.since_days, options.until_days, options.sample, today)


def code_of(row: Row) -> int:
    """
    Returns:
        The exit code of a row. A failed check counts also when a person must judge it.
    """
    if FAIL in {row["verdict"], *(check["verdict"] for check in row["checks"])}:
        return EXIT_FAILED
    return EXIT_CONFIG if row["verdict"] == ERROR else EXIT_OK


def recheck(options: argparse.Namespace) -> int:
    """Check each merge, write the rows, and print the summary.

    Returns:
        The exit code of the worst result.

    Raises:
        RecheckError: `--out` cannot hold the rows.
    """
    refuse_installed_project()
    repo = options.repo_root
    # Merged code runs from here on, and it could move a branch of this repository.
    options.tip = git(repo, "rev-parse", "--verify", f"{options.tip}^{{commit}}").strip()
    merges = chosen_merges(options)
    rows, code = [], EXIT_OK
    try:
        options.out.write_text("", encoding="utf-8")
    except OSError as exc:
        message = f"--out cannot hold the rows: {exc}"
        raise RecheckError(message) from exc
    for merge in merges:
        started = time.monotonic()
        try:
            row = check_one(repo, merge, options)
        except (OSError, ValueError, LookupError, TypeError, AttributeError) as exc:
            row = empty_row(merge, ERROR, f"{type(exc).__name__}: {exc}")
            row["seconds"] = round(time.monotonic() - started, 1)
            code = max(code, exit_code(exc))
        code = max(code, code_of(row))
        rows.append(row)
        with options.out.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(row) + "\n")
        print(f"#{row['pr']}: {row['verdict']} in {row['seconds']} s", file=sys.stderr)
    text = summary(rows)
    print(text)
    if target := os.environ.get("GITHUB_STEP_SUMMARY"):
        with Path(target).open("a", encoding="utf-8") as handle:
            handle.write(text + "\n")
    return code


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command.

    Returns:
        The exit code.
    """
    parser = build_parser()
    options = parser.parse_args(argv)
    if bool(options.pr) == (options.since_days is not None):
        parser.error("give --pr or --since-days, one of them")
    if bool(options.report) == bool(options.out):
        parser.error("give --out or --report, one of them")
    if options.since_days is not None and options.since_days <= options.until_days:
        parser.error("--since-days must be more than --until-days")
    if options.report and options.day and not is_recent(options.day):
        parser.error(f"--report takes today or one of the {ROWS_KEPT_DAYS} days before as --day")
    try:
        if options.report:
            places = report_rows(read_rows(options.report), chosen_merges(options))
            print("reported on " + (", ".join(places) or "nothing"))
            return EXIT_OK
        return recheck(options)
    except (RecheckError, OSError) as exc:
        print(no_orders(f"error: {exc}"), file=sys.stderr)
        return exit_code(exc)


if __name__ == "__main__":
    raise SystemExit(main())
