"""The worktree GC report stays out of the pre-push hook (ADR-135).

It cost 37 CPU seconds a push on a host with 119 worktrees (2027-01-01). It
could not fail a push, and ``output: [failure]`` hid its text.
"""

from __future__ import annotations

import json
from pathlib import Path

import yaml

from tests.lib.expectations import expect, expect_in

_REPO_ROOT = Path(__file__).resolve().parents[2]
_SCRIPT = "scripts/maintenance/gc_worktrees.py"


def test_no_hook_runs_the_worktree_report() -> None:
    """The parsed file has no comments, so a match is a job."""
    config = yaml.safe_load((_REPO_ROOT / "lefthook.yml").read_text(encoding="utf-8"))
    jobs = json.dumps(config)
    expect_in("scripts/validation/git_hook_policy.py", jobs)
    expect(_SCRIPT not in jobs, f"lefthook.yml runs {_SCRIPT}")


def test_the_report_is_still_available_on_demand() -> None:
    expect((_REPO_ROOT / _SCRIPT).is_file(), f"{_SCRIPT} is missing")
