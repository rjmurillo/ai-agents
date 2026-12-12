"""Cost checks for the SIGTERM grace window in scripts/run_with_receipt_child.py (issue #8031).

A wall clock on a real process tree used to hold two facts: a group that ignores SIGTERM gets the
whole grace window before SIGKILL, and a leader that exits on SIGTERM ends the stop at once. A fake
child holds them now, so a loaded runner cannot change the answer. The first check counts the
bounded wait the stop makes. The second runs on a stopped clock and counts the sleeps the stop
makes. Each check has a negative control that runs the same check on a copy of the code with one
expression changed.

install_group_fakes runs before each call that takes a _FakePopen, so the fake pid never reaches
the kernel.
"""

from __future__ import annotations

import re
import signal
from collections.abc import Callable
from types import FunctionType

import pytest

from tests.require_support import require
from tests.run_with_receipt_helpers import (
    POSIX_ONLY,
    TERM_GRACE_S,
    _FakePopen,
    child_module,
    install_group_fakes,
    stopped_clock,
    terminate_child,
)
from tests.step_mutants import mutant_of

_Terminate = Callable[[_FakePopen], None]


def _assert_the_stop_waits_out_the_window(
    monkeypatch: pytest.MonkeyPatch, terminate: _Terminate
) -> None:
    """The leader ignores SIGTERM, so its bounded wait expires and SIGKILL follows."""
    proc = _FakePopen(waits=[child_module.subprocess.TimeoutExpired("fake", TERM_GRACE_S)])
    signals = install_group_fakes(monkeypatch, proc, group_alive_probes=10_000)

    terminate(proc)

    require(
        proc.wait_timeouts == [TERM_GRACE_S],
        f"the stop must wait {TERM_GRACE_S}s for the leader, it waited {proc.wait_timeouts}",
    )
    require(
        signals == [(proc.pid, signal.SIGTERM), (proc.pid, signal.SIGKILL)],
        f"the stop must send SIGTERM then SIGKILL, it sent {signals}",
    )


def _assert_the_stop_ends_at_once_when_the_group_is_gone(
    monkeypatch: pytest.MonkeyPatch, terminate: _Terminate
) -> None:
    """The leader exits on SIGTERM and takes its group along, so nothing is left to wait for."""
    proc = _FakePopen(waits=[-signal.SIGTERM])
    signals = install_group_fakes(monkeypatch, proc)
    clock = stopped_clock(monkeypatch)

    terminate(proc)

    require(not clock.sleeps, f"the stop slept {len(clock.sleeps)} times with the group gone")
    require(
        signals == [(proc.pid, signal.SIGTERM)],
        f"the group must get SIGTERM only, it got {signals}",
    )


@POSIX_ONLY
def test_a_group_that_ignores_sigterm_gets_the_whole_grace_window(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _assert_the_stop_waits_out_the_window(monkeypatch, terminate_child)


@POSIX_ONLY
def test_the_grace_wait_check_fails_when_the_leader_wait_is_not_bounded_by_the_window(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Negative control: the same check on a stop that gives the leader no time at all."""
    no_wait = mutant_of(
        child_module,
        "_terminate_child",
        "proc.wait(timeout=_TERM_GRACE_S)",
        "proc.wait(timeout=0.0)",
    )
    if not isinstance(no_wait, FunctionType):
        pytest.fail("the changed _terminate_child is not a function")
    reported = f"the stop must wait {TERM_GRACE_S}s for the leader, it waited [0.0]"

    with pytest.raises(AssertionError, match=re.escape(reported)):
        _assert_the_stop_waits_out_the_window(monkeypatch, no_wait)


@POSIX_ONLY
def test_a_group_that_exits_on_sigterm_does_not_wait_out_the_window(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _assert_the_stop_ends_at_once_when_the_group_is_gone(monkeypatch, terminate_child)


@POSIX_ONLY
def test_the_prompt_stop_check_fails_when_the_poll_loop_ignores_the_group(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Negative control: the same check on a stop that polls until the deadline, group or none."""
    polls_always = mutant_of(
        child_module,
        "_terminate_child",
        "while _group_alive(pgid) and (left := deadline - time.monotonic()) > 0:",
        "while (left := deadline - time.monotonic()) > 0:",
    )
    if not isinstance(polls_always, FunctionType):
        pytest.fail("the changed _terminate_child is not a function")

    with pytest.raises(AssertionError, match=r"the stop slept [1-9]\d* times with the group gone"):
        _assert_the_stop_ends_at_once_when_the_group_is_gone(monkeypatch, polls_always)
