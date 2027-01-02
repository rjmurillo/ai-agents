"""The Semgrep budgets ADR-054 states must equal the ones CI uses.

Issue #5555 found two accepted ADRs giving one Semgrep job incompatible budgets.
The scan left the pre-push hook on 2027-01-01, so the two figures to compare are
the scan deadline in ``git_hook_policy.py`` and the limit of the
``semgrep-changed-files`` job in ``pytest.yml``. Each is a literal in its own file.

Coverage:

- positive: both table figures agree with the real files, and the scan deadline
  leaves time for the job to set up.
- negative: a changed figure on either side produces a message naming both numbers.
- edge: a missing row, a duplicated row, a missing job, and a job without a limit
  fail loudly, since a guard with nothing to compare has stopped guarding.
"""

from __future__ import annotations

import re
from typing import Any

import pytest
import yaml

from scripts.ci.lefthook_budget_model import REPO_ROOT
from scripts.validation.git_hook_policy import SEMGREP_RANGE_TIMEOUT_SECONDS
from tests.lib.expectations import expect, expect_equal, expect_in

ADR_054 = REPO_ROOT / ".project-toolkit" / "architecture" / "ADR-054-local-security-scanning.md"
WORKFLOW = REPO_ROOT / ".github" / "workflows" / "pytest.yml"
JOB = "semgrep-changed-files"
SCAN_ROW = "CI `semgrep-range` scan deadline"
JOB_ROW = "CI `semgrep-changed-files` job limit"
# The checkout, the environment setup, and the evidence upload share the job limit.
SETUP_RESERVE_SECONDS = 90


def adr_seconds(text: str, label: str) -> int:
    """The figure in the one ADR-054 budget table row called ``label``."""
    found = re.findall(rf"^\|\s*{re.escape(label)}\s*\|\s*(\d+) seconds\s*\|", text, re.MULTILINE)
    if len(found) != 1:
        raise ValueError(f"expected one {label!r} row in ADR-054, found {len(found)}.")
    return int(found[0])


def job_limit_seconds(workflow: dict[str, Any]) -> int:
    """The ``timeout-minutes`` of the Semgrep job, in seconds."""
    job = workflow["jobs"].get(JOB)
    if job is None or "timeout-minutes" not in job:
        raise ValueError(f"pytest.yml has no {JOB!r} job with a timeout-minutes.")
    return int(job["timeout-minutes"]) * 60


def mismatch(label: str, stated: int, used: int) -> str | None:
    """A message naming both figures, or None when they agree."""
    if stated == used:
        return None
    return f"ADR-054 states {stated}s for the {label}, but CI uses {used}s. Change one of them."


def _adr_text() -> str:
    return ADR_054.read_text(encoding="utf-8")


def _workflow() -> dict[str, Any]:
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))


def test_the_adr_states_the_scan_deadline() -> None:
    expect_equal(
        mismatch(SCAN_ROW, adr_seconds(_adr_text(), SCAN_ROW), SEMGREP_RANGE_TIMEOUT_SECONDS), None
    )


def test_the_adr_states_the_job_limit() -> None:
    expect_equal(
        mismatch(JOB_ROW, adr_seconds(_adr_text(), JOB_ROW), job_limit_seconds(_workflow())), None
    )


def test_the_scan_ends_before_the_job_limit() -> None:
    """A job killed at its limit says nothing about the cause."""
    spare = job_limit_seconds(_workflow()) - SEMGREP_RANGE_TIMEOUT_SECONDS
    expect(spare >= SETUP_RESERVE_SECONDS, f"only {spare}s left for the job to set up")


@pytest.mark.parametrize(("stated", "used"), [(480, 481), (900, 480)])
def test_a_changed_figure_is_reported(stated: int, used: int) -> None:
    message = mismatch(SCAN_ROW, stated, used) or ""

    expect_in(f"{stated}s", message)
    expect_in(f"{used}s", message)


@pytest.mark.parametrize("copies", [0, 2])
def test_the_row_must_appear_once(copies: int) -> None:
    with pytest.raises(ValueError, match=f"found {copies}"):
        adr_seconds(f"| {SCAN_ROW} | 480 seconds |\n" * copies, SCAN_ROW)


@pytest.mark.parametrize("jobs", [{}, {JOB: {"steps": []}}], ids=["no-job", "no-limit"])
def test_a_job_without_a_limit_fails_loudly(jobs: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match="timeout-minutes"):
        job_limit_seconds({"jobs": jobs})
