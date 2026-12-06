"""Cost checks for the SIGTERM grace window in scripts/run_with_receipt_child.py (issue #8031).

A wall clock on a real process tree used to hold two facts: a group that ignores SIGTERM gets the
whole grace window before SIGKILL, and a leader that exits on SIGTERM ends the stop at once. A fake
child and a stopped clock hold them now. The first check counts the bounded wait the stop makes,
and the second counts the sleeps the stop makes. Each check has a negative control that runs the
same check on a copy of the code with one expression changed.

install_group_fakes runs before each call that takes a _FakePopen, so the fake pid never reaches
the kernel.
"""

from __future__ import annotations

import signal
import subprocess
from collections.abc import Callable
from typing import cast

import pytest

from tests.run_with_receipt_helpers import (
    POSIX_ONLY,
    _FakePopen,
    child_module,
    install_group_fakes,
)
from tests.step_mutants import mutant_of

_Terminate = Callable[[_FakePopen], None]


def _assert_the_stop_waits_out_the_window(
    monkeypatch: pytest.MonkeyPatch, terminate: _Terminate
) -> None:
    """The leader ignores SIGTERM, so its bounded wait expires and SIGKILL follows."""
    grace = child_module._TERM_GRACE_S
    proc = _FakePopen(waits=[subprocess.TimeoutExpired("fake", grace)])
    signals = install_group_fakes(monkeypatch, proc, group_alive_probes=10_000)

    terminate(proc)

    assert proc.wait_timeouts == [grace], (
        f"the stop must wait {grace}s for the leader, it waited {proc.wait_timeouts}"
    )
    assert signals == [(proc.pid, signal.SIGTERM), (proc.pid, signal.SIGKILL)]


def _assert_the_stop_ends_at_once_when_the_group_is_gone(
    monkeypatch: pytest.MonkeyPatch, terminate: _Terminate
) -> None:
    """The leader exits on SIGTERM and takes its group along, so nothing is left to wait for."""
    proc = _FakePopen(waits=[-signal.SIGTERM])
    signals = install_group_fakes(monkeypatch, proc)
    sleeps: list[float] = []
    clock = {"now": 100.0}

    def sleep(seconds: float) -> None:
        sleeps.append(seconds)
        clock["now"] += seconds

    monkeypatch.setattr(child_module.time, "sleep", sleep)
    monkeypatch.setattr(child_module.time, "monotonic", lambda: clock["now"])

    terminate(proc)

    assert sleeps == [], f"the stop slept {len(sleeps)} times with the group gone"
    assert signals == [(proc.pid, signal.SIGTERM)]


@POSIX_ONLY
def test_a_group_that_ignores_sigterm_gets_the_whole_grace_window(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _assert_the_stop_waits_out_the_window(monkeypatch, child_module._terminate_child)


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

    with pytest.raises(AssertionError, match="the stop must wait"):
        _assert_the_stop_waits_out_the_window(monkeypatch, cast(_Terminate, no_wait))


@POSIX_ONLY
def test_a_group_that_exits_on_sigterm_does_not_wait_out_the_window(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _assert_the_stop_ends_at_once_when_the_group_is_gone(monkeypatch, child_module._terminate_child)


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

    with pytest.raises(AssertionError, match="the stop slept"):
        _assert_the_stop_ends_at_once_when_the_group_is_gone(
            monkeypatch, cast(_Terminate, polls_always)
        )
