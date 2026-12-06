"""Cost check for the elapsed wait that _wait_for_exit reports (issue #8031, issue #5108).

A wall clock on a real child that ignores SIGTERM used to bound the number in the message: at
least 1 s and under the per-test budget. A fixed upper bound fails on a loaded runner with correct
code. A stepped clock holds the number exactly now: the helper must report the gap between its two
clock reads. The negative control runs the same check on a copy that reports a constant.
"""

from __future__ import annotations

import signal
import subprocess
from types import FunctionType, SimpleNamespace
from typing import cast

import pytest

from tests import test_mutation_workspace_signals as signals
from tests.step_mutants import mutant_of

_START = 100.0
_AT_TIMEOUT = 107.5
_REPORTED = "(waited 7.5s)"


class _IgnoresTheSignal:
    """A child whose first wait runs out, and that is reaped once it is killed."""

    def __init__(self) -> None:
        self.waits = 0

    def wait(self, timeout: float | None = None) -> int:
        self.waits += 1
        if self.waits == 1:
            raise subprocess.TimeoutExpired(cmd="fake-child", timeout=timeout or 0)
        return -signal.SIGKILL

    def kill(self) -> None:
        return None


def _assert_the_message_names_the_measured_wait(
    monkeypatch: pytest.MonkeyPatch, wait_for_exit: FunctionType
) -> None:
    readings = iter([_START, _AT_TIMEOUT])
    stepped = SimpleNamespace(monotonic=lambda: next(readings))
    monkeypatch.setitem(wait_for_exit.__globals__, "time", stepped)

    with pytest.raises(pytest.fail.Exception) as failure:
        wait_for_exit(_IgnoresTheSignal(), "a child ignoring SIGTERM")

    message = str(failure.value)
    assert _REPORTED in message, f"the message must name the measured wait {_REPORTED}: {message!r}"


def test_the_message_names_the_gap_between_the_two_clock_reads(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _assert_the_message_names_the_measured_wait(
        monkeypatch, cast(FunctionType, signals._wait_for_exit)
    )


def test_the_measured_wait_check_fails_when_the_elapsed_time_is_a_constant(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Negative control: the same check on a helper that reports zero seconds every time."""
    constant = mutant_of(
        signals, "_wait_for_exit", "elapsed = time.monotonic() - start", "elapsed = 0.0"
    )
    assert isinstance(constant, FunctionType)

    with pytest.raises(AssertionError, match="the message must name"):
        _assert_the_message_names_the_measured_wait(monkeypatch, constant)
