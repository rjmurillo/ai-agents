"""The fake child of the run_with_receipt tests must not give its invented pid to the kernel.

`_FakePopen.pid` names no process this suite started. On the host it can name a
live process or group, so `install_fake_popen` refuses every signal and group
lookup that takes it. No test here sends a signal to that pid.
"""

from __future__ import annotations

import os
import signal
import subprocess

import pytest

from tests.run_with_receipt_helpers import (
    POSIX_ONLY,
    _FakePopen,
    child_module,
    install_fake_popen,
    install_group_fakes,
    receipt_module,
)


class TestFakePidNeverReachesTheKernel:
    @pytest.mark.parametrize("sign", [1, -1], ids=["process", "group"])
    def test_a_signal_to_the_fake_pid_fails_the_test(self, monkeypatch, sign):
        proc = _FakePopen()
        install_fake_popen(monkeypatch, proc)
        with pytest.raises(AssertionError, match="fake pid"):
            os.kill(sign * proc.pid, 0)

    @POSIX_ONLY
    @pytest.mark.parametrize("name", ["killpg", "getpgid"])
    def test_a_group_call_on_the_fake_pid_fails_the_test(self, monkeypatch, name):
        proc = _FakePopen()
        install_fake_popen(monkeypatch, proc)
        args = (proc.pid, 0) if name == "killpg" else (proc.pid,)
        with pytest.raises(AssertionError, match=f"os.{name}"):
            getattr(os, name)(*args)

    def test_the_refusal_is_not_an_oserror(self, monkeypatch):
        """The script suppresses OSError around a group signal; the refusal must pass through."""
        proc = _FakePopen()
        install_fake_popen(monkeypatch, proc)
        with pytest.raises(AssertionError) as raised:
            os.kill(proc.pid, 0)
        assert not isinstance(raised.value, OSError)

    def test_another_target_goes_to_the_real_function(self, monkeypatch):
        install_fake_popen(monkeypatch, _FakePopen())
        assert os.kill(os.getpid(), 0) is None  # signal 0 to this process: a probe only

    @POSIX_ONLY
    def test_a_lookup_of_the_callers_own_group_still_works(self, monkeypatch):
        own = os.getpgid(0)
        install_fake_popen(monkeypatch, _FakePopen())
        assert os.getpgid(0) == own

    @POSIX_ONLY
    @pytest.mark.parametrize("fakes_first", [True, False])
    def test_group_fakes_a_test_installed_are_kept(self, monkeypatch, fakes_first):
        proc = _FakePopen()
        if fakes_first:
            signals = install_group_fakes(monkeypatch, proc)
            install_fake_popen(monkeypatch, proc)
        else:
            install_fake_popen(monkeypatch, proc)
            signals = install_group_fakes(monkeypatch, proc)
        os.killpg(proc.pid, signal.SIGTERM)
        assert signals == [(proc.pid, signal.SIGTERM)]
        assert os.getpgid(proc.pid) == proc.pid


@POSIX_ONLY
class TestAStopThatNoTestFaked:
    """A stop path reached with no group fakes fails the test before any signal goes out."""

    def test_a_timeout_with_group_support_on_is_refused(self, monkeypatch, tmp_path):
        proc = _FakePopen(waits=[subprocess.TimeoutExpired(["fake"], 2), -9])
        install_fake_popen(monkeypatch, proc)
        monkeypatch.setattr(child_module, "_SUPPORTS_PGROUP", True, raising=False)
        with pytest.raises(AssertionError, match=r"os\.killpg\(4321\)"):
            receipt_module.run_command(["fake"], 16384, tmp_path, timeout_seconds=2)
        assert proc.kill_calls == 0

    def test_a_group_lookup_by_the_fake_pid_is_refused(self, monkeypatch):
        proc = _FakePopen()
        install_fake_popen(monkeypatch, proc)
        with pytest.raises(AssertionError, match=r"os\.getpgid\(4321\)"):
            child_module._own_group(proc.pid)
