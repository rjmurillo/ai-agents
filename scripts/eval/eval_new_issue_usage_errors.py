#!/usr/bin/env python3
"""Count the failed ``new_issue.py`` runs before a caller has fixed every usage error.

Each case is a command line with known defects. The runner plays a caller that knows only
what the script prints: it runs ``new_issue.py --dry-run``, applies the fix for each defect
the error message names, and runs again until exit 0. Every exit 2 costs one failed run.

The floor of a case is one failed run when it has a defect and zero when it has none. The
script runs as a subprocess from the checkout this file lives in, so the same runner and
cases measure an old commit and a new one. Dry runs name the repository, so nothing calls
GitHub.

Exit codes:
    0 - every case is at its floor
    1 - at least one case needs more runs than its floor
    2 - the cases file is unreadable, or a case is broken: a run fails with a message that
        names no open defect, a run ends in another exit code, or exit 0 leaves a defect open
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING, Any, NamedTuple

if TYPE_CHECKING:
    from collections.abc import Sequence

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CASES = ROOT / "evals" / "new-issue-usage-errors" / "cases.json"
NEW_ISSUE = ROOT / "src/claude/skills/github/scripts/issue/new_issue.py"
FIXED_ARGS = ("--owner", "o", "--repo", "r", "--dry-run", "--output-format", "json")
TIMEOUT_SECONDS = 60
EXIT_OK = 0
EXIT_ABOVE_FLOOR = 1
EXIT_CONFIG = 2
USAGE_ERROR = 2


class CaseError(Exception):
    """A case that measures something other than its listed defects."""


class Score(NamedTuple):
    case: str
    group: str
    failed_runs: int
    floor: int


class _Request:
    """One command line and its body file, changed in place as the caller fixes defects."""

    def __init__(self, case: dict[str, Any], folder: Path) -> None:
        self.args: dict[str, str] = dict(case["args"])
        self.path = folder / "body.md"
        self.file: dict[str, Any] | None = case.get("file")
        if self.file:
            self.args["--body-file"] = str(self.path)
            if not self.file.get("missing"):
                self._write(self.file["mode"])

    def _write(self, mode: str) -> None:
        if self.file:
            self.path.write_text(self.file["text"], encoding="utf-8")
            self.path.chmod(int(mode, 8))

    def fix(self, change: dict[str, Any]) -> None:
        """Apply one fix from the case."""
        for flag, value in change.get("set", {}).items():
            self.args.pop(flag, None)
            if value is not None:
                self.args[flag] = value
        if "replace" in change:
            flag, old, new = change["replace"]
            self.args[flag] = self.args[flag].replace(old, new)
        if "chmod" in change:
            self.path.chmod(int(change["chmod"], 8))
        if change.get("create") and self.file:
            self._write(self.file["mode"])

    def run(self) -> tuple[int, str]:
        """Run the script.

        Returns:
            The exit code and the error message, empty on success.
        """
        argv = [f"{flag}={value}" for flag, value in self.args.items()]
        result = subprocess.run(
            [sys.executable, str(NEW_ISSUE), *argv, *FIXED_ARGS],
            cwd=ROOT,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=TIMEOUT_SECONDS,
            check=False,
        )
        if result.returncode == 0:
            return 0, ""
        try:
            return result.returncode, str(json.loads(result.stdout)["Error"]["Message"])
        except (ValueError, KeyError, TypeError) as error:
            raise CaseError(f"no single error envelope: {result.stdout}{result.stderr}") from error


def score(case: dict[str, Any]) -> Score:
    """Play the caller for one case.

    Returns:
        The failed runs the caller needed, and the floor.

    Raises:
        CaseError: The case is broken.
    """
    open_defects = list(case["fixes"])
    floor = min(1, len(open_defects))
    failed = 0
    with tempfile.TemporaryDirectory() as name:
        # The strict body reader accepts a group-writable file in an owner-only directory.
        folder = Path(name)
        folder.chmod(0o755)
        request = _Request(case, folder)
        while True:
            code, message = request.run()
            if code == 0:
                break
            named = [change for change in open_defects if change["named"] in message]
            if code != USAGE_ERROR or not named:
                raise CaseError(f"{case['id']}: exit {code} names no open defect: {message}")
            failed += 1
            for change in named:
                request.fix(change)
                open_defects.remove(change)
    if open_defects:
        raise CaseError(f"{case['id']}: exit 0 with an open defect: {open_defects[0]['named']}")
    return Score(case["id"], case["group"], failed, floor)


def render(scores: Sequence[Score]) -> str:
    """Render one line per case and the totals.

    Returns:
        The report text.
    """
    lines = [f"{s.failed_runs} (floor {s.floor})  {s.group}/{s.case}" for s in scores]
    above = sum(s.failed_runs > s.floor for s in scores)
    lines.append(f"cases above floor: {above} of {len(scores)}")
    lines.append(
        f"failed runs: {sum(s.failed_runs for s in scores)} (floor {sum(s.floor for s in scores)})"
    )
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    """Run the eval.

    Returns:
        0 at the floor, 1 above it, 2 when the cases are unreadable or broken.
    """
    parser = argparse.ArgumentParser(description="Count failed new_issue.py runs per case.")
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES, help="Path to the cases JSON.")
    args = parser.parse_args(argv)
    try:
        cases = json.loads(args.cases.read_text(encoding="utf-8"))["cases"]
        scores = [score(case) for case in cases]
    except (OSError, ValueError, KeyError, TypeError, CaseError) as error:
        print(f"error: {error}", file=sys.stderr)
        return EXIT_CONFIG
    print(render(scores))
    return EXIT_ABOVE_FLOOR if any(s.failed_runs > s.floor for s in scores) else EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
