"""A cancel during the PR create ends on a STOP line, on both hosts (issue #7807).

``common.run(group=True)`` triggers group cleanup, then raises
KeyboardInterrupt (SIGINT) or SystemExit(128 + n) (SIGTERM, SIGHUP, SIGQUIT).
The create catches both and ends ``STOP: pr-create-failed``, exit 3, so the
run never ends with no terminal line. ``cancel_cause`` owns the wording.
"""

from __future__ import annotations

import os
import signal

import pytest

from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal
from tests.skills.ship.ship_helpers import (
    assert_dead,
    default_signal_handlers,
    publish,
    reap,
    values,
)

posix_only = pytest.mark.skipif(os.name == "nt", reason="process groups are POSIX only")
_RERUN = "rerun publish; it detects an existing PR"
_CANCEL_SIGNALS = ("SIGINT", "SIGTERM", "SIGHUP", "SIGQUIT")
_STOP_EXIT = 3


@posix_only
@pytest.mark.parametrize(
    "cancel",
    [
        ("SIGINT", "interrupted", False),
        ("SIGTERM", "signal exit 143", False),
        ("SIGHUP", "signal exit 129", False),
        ("SIGQUIT", "signal exit 131", False),
        pytest.param(("SIGINT", "interrupted", True), id="ignored-SIGINT"),
        pytest.param(("SIGTERM", "signal exit 143", True), id="ignored-SIGTERM"),
        pytest.param(("SIGHUP", "signal exit 129", True), id="ignored-SIGHUP"),
        pytest.param(("SIGQUIT", "signal exit 131", True), id="ignored-SIGQUIT"),
    ],
)
def test_a_signal_kills_the_grandchild_and_ends_on_a_stop_line(
    target, scripts, capsys, tmp_path, cancel
):
    name, cause, initially_ignored = cancel
    signum = getattr(signal, name)
    pid_file = tmp_path / "grandchild.pid"
    target.grandchild_on_create(pid_file, signum)
    previous = signal.getsignal(signum)
    try:
        if initially_ignored:
            signal.signal(signum, signal.SIG_IGN)
        inherited = signal.getsignal(signum)
        with default_signal_handlers(signum):
            handlers = [signal.getsignal(getattr(signal, each)) for each in _CANCEL_SIGNALS]
            code, lines = publish(scripts, capsys, target.body)
            verify(code == _STOP_EXIT, str(lines))
            verify_equal(values(lines, "PUSH"), ["pushed"])
            verify_equal(lines[-1], f"STOP: pr-create-failed {cause}; {_RERUN}")
            assert_dead(pid_file)
            restored = [signal.getsignal(getattr(signal, each)) for each in _CANCEL_SIGNALS]
            verify_equal(restored, handlers)
        verify_equal(signal.getsignal(signum), inherited)
    finally:
        signal.signal(signum, previous)
        reap(pid_file)


def test_an_interrupt_ends_on_a_stop_line_on_windows(target, scripts, capsys, monkeypatch):
    common = scripts[0]
    real_run = common.run
    created: list[bool] = []

    def run(argv, *args, **kwargs):
        if target.token in argv:
            created.append(kwargs["group"])
            raise KeyboardInterrupt
        return real_run(argv, *args, **kwargs)

    monkeypatch.setattr(common, "on_windows", lambda: True)
    monkeypatch.setattr(common, "run", run)
    code, lines = publish(scripts, capsys, target.body)
    verify(code == _STOP_EXIT, str(lines))
    verify_equal(created, [False])
    verify_equal(lines[-1], f"STOP: pr-create-failed interrupted; {_RERUN}")


def test_an_interrupt_is_named_interrupted(scripts):
    verify_equal(scripts[3].signals_mod.cancel_cause(KeyboardInterrupt()), "interrupted")


def test_a_system_exit_names_its_code(scripts):
    verify_equal(scripts[3].signals_mod.cancel_cause(SystemExit(143)), "signal exit 143")
