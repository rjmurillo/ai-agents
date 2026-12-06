"""Cost checks for the group stop in scripts/run_with_receipt_child.py (issue #8031).

A wall clock on a real wrapper used to hold two facts: the stop spends the whole SIGTERM grace
window before SIGKILL, and an empty group costs no stop. A stopped clock and a fake child hold them
now, so a loaded runner cannot change the answer. Each check has a negative control that runs the
same check on a copy of the code with one expression changed.

Every group call here goes to a fake: install_group_fakes runs before each call that takes a
_FakePopen, so the fake pid never reaches the kernel.
"""

from __future__ import annotations

import signal
from pathlib import Path

import pytest

from tests.run_with_receipt_helpers import (
    POSIX_ONLY,
    _FakePopen,
    child_module,
    install_fake_popen,
    install_group_fakes,
    install_stubborn_group,
    receipt_module,
)
from tests.step_mutants import mutant_of

_START = 100.0  # the stopped clock install_stubborn_group sets


def _assert_the_grace_window_is_spent(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """The leader exits by itself, the group stays, and the stop spends its whole window."""
    proc = _FakePopen(waits=[0])
    signals = install_stubborn_group(monkeypatch, proc)
    install_fake_popen(monkeypatch, proc)

    code = receipt_module.run_command(["fake"], 16384, tmp_path, timeout_seconds=30)

    spent = child_module.time.monotonic() - _START
    assert code == 0, "the early leader exit is not a timeout"
    assert spent == pytest.approx(child_module._TERM_GRACE_S), (
        f"the grace window ran {spent:.2f}s on the stopped clock, "
        f"expected {child_module._TERM_GRACE_S}s"
    )
    assert signals == [(proc.pid, signal.SIGTERM), (proc.pid, signal.SIGKILL)]


def _assert_an_empty_group_is_left_alone(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """The leader exits by itself and its group is already empty."""
    proc = _FakePopen(waits=[0])
    signals = install_group_fakes(monkeypatch, proc)
    install_fake_popen(monkeypatch, proc)

    code = receipt_module.run_command(["fake"], 16384, tmp_path, timeout_seconds=30)

    assert code == 0
    assert signals == [], "an empty group was signalled"
    assert len(proc.wait_timeouts) == 1, f"an empty group was waited on: {proc.wait_timeouts}"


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
    monkeypatch.setattr(child_module, "_terminate_child", no_window)

    with pytest.raises(AssertionError, match="grace window ran"):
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
    """Negative control: the same check on a wrapper that stops the group without probing it."""
    always_stop = mutant_of(
        child_module,
        "_spawn_and_collect",
        "if pgid is not None and _group_alive(pgid):",
        "if pgid is not None:",
    )
    monkeypatch.setattr(child_module, "_spawn_and_collect", always_stop)

    with pytest.raises(AssertionError, match="empty group was"):
        _assert_an_empty_group_is_left_alone(monkeypatch, tmp_path)
