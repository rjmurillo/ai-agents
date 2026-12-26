#!/usr/bin/env python3
"""Count the failed ``new_issue.py`` runs before a caller has fixed every usage error.

Each case is a command line with known defects. The runner plays a caller that knows only
what the script prints: it runs ``new_issue.py --dry-run``, applies the fix for each defect
the error message names, and runs again until exit 0. Every exit 2 costs one failed run.

The floor of a case is one failed run when it has a defect and zero when it has none. The
runner loads the script from the checkout this file lives in, so the same runner and cases
measure an old commit and a new one. Dry runs name the repository and the runner replaces
the milestone lookup, so nothing calls GitHub.

An error that starts with "If" states a condition the caller can check, such as a body
without a Step 0 block. The runner ignores it. Any other error must name an open defect.

Exit codes:
    0 - every case is at its floor
    1 - at least one case needs more runs than its floor
    2 - the cases file is unreadable, or a case is broken: a run prints an error that names
        no open defect, a run ends in another exit code, or exit 0 leaves a defect open
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import re
import runpy
import sys
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple, NotRequired, TypedDict, cast

if TYPE_CHECKING:
    from collections.abc import Sequence

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CASES = ROOT / "evals" / "new-issue-usage-errors" / "cases.json"
NEW_ISSUE = ROOT / "src/claude/skills/github/scripts/issue/new_issue.py"
FIXED_ARGS = ("--owner", "o", "--repo", "r", "--dry-run", "--output-format", "json")
EXIT_OK = 0
EXIT_ABOVE_FLOOR = 1
EXIT_CONFIG = 2
USAGE_ERROR = 2
CONDITIONAL = "If "
# The strict body reader accepts a group-writable file below an owner-only directory, and a
# private TMPDIR is one. The shared temp directory is not.
_SHARED_TEMP = Path(os.sep, "tmp")
TEMP_ROOT = _SHARED_TEMP if _SHARED_TEMP.is_dir() else None
# Windows has no group-writable mode, so a file-mode defect cannot exist there.
HAS_FILE_MODES = os.name != "nt"
_ENTRY = re.compile(r"(?:^\d+ usage errors:)? ?\[\d+\] ")


class Fix(TypedDict):
    """One defect: the text that names it, and the change that removes it."""

    named: str
    set: NotRequired[dict[str, str | None]]
    replace: NotRequired[tuple[str, str, str]]
    chmod: NotRequired[str]
    create: NotRequired[bool]


class BodyFile(TypedDict):
    """The body file a case passes."""

    text: str
    mode: str
    missing: NotRequired[bool]


class Case(TypedDict):
    """A command line and its defects."""

    id: str
    group: str
    args: dict[str, str]
    fixes: list[Fix]
    file: NotRequired[BodyFile]


class Score(NamedTuple):
    """The failed runs one case cost, and the fewest it can cost."""

    case: str
    group: str
    failed_runs: int
    floor: int


def _write(path: Path, body: BodyFile) -> None:
    path.write_text(body["text"], encoding="utf-8")
    path.chmod(int(body["mode"], 8))


def _apply(change: Fix, case: Case, args: dict[str, str], path: Path) -> None:
    if "set" in change:
        for flag, value in change["set"].items():
            args.pop(flag, None)
            if value is not None:
                args[flag] = value
    if edit := change.get("replace"):
        flag, old, new = edit
        args[flag] = args[flag].replace(old, new)
    if "chmod" in change:
        path.chmod(int(change["chmod"], 8))
    if change.get("create") and "file" in case:
        _write(path, case["file"])


def _milestone_exists(*_args: str | None) -> None:
    """Stand in for the lookup that asks GitHub for the milestone."""


def _run(args: dict[str, str]) -> tuple[int, list[str]]:
    """Run the script once.

    Returns:
        The exit code, and each error the message lists.
    """
    argv = [*(f"{flag}={value}" for flag, value in args.items()), *FIXED_ARGS]
    script = runpy.run_path(str(NEW_ISSUE))
    if "_milestone" in script:
        script["_milestone"].check_milestone = _milestone_exists
    with contextlib.redirect_stdout(io.StringIO()) as output:
        code = cast("int", script["main"](argv))
    if code == 0:
        return code, []
    message = cast("str", json.loads(output.getvalue())["Error"]["Message"])
    return code, [entry for entry in _ENTRY.split(message) if entry]


def _named(code: int, errors: list[str], still_open: list[Fix]) -> list[Fix]:
    """Match the errors of one failed run with the open defects.

    Returns:
        The defects the errors name.

    Raises:
        ValueError: The run is not a usage error, or an error names no open defect.
    """
    found = [change for change in still_open if any(change["named"] in e for e in errors)]
    unexplained = [
        error
        for error in errors
        if not error.startswith(CONDITIONAL) and not any(c["named"] in error for c in found)
    ]
    if code != USAGE_ERROR or unexplained or not found:
        reason = f"exit {code} names no open defect: {unexplained or errors}"
        raise ValueError(reason)
    return found


def score(case: Case) -> Score:
    """Play the caller for one case.

    Returns:
        The failed runs the caller needed, and the floor.

    Raises:
        ValueError: The case is broken.
    """
    still_open = list(case["fixes"])
    args = dict(case["args"])
    failed = 0
    with tempfile.TemporaryDirectory(dir=TEMP_ROOT) as name:
        path = Path(name) / "body.md"
        path.parent.chmod(0o755)
        if "file" in case:
            args["--body-file"] = str(path)
            if not case["file"].get("missing"):
                _write(path, case["file"])
        while (result := _run(args))[0] != 0:
            failed += 1
            for change in _named(*result, still_open):
                _apply(change, case, args, path)
                still_open.remove(change)
    if still_open:
        reason = f"exit 0 with an open defect: {still_open[0]['named']}"
        raise ValueError(reason)
    return Score(case["id"], case["group"], failed, min(1, len(case["fixes"])))


def runs_here(case: Case) -> bool:
    """Tell whether this system can hold the defects of ``case``.

    Returns:
        False for a file-mode defect on a system without file modes.
    """
    return HAS_FILE_MODES or not any("chmod" in change for change in case["fixes"])


def render(scores: Sequence[Score]) -> str:
    """Render one line per case and the totals.

    Returns:
        The report text.
    """
    failed = sum(row.failed_runs for row in scores)
    floor = sum(row.floor for row in scores)
    above = sum(row.failed_runs > row.floor for row in scores)
    return "\n".join(
        [
            *(f"{row.failed_runs} (floor {row.floor})  {row.group}/{row.case}" for row in scores),
            f"cases above floor: {above} of {len(scores)}",
            f"failed runs: {failed} (floor {floor})",
        ]
    )


def main(argv: Sequence[str] | None = None) -> int:
    """Run the eval.

    Returns:
        0 at the floor, 1 above it, 2 when the cases are unreadable or broken.
    """
    parser = argparse.ArgumentParser(description="Count failed new_issue.py runs per case.")
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES, help="Path to the cases JSON.")
    args = parser.parse_args(argv)
    scores: list[Score] = []
    current = "cases file"
    try:
        for case in json.loads(args.cases.read_text(encoding="utf-8"))["cases"]:
            current = case["id"]
            if runs_here(case):
                scores.append(score(case))
            else:
                print(f"skipped, no file modes on this system: {current}", file=sys.stderr)
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"error: {current}: {error}", file=sys.stderr)
        return EXIT_CONFIG
    print(render(scores))
    return EXIT_ABOVE_FLOOR if any(s.failed_runs > s.floor for s in scores) else EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
