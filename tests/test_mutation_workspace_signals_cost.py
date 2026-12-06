"""Cost check for the elapsed wait that _wait_for_exit reports (issue #8031, issue #5108).

A wall clock on a real child that ignores SIGTERM used to bound the number in the message: at
least 1 s and under the per-test budget. A fixed upper bound fails on a loaded runner with correct
code. A stepped clock holds the number exactly now: the helper must report the gap between its two
clock reads. The negative control runs the same check on a copy that reports a constant.

The fake child is _UnreapableChild from the test file that holds the helper. With reaps_after_kill
set, only its first wait runs out, and the kill ends the second.
"""

from __future__ import annotations

import re
from types import FunctionType, SimpleNamespace
from typing import TYPE_CHECKING

import pytest

from tests import test_mutation_workspace_signals as signals
from tests.require_support import require
from tests.step_mutants import mutant_of

if TYPE_CHECKING:
    from collections.abc import Callable

# The test file keeps both names private. They are read by name here, once, instead of at each use.
_wait_for_exit = vars(signals)["_wait_for_exit"]
_UnreapableChild = vars(signals)["_UnreapableChild"]
_START = 100.0
_AT_TIMEOUT = 107.5
_REPORTED = "(waited 7.5s)"
_PREFIX = f"the message must name the measured wait {_REPORTED}"


def _two_clock_reads() -> Callable[[], float]:
    """Build a clock that answers the start and the timeout reading, and nothing else.

    Returns:
        The `monotonic` function. A third call fails the test.
    """
    readings = [_START, _AT_TIMEOUT]

    def monotonic() -> float:
        require(bool(readings), "the clock was read a third time")
        return readings.pop(0)

    return monotonic


def _assert_the_message_names_the_measured_wait(
    monkeypatch: pytest.MonkeyPatch, wait_for_exit: FunctionType
) -> None:
    stepped = SimpleNamespace(monotonic=_two_clock_reads())
    monkeypatch.setitem(wait_for_exit.__globals__, "time", stepped)

    with pytest.raises(pytest.fail.Exception) as failure:
        wait_for_exit(_UnreapableChild(reaps_after_kill=True), "a child ignoring SIGTERM")

    message = str(failure.value)
    require(_REPORTED in message, f"{_PREFIX}: {message!r}")


def test_the_message_names_the_gap_between_the_two_clock_reads(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _assert_the_message_names_the_measured_wait(monkeypatch, _wait_for_exit)


def test_the_measured_wait_check_fails_when_the_elapsed_time_is_a_constant(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Negative control: the same check on a helper that reports zero seconds every time."""
    constant = mutant_of(
        signals, "_wait_for_exit", "elapsed = time.monotonic() - start", "elapsed = 0.0"
    )
    if not isinstance(constant, FunctionType):
        pytest.fail("the changed _wait_for_exit is not a function")

    with pytest.raises(AssertionError, match=re.escape(_PREFIX) + r".*waited 0\.0s"):
        _assert_the_message_names_the_measured_wait(monkeypatch, constant)
