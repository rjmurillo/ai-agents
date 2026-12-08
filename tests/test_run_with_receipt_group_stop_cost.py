"""Cost checks for the group stop in scripts/run_with_receipt_child.py (issue #8031).

A wall clock on a real wrapper used to hold two facts: the stop spends the whole SIGTERM grace
window before SIGKILL, and an empty group costs no stop. A stopped clock and a fake child hold them
now, so a loaded runner cannot change the answer. Each check has a negative control that runs the
same check on a copy of the code with one expression changed. The empty group check has two
controls, one for the signal count and one for the wait count.

Every group call here goes to a fake: install_group_fakes runs before each call that takes a
_FakePopen, so the fake pid never reaches the kernel.
"""

from __future__ import annotations

import re
import signal
from types import FunctionType
from typing import TYPE_CHECKING

import pytest

from tests.require_support import require
from tests.run_with_receipt_helpers import (
    POSIX_ONLY,
    TERM_GRACE_S,
    _FakePopen,
    child_module,
    install_fake_popen,
    install_group_fakes,
    receipt_module,
    stopped_clock,
)
from tests.step_mutants import mutant_of

if TYPE_CHECKING:
    from pathlib import Path


def _assert_the_grace_window_is_spent(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """The leader exits by itself, the group stays, and the stop spends its whole window."""
    proc = _FakePopen(waits=[0])
    signals = install_group_fakes(monkeypatch, proc, group_alive_probes=10_000)
    clock = stopped_clock(monkeypatch)
    install_fake_popen(monkeypatch, proc)

    code = receipt_module.run_command(["fake"], 16384, tmp_path, timeout_seconds=30)

    spent = clock.now - clock.start
    require(code == 0, f"the early leader exit is not a timeout, the code was {code}")
    require(
        spent == pytest.approx(TERM_GRACE_S),
        f"the grace window ran {spent:.2f}s on the stopped clock, expected {TERM_GRACE_S}s",
    )
    require(
        signals == [(proc.pid, signal.SIGTERM), (proc.pid, signal.SIGKILL)],
        f"the stop must send SIGTERM then SIGKILL, it sent {signals}",
    )


def _assert_an_empty_group_is_left_alone(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """The leader exits by itself and its group is already empty."""
    proc = _FakePopen(waits=[0])
    signals = install_group_fakes(monkeypatch, proc)
    install_fake_popen(monkeypatch, proc)

    code = receipt_module.run_command(["fake"], 16384, tmp_path, timeout_seconds=30)

    require(code == 0, f"the early leader exit is not a timeout, the code was {code}")
    require(not signals, f"an empty group was signalled: {signals}")
    require(len(proc.wait_timeouts) == 1, f"an empty group was waited on: {proc.wait_timeouts}")


@POSIX_ONLY
def test_the_grace_window_is_spent_after_an_early_leader_exit(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _assert_the_grace_window_is_spent(monkeypatch, tmp_path)


@POSIX_ONLY
def test_the_grace_window_check_fails_when_the_deadline_is_zero(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Negative control: the same check on a stop whose deadline is the moment it starts."""
    no_window = mutant_of(
        child_module,
        "_terminate_child",
        "deadline = time.monotonic() + _TERM_GRACE_S",
        "deadline = time.monotonic() + 0.0",
    )
    if not isinstance(no_window, FunctionType):
        pytest.fail("the changed _terminate_child is not a function")
    monkeypatch.setattr(child_module, "_terminate_child", no_window)
    reported = f"the grace window ran 0.00s on the stopped clock, expected {TERM_GRACE_S}s"

    with pytest.raises(AssertionError, match=re.escape(reported)):
        _assert_the_grace_window_is_spent(monkeypatch, tmp_path)


@POSIX_ONLY
def test_an_empty_group_is_neither_signalled_nor_waited_on(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _assert_an_empty_group_is_left_alone(monkeypatch, tmp_path)


@POSIX_ONLY
def test_the_empty_group_check_fails_when_the_existence_probe_is_dropped(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Negative control for the signal count: a wrapper that stops the group without probing it."""
    always_stop = mutant_of(
        child_module,
        "_spawn_and_collect",
        "if pgid is not None and _group_alive(pgid):",
        "if pgid is not None:",
    )
    if not isinstance(always_stop, FunctionType):
        pytest.fail("the changed _spawn_and_collect is not a function")
    monkeypatch.setattr(child_module, "_spawn_and_collect", always_stop)

    with pytest.raises(AssertionError, match="an empty group was signalled"):
        _assert_an_empty_group_is_left_alone(monkeypatch, tmp_path)


@POSIX_ONLY
def test_the_empty_group_check_fails_when_the_group_is_waited_on_without_a_signal(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Negative control for the wait count: a wrapper that waits on the group and sends nothing."""
    waits_only = mutant_of(
        child_module,
        "_spawn_and_collect",
        "if pgid is not None and _group_alive(pgid):\n                _terminate_child(proc, pgid)",
        "if pgid is not None:\n                proc.wait(timeout=_TERM_GRACE_S)",
    )
    if not isinstance(waits_only, FunctionType):
        pytest.fail("the changed _spawn_and_collect is not a function")
    monkeypatch.setattr(child_module, "_spawn_and_collect", waits_only)

    # The first wait is the leader's own, bounded by the 30 s deadline. The second is the mutant's.
    reported = rf"an empty group was waited on: \[\d+\.\d+, {re.escape(str(TERM_GRACE_S))}\]"

    with pytest.raises(AssertionError, match=reported):
        _assert_an_empty_group_is_left_alone(monkeypatch, tmp_path)
