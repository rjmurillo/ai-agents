"""The fake child of the run_with_receipt tests must not give its invented pid to the kernel.

`_FakePopen.pid` names no process this suite started. On the host it can name a
live process or group, so `install_fake_popen` refuses every signal and group
lookup that takes it. No test here sends a signal to that pid: each test that
gives the fake pid to `os.kill` or `os.killpg` puts a tripwire under the guard first.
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


class _KernelReachedError(Exception):
    """Raised in place of a real signal. Not an OSError, so the script cannot suppress it."""


def _install_tripwire(monkeypatch) -> None:
    """Put functions under the guard that raise where `os.kill` and `os.killpg` would signal.

    If the guard or a group fake is missing, the test fails on this error and no
    signal goes out.
    """

    def tripwire(name: str):
        def reached(target: int, sig: int) -> None:
            raise _KernelReachedError(f"os.{name}({target!r}, {sig!r})")

        return reached

    for name in ("kill", "killpg"):
        if hasattr(os, name):  # no killpg on Windows
            monkeypatch.setattr(os, name, tripwire(name))


class TestFakePidNeverReachesTheKernel:
    @pytest.mark.parametrize("sign", [1, -1], ids=["process", "group"])
    def test_a_signal_to_the_fake_pid_fails_the_test(self, monkeypatch, sign):
        proc = _FakePopen()
        _install_tripwire(monkeypatch)
        install_fake_popen(monkeypatch, proc)
        with pytest.raises(AssertionError, match=r"fake pid: replace os\.kill"):
            os.kill(sign * proc.pid, 0)

    @POSIX_ONLY
    @pytest.mark.parametrize("name", ["killpg", "getpgid"])
    def test_a_group_call_on_the_fake_pid_fails_the_test(self, monkeypatch, name):
        proc = _FakePopen()
        _install_tripwire(monkeypatch)
        install_fake_popen(monkeypatch, proc)
        args = (proc.pid, 0) if name == "killpg" else (proc.pid,)
        with pytest.raises(AssertionError, match=rf"os\.{name}\(.*install_group_fakes"):
            getattr(os, name)(*args)

    def test_the_refusal_is_not_an_oserror(self, monkeypatch):
        """The script suppresses OSError around a group signal; the refusal must pass through."""
        proc = _FakePopen()
        _install_tripwire(monkeypatch)
        install_fake_popen(monkeypatch, proc)
        with pytest.raises(AssertionError) as raised:
            os.kill(proc.pid, 0)
        assert not isinstance(raised.value, OSError)

    @POSIX_ONLY  # signal 0 is a probe on POSIX only; Windows reads 0 as a console event
    def test_another_target_goes_to_the_real_function(self, monkeypatch):
        install_fake_popen(monkeypatch, _FakePopen())
        assert os.kill(os.getpid(), 0) is None

    @POSIX_ONLY
    def test_a_lookup_of_the_callers_own_group_still_works(self, monkeypatch):
        own = os.getpgid(0)
        install_fake_popen(monkeypatch, _FakePopen())
        assert os.getpgid(0) == own

    @POSIX_ONLY
    @pytest.mark.parametrize("fakes_first", [True, False])
    def test_group_fakes_a_test_installed_are_kept(self, monkeypatch, fakes_first):
        proc = _FakePopen()
        _install_tripwire(monkeypatch)
        if fakes_first:
            signals = install_group_fakes(monkeypatch, proc)
            install_fake_popen(monkeypatch, proc)
        else:
            install_fake_popen(monkeypatch, proc)
            signals = install_group_fakes(monkeypatch, proc)
        os.killpg(proc.pid, signal.SIGTERM)
        assert signals == [(proc.pid, signal.SIGTERM)]
        assert os.getpgid(proc.pid) == proc.pid

    @pytest.mark.parametrize(
        "name, sign",
        [("kill", 1), ("kill", -1), pytest.param("killpg", 1, marks=POSIX_ONLY)],
    )
    def test_the_tripwire_stops_a_signal_when_no_other_layer_is_there(
        self, monkeypatch, name, sign
    ):
        """Edge: with no guard and no group fake, the tripwire is what the call reaches.

        A recorder sits under the tripwire, so a tripwire that does not install
        fails this test and still sends nothing.
        """
        proc = _FakePopen()
        below: list[tuple[int, int]] = []
        for api in ("kill", "killpg"):
            if hasattr(os, api):
                monkeypatch.setattr(os, api, lambda target, sig: below.append((target, sig)))
        _install_tripwire(monkeypatch)
        target = sign * proc.pid
        with pytest.raises(_KernelReachedError, match=rf"os\.{name}\({target}, "):
            getattr(os, name)(target, signal.SIGTERM)
        assert below == []


@POSIX_ONLY
class TestAStopThatNoTestFaked:
    """A stop path reached with no group fakes fails the test before any signal goes out."""

    def test_a_timeout_with_group_support_on_is_refused(self, monkeypatch, tmp_path):
        proc = _FakePopen(waits=[subprocess.TimeoutExpired(["fake"], 2), -9])
        _install_tripwire(monkeypatch)
        install_fake_popen(monkeypatch, proc)
        monkeypatch.setattr(child_module, "_SUPPORTS_PGROUP", True, raising=False)
        with pytest.raises(AssertionError, match=rf"os\.killpg\({proc.pid}, "):
            receipt_module.run_command(["fake"], 16384, tmp_path, timeout_seconds=2)
        assert proc.kill_calls == 0

    def test_a_wrapper_that_forwards_to_the_kernel_is_guarded_too(self, monkeypatch):
        """A function a test put on `os.killpg` first is not a reason to skip the guard."""
        proc = _FakePopen()
        _install_tripwire(monkeypatch)
        install_fake_popen(monkeypatch, proc)
        with pytest.raises(AssertionError, match="fake pid"):
            os.killpg(proc.pid, signal.SIGTERM)
        with pytest.raises(_KernelReachedError):  # another target goes to the wrapper
            os.killpg(proc.pid + 1, signal.SIGTERM)

    def test_a_group_lookup_by_the_fake_pid_is_refused(self, monkeypatch):
        proc = _FakePopen()
        install_fake_popen(monkeypatch, proc)
        with pytest.raises(AssertionError, match=rf"os\.getpgid\({proc.pid}\)"):
            child_module._own_group(proc.pid)
