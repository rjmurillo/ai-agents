"""Browser child bound of render_report.open_report (issue #8031).

The test in test_render_report.py once read a clock around a real browser child. A loaded runner
can stretch that clock with correct code. This file holds the same behavior as a recorded
argument: the child run gets BROWSER_TIMEOUT_SECONDS. The run is a recorder, so no child spawns.
"""

from __future__ import annotations

import subprocess
import types
from pathlib import Path
from typing import IO

import pytest
import render_report

from tests.step_mutants import mutant_of

_TIMEOUT = 0.5


def _assert_the_child_run_is_bounded(
    open_report: types.FunctionType, report_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    timeouts: list[float | None] = []

    def recorded_run(
        command: list[str],
        *,
        timeout: float | None = None,
        **_options: IO[str] | str | bool | int | None,
    ) -> subprocess.CompletedProcess[str]:
        timeouts.append(timeout)
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setitem(open_report.__globals__, "BROWSER_TIMEOUT_SECONDS", _TIMEOUT)
    monkeypatch.setattr(subprocess, "run", recorded_run)

    assert open_report(report_path) is True

    assert timeouts == [_TIMEOUT], (
        f"the browser child run got timeouts {timeouts}, expected [{_TIMEOUT}] "
        "(BROWSER_TIMEOUT_SECONDS)"
    )


def test_the_browser_child_run_gets_the_browser_timeout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _assert_the_child_run_is_bounded(render_report.open_report, tmp_path / "r.html", monkeypatch)


def test_the_child_bound_check_fails_when_the_run_has_no_timeout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Negative control: the same check on a copy that passes no timeout to the child run."""
    unbounded = mutant_of(
        render_report, "open_report", "timeout=BROWSER_TIMEOUT_SECONDS,", "timeout=None,"
    )
    if not isinstance(unbounded, types.FunctionType):
        pytest.fail("open_report is not a function in the rebuilt source")

    with pytest.raises(AssertionError, match="the browser child run got timeouts"):
        _assert_the_child_run_is_bounded(unbounded, tmp_path / "r.html", monkeypatch)
