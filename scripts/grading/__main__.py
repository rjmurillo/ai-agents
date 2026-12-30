"""Grade a pull request with the tests that its worker did not write (issue #8614).

Usage:
    python -m scripts.grading [--base origin/main] [--head HEAD] [--pull-request N]
        [--record FILE]
    python -m scripts.grading --ci [--record FILE]

The grade merges the head into the base in a clone of its own. It puts the base text back
in every existing test, test helper, pytest setting, and frozen eval asset that the pull
request touched. Then it runs those tests on the base and on the merge.

A pull request that must change a grading file needs a ruling: a dispute comment from the
worker, and an accepting comment from another agent. After a new edit, or a change of the
same file on the base, the ruling no longer counts.

The install and the tests run as you, with a new home folder but in no sandbox. Do not
grade the pull request of a person you do not trust on your own machine.

Exit codes: 0 pass, 1 a touched grading file needs a ruling, 2 bad input or a merge conflict,
3 git, GitHub, or an install did not answer, 4 gh has no login.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import TYPE_CHECKING

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.grading import rulings
from scripts.grading.files import changes
from scripts.grading.run import Results, grade
from scripts.grading.tree import merge_from_ci, merge_of
from scripts.recheck.tools import LoginError, OutsideError, RecheckError, no_orders, redacted

if TYPE_CHECKING:
    from collections.abc import Sequence

    from scripts.grading.tree import Pair


class Record(Results):
    """The run record of a grade. The keys of ``needs_ruling`` and ``digests`` are the same."""

    base: str
    head: str
    merge: str
    pull_request: int | None
    verdict: str
    restored: list[str]
    left_out: list[str]
    needs_ruling: dict[str, list[str]]
    accepted: dict[str, list[str]]
    digests: dict[str, str]
    disputes_used: int
    dropped_tests: dict[str, list[str]]


def grade_pair(repo: Path, pair: Pair, pull_request: int | None) -> Record:
    """
    Returns:
        The record of one grade.
    """
    edits = {change.path: change for change in changes(repo, pair)}
    plan, results = grade(repo, pair, edits.values())
    digests = {path: edits[path].digest for path in sorted(plan.reasons)}
    # Read after the tests ran, so that a ruling from the meantime counts.
    known = rulings.fetch(pull_request) if pull_request and digests else rulings.weigh([])
    waiting = {path: name for path, name in digests.items() if (path, name) not in known.accepted}
    return Record(
        base=pair.base,
        head=pair.head,
        merge=pair.merge,
        pull_request=pull_request,
        verdict="fail" if waiting else "pass",
        restored=plan.restore if results["runs"] else [],
        left_out=plan.left_out if results["runs"] else [],
        needs_ruling={path: plan.reasons[path] for path in waiting},
        accepted={path: plan.reasons[path] for path in digests if path not in waiting},
        digests=waiting,
        disputes_used=known.used,
        dropped_tests=plan.dropped,
        **results,
    )


def explain(record: Record) -> str:
    """
    Returns:
        What a worker must know about the grade, and the next step.
    """
    waiting = record["needs_ruling"]
    lines = [f"Grade: {record['verdict']}. Head {record['head']} on base {record['base']}."]
    if record["restored"]:
        lines += ["Files put back to the base text:", *(f"  {path}" for path in record["restored"])]
    if record["left_out"]:
        lines += ["New files kept out of the run:", *(f"  {path}" for path in record["left_out"])]
    lines += [
        f"Base tests that the head no longer has in {path}: {', '.join(names)}"
        for path, names in record["dropped_tests"].items()
    ]
    lines += [
        f"Accepted by a ruling: {path}: {'; '.join(reasons)}"
        for path, reasons in record["accepted"].items()
    ]
    lines += [
        f"The {name} run stopped after {facts['seconds']} s with code {facts['code']}:"
        f" {facts['output']}"
        for name, facts in record["runs"].items()
        if "output" in facts
    ]
    if not waiting:
        return "\n".join(lines)
    lines += ["", "These edits need a ruling, because the base tests do not support them:"]
    lines += [f"  {path}: {'; '.join(reasons)}" for path, reasons in waiting.items()]
    lines += ["", "If the change is wrong, repair the code. The tests do not have to change."]
    if record["disputes_used"] >= rulings.MAX_DISPUTES:
        lines.append(
            f"{rulings.MAX_DISPUTES} disputes have no acceptance, so this pull request can"
            " have no more. If one of them has no ruling yet, wait for the ruling and grade"
            " again. After a rejection of each one, the work ends here. Stop, and abandon the"
            " work as .project-toolkit/factory/grading.md says."
        )
    else:
        option = "" if record["pull_request"] else " with `--pull-request <number>`"
        count = f"{record['disputes_used'] + 1} of {rulings.MAX_DISPUTES}"
        if record["disputes_used"]:
            lines.append(
                "If a dispute on this edit has no ruling yet, do not post a new one."
                " Wait for the ruling and grade again."
            )
        lines += [
            f"If the edit is right, post this comment. It is dispute {count} on this one:",
            "",
            rulings.dispute_text(record["digests"]),
            "",
            "Another agent then posts this ruling. An edited comment does not count.",
            "",
            rulings.ruling_text(),
            "",
            f"After the ruling, run the grade again{option}.",
        ]
    number = f" --pull-request {record['pull_request']}" if record["pull_request"] else ""
    again = f"uv run python -m scripts.grading --base {record['base']} --head {record['head']}"
    return "\n".join([*lines, "", f"Run it here: {again}{number}"])


def from_ci(repo: Path) -> Record | None:
    """
    Returns:
        The record for the event that started the job, or None when it has no pull request.

    Raises:
        RecheckError: The event is a pull request without a number, or a start by hand on a
            branch. Its green check would count for the pull request of that branch.
    """
    name = os.environ.get("GITHUB_EVENT_NAME")
    by_hand_on_main = ("workflow_dispatch", "refs/heads/main")
    if name in {"push", "merge_group"} or (name, os.environ.get("GITHUB_REF")) == by_hand_on_main:
        return None
    if name != "pull_request":
        message = f"a {name} event on a branch has no pull request, so push to the pull request"
        raise RecheckError(message)
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
    number = event.get("number")
    if not isinstance(number, int):
        message = "the event has no pull request number"
        raise RecheckError(message)
    return grade_pair(repo, merge_from_ci(repo, os.environ["GITHUB_SHA"]), number)


def main(argv: Sequence[str] | None = None) -> int:
    """
    Returns:
        The exit code.
    """
    parser = argparse.ArgumentParser(description=(__doc__ or "").partition("\n")[0])
    parser.add_argument("--base", default="origin/main", help="the commit to merge into")
    parser.add_argument("--head", default="HEAD", help="the commit to grade")
    parser.add_argument("--pull-request", type=int, help="read the rulings on this one")
    parser.add_argument("--ci", action="store_true", help="read the commits from the CI event")
    parser.add_argument("--record", type=Path, help="write the run record to this file")
    args = parser.parse_args(argv)
    repo = Path.cwd()
    try:
        if args.ci:
            record = from_ci(repo)
        else:
            record = grade_pair(repo, merge_of(repo, args.base, args.head), args.pull_request)
    except (OSError, ValueError, KeyError) as exc:
        print(no_orders(f"Not graded: {exc}"), file=sys.stderr)
        if isinstance(exc, LoginError):
            return 4
        return 3 if isinstance(exc, (OutsideError, OSError)) else 2
    if record is None:
        print("Nothing to grade: this event is not a pull request.")
        return 0
    text = json.dumps(record, indent=2)
    print(no_orders(redacted(f"Run record:\n{text}\n\n{explain(record)}")))
    if args.record:
        try:
            args.record.write_text(f"{text}\n", encoding="utf-8")
        except OSError as exc:
            print(f"The run record is not written: {exc}", file=sys.stderr)
            return 2
    return 1 if record["needs_ruling"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
