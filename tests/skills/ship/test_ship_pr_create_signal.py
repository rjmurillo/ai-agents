"""A cancel during the PR create ends on a STOP line, on both hosts (issue #7807).

``common.run(group=True)`` kills the create's process group, then raises
KeyboardInterrupt (SIGINT) or SystemExit(128 + n) (SIGTERM, SIGHUP, SIGQUIT).
The create catches both and ends ``STOP: pr-create-failed``, exit 3, so the
run never ends with no terminal line. ``cancel_cause`` owns the wording.
"""

from __future__ import annotations

import os
import signal

import pytest

from tests.skills.ship.ship_helpers import assert_dead, publish, reap, values

posix_only = pytest.mark.skipif(os.name == "nt", reason="process groups are POSIX only")
_RERUN = "rerun publish; it detects an existing PR"
_CANCEL_SIGNALS = ("SIGINT", "SIGTERM", "SIGHUP", "SIGQUIT")


@posix_only
class TestSignalMidCreate:
    @pytest.mark.parametrize(
        ("name", "cause"),
        [
            ("SIGINT", "interrupted"),
            ("SIGTERM", "signal exit 143"),
            ("SIGHUP", "signal exit 129"),
            ("SIGQUIT", "signal exit 131"),
        ],
    )
    def test_a_signal_kills_the_grandchild_and_ends_on_a_stop_line(
        self, target, scripts, capsys, tmp_path, name, cause
    ):
        pid_file = tmp_path / "grandchild.pid"
        target.grandchild_on_create(pid_file, getattr(signal, name))
        handlers = [signal.getsignal(getattr(signal, each)) for each in _CANCEL_SIGNALS]
        try:
            code, lines = publish(scripts, capsys, target.body)
            assert code == 3, lines
            assert values(lines, "PUSH") == ["pushed"]
            assert lines[-1] == f"STOP: pr-create-failed {cause}; {_RERUN}"
            assert_dead(pid_file)
            restored = [signal.getsignal(getattr(signal, each)) for each in _CANCEL_SIGNALS]
            assert restored == handlers
        finally:
            reap(pid_file)


class TestWindowsCancel:
    """No process group on Windows, so the cancel comes from the run call itself."""

    def test_an_interrupt_ends_on_a_stop_line(self, target, scripts, capsys, monkeypatch):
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
        assert code == 3, lines
        assert created == [False]
        assert lines[-1] == f"STOP: pr-create-failed interrupted; {_RERUN}"


class TestCancelCause:
    def test_an_interrupt_is_named_interrupted(self, scripts):
        assert scripts[3].signals_mod.cancel_cause(KeyboardInterrupt()) == "interrupted"

    def test_a_system_exit_names_its_code(self, scripts):
        assert scripts[3].signals_mod.cancel_cause(SystemExit(143)) == "signal exit 143"
