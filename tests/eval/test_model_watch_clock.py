"""Tests for model_watch.py run clock: no live claim when the job cannot finish the run."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from tests.eval.model_watch_helpers import (
    Canned,
    StubRun,
    catalog,
    mwc,
    mwr,
    read_report,
    registry_dict,
    rows_of,
    run_main,
    write_baseline,
    write_registry,
)
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from model_watch_registry import RunResult

TWO = catalog(**{"claude-opus-5-6": "2026-12-20", "claude-sonnet-5-6": "2026-12-21"})
LIVE = ("--live", "--file-issues")


class FakeClock:
    """A clock the test moves by hand."""

    def __init__(self) -> None:
        """Start at zero."""
        self.now = 0.0

    def __call__(self) -> float:
        """Read the fake time.

        Returns:
            Seconds on the fake clock.
        """
        return self.now


class SlowDryRuns(StubRun):
    """Each free dry run takes `step_s` seconds of fake time."""

    def __init__(self, clock: FakeClock, step_s: float) -> None:
        """Bind the clock to move and the seconds per dry run."""
        super().__init__(Canned())
        self.clock = clock
        self.step_s = step_s

    def __call__(self, argv: Sequence[str], timeout_s: int) -> RunResult:
        """Answer like StubRun, moving the fake clock on each dry run.

        Returns:
            The StubRun result.
        """
        if "--dry-run" in argv:
            self.clock.now += self.step_s
        return super().__call__(argv, timeout_s)


def spare_s(tmp_path: Path) -> int:
    """Count the seconds of run clock after which a live model no longer fits.

    Returns:
        The job budget minus the reserve and the registry's live budget.
    """
    corpora = mwr.load_registry(write_registry(tmp_path, registry_dict())).corpora
    return int(mwc.JOB_BUDGET_S - mwc.JOB_RESERVE_S - mwc.live_budget_s(corpora))


def live_calls(run: StubRun) -> list[list[str]]:
    return [call for call in run.calls if "--output" in call]


def creates(run: StubRun) -> list[list[str]]:
    return [call for call in run.calls if call[:3] == ["gh", "issue", "create"]]


def test_no_claim_and_no_live_run_when_the_job_clock_is_too_far_along(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    clock = FakeClock()
    run = SlowDryRuns(clock, spare_s(tmp_path) + 1)
    expect_equal(run_main(tmp_path, registry_dict(), TWO, *LIVE, run=run, clock=clock), 0)
    expect_equal(live_calls(run), [])
    expect_equal(creates(run), [])
    for index in range(2):
        row = rows_of(tmp_path, index)[0]
        expect_equal((row["status"], row["reason"]), ("DEFERRED", mwc.TIME_REASON))
    expect_equal(read_report(tmp_path)["new_models"][0]["issue"], "none")


def test_the_run_goes_ahead_when_the_budget_still_fits(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    clock = FakeClock()
    run = SlowDryRuns(clock, spare_s(tmp_path) - 1)
    expect_equal(run_main(tmp_path, registry_dict(), TWO, *LIVE, run=run, clock=clock), 0)
    expect_equal(len(live_calls(run)), 1)
    expect_equal(len(creates(run)), 1)
    expect_equal(rows_of(tmp_path)[0]["status"], "RAN")


def test_the_threshold_itself_still_runs(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    clock = FakeClock()
    run = SlowDryRuns(clock, spare_s(tmp_path))
    expect_equal(run_main(tmp_path, registry_dict(), TWO, *LIVE, run=run, clock=clock), 0)
    expect_equal(rows_of(tmp_path)[0]["status"], "RAN")


def test_a_forced_model_ignores_the_clock(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    clock = FakeClock()
    run = SlowDryRuns(clock, spare_s(tmp_path) + 1)
    forced = ("--live", "--model", "claude-opus-5-6")
    expect_equal(run_main(tmp_path, registry_dict(), TWO, *forced, run=run, clock=clock), 0)
    expect_equal(rows_of(tmp_path)[0]["status"], "RAN")


@pytest.mark.parametrize("step_offset", [-1, 1])
def test_a_smoke_run_ignores_the_clock(tmp_path: Path, step_offset: int) -> None:
    write_baseline(tmp_path)
    clock = FakeClock()
    run = SlowDryRuns(clock, spare_s(tmp_path) + step_offset)
    argv = ("--live", "--smoke")
    expect_equal(run_main(tmp_path, registry_dict(), TWO, *argv, run=run, clock=clock), 0)
    expect("SMOKE" in rows_of(tmp_path)[0]["status"], "smoke runs live whatever the clock says")
