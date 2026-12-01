"""``kill_child`` sends a group kill only to a live group that the child leads (issue #7907).

A group kill that reaches the wrong group ends every process in it. These tests
record ``os.killpg`` calls through a stub, so no real group kill runs against a
group the test did not create.
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

posix_only = pytest.mark.skipif(os.name == "nt", reason="process groups are POSIX only")
pytestmark = posix_only

_SLEEPER = [sys.executable, "-c", "import time; time.sleep(60)"]


def _record_killpg(monkeypatch, signals) -> list[tuple[int, int]]:
    """Replace ``os.killpg`` in ``_ship_signals`` with a recorder that sends nothing."""
    calls: list[tuple[int, int]] = []
    monkeypatch.setattr(signals.os, "killpg", lambda pgid, sig: calls.append((pgid, sig)))
    return calls


def _is_zombie(pid: int) -> bool:
    try:
        stat = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
    except OSError:
        return False
    return stat.rsplit(")", 1)[1].split()[0] == "Z"


class _FakeChild:
    """A child stand-in whose pid the test chooses. ``kill`` only records."""

    def __init__(self, pid: int) -> None:
        self.pid = pid
        self.returncode = None
        self.killed = False

    def kill(self) -> None:
        self.killed = True


class TestKillChildGroupGuard:
    def test_a_reaped_child_gets_no_group_kill(self, scripts, monkeypatch):
        """Path 1: the pid of a reaped child is free for reuse by an unrelated group leader."""
        signals = scripts[0]._signals
        child = subprocess.Popen([sys.executable, "-c", "pass"], start_new_session=True)
        child.wait()
        calls = _record_killpg(monkeypatch, signals)
        monkeypatch.setattr(signals.os, "getpgid", lambda pid: pid)  # a new leader took the pid
        with signals.Cancellation() as cancel:
            signals.kill_child(child, cancel)
        assert calls == []

    def test_a_child_that_leads_no_group_gets_no_group_kill(self, scripts, monkeypatch, capfd):
        """Path 2: a child started without setsid shares this process's group."""
        signals = scripts[0]._signals
        calls = _record_killpg(monkeypatch, signals)
        child = subprocess.Popen(_SLEEPER)
        try:
            with signals.Cancellation() as cancel:
                signals.kill_child(child, cancel)
            assert calls == []
            assert child.wait(timeout=10) == -signal.SIGKILL
            assert f"skipped the group kill: pid {child.pid} " in capfd.readouterr().err
        finally:
            child.kill()
            child.wait(timeout=10)

    @pytest.mark.skipif(sys.version_info < (3, 11), reason="Popen(process_group=) needs 3.11")
    def test_a_child_in_a_foreign_group_it_does_not_lead_gets_no_group_kill(
        self, scripts, monkeypatch, capfd
    ):
        """The leader clause alone: the group is neither the caller's nor led by the child."""
        signals = scripts[0]._signals
        calls = _record_killpg(monkeypatch, signals)
        leader = subprocess.Popen(_SLEEPER, process_group=0)  # setpgid needs one session
        member = subprocess.Popen(_SLEEPER, process_group=leader.pid)
        try:
            assert os.getpgid(member.pid) == leader.pid != os.getpgrp()
            with signals.Cancellation() as cancel:
                signals.kill_child(member, cancel)
            assert calls == []
            assert member.wait(timeout=10) == -signal.SIGKILL
            assert f"pid {member.pid} pgid {leader.pid} " in capfd.readouterr().err
        finally:
            for each in (member, leader):
                each.kill()
                each.wait(timeout=10)

    def test_the_callers_own_group_gets_no_group_kill(self, scripts, monkeypatch, capfd):
        """Path 3: a pid that names the caller's own group never reaches ``killpg``."""
        signals = scripts[0]._signals
        calls = _record_killpg(monkeypatch, signals)
        own = os.getpgrp()
        monkeypatch.setattr(signals.os, "getpgid", lambda _pid: own)
        child = _FakeChild(own)
        with signals.Cancellation() as cancel:
            signals.kill_child(child, cancel)
        assert calls == []
        assert child.killed
        assert f"pgid {own} own pgrp {own}" in capfd.readouterr().err

    def test_a_pid_with_no_process_gets_no_group_kill(self, scripts, monkeypatch, capfd):
        signals = scripts[0]._signals
        calls = _record_killpg(monkeypatch, signals)

        def gone(_pid):
            raise ProcessLookupError

        monkeypatch.setattr(signals.os, "getpgid", gone)
        child = _FakeChild(4_000_000)
        with signals.Cancellation() as cancel:
            signals.kill_child(child, cancel)
        assert calls == []
        assert child.killed
        assert capfd.readouterr().err == ""

    @pytest.mark.skipif(not os.path.exists("/proc/self/stat"), reason="reads /proc")
    def test_an_unreaped_zombie_leader_still_gets_the_group_kill(self, scripts, monkeypatch):
        """A zombie keeps its pid and group until ``Popen`` reaps it, so its hooks still die."""
        signals = scripts[0]._signals
        calls = _record_killpg(monkeypatch, signals)
        child = subprocess.Popen([sys.executable, "-c", "pass"], start_new_session=True)
        try:
            deadline = time.monotonic() + 10
            while not _is_zombie(child.pid) and time.monotonic() < deadline:
                time.sleep(0.02)
            assert _is_zombie(child.pid)
            assert child.returncode is None
            with signals.Cancellation() as cancel:
                signals.kill_child(child, cancel)
            assert calls == [(child.pid, signal.SIGKILL)]
        finally:
            child.wait(timeout=10)

    @pytest.mark.skipif(not os.path.exists("/proc/self/stat"), reason="reads /proc")
    @pytest.mark.skipif(not hasattr(os, "WNOWAIT"), reason="needs os.waitid with WNOWAIT")
    def test_a_zombie_leader_hidden_from_getpgid_still_gets_the_group_kill(
        self, scripts, monkeypatch
    ):
        """macOS: ``getpgid`` raises for an unreaped zombie, and ``waitid`` must not reap it."""
        signals = scripts[0]._signals
        calls: list[tuple[int, bool]] = []
        monkeypatch.setattr(
            signals.os, "killpg", lambda pgid, _sig: calls.append((pgid, _is_zombie(pgid)))
        )
        child = subprocess.Popen([sys.executable, "-c", "pass"], start_new_session=True)
        try:
            deadline = time.monotonic() + 10
            while not _is_zombie(child.pid) and time.monotonic() < deadline:
                time.sleep(0.02)
            assert _is_zombie(child.pid)

            def hidden(_pid):
                raise ProcessLookupError

            monkeypatch.setattr(signals.os, "getpgid", hidden)
            with signals.Cancellation() as cancel:
                signals.kill_child(child, cancel)
            assert calls == [(child.pid, True)]  # still unreaped when the group kill ran
        finally:
            child.wait(timeout=10)

    def test_a_live_group_leader_gets_the_group_kill(self, scripts, monkeypatch):
        """The guard lets a live leader through; the group kill itself is stubbed."""
        signals = scripts[0]._signals
        calls = _record_killpg(monkeypatch, signals)
        child = subprocess.Popen(_SLEEPER, start_new_session=True)
        try:
            with signals.Cancellation() as cancel:
                signals.kill_child(child, cancel)
            assert calls == [(child.pid, signal.SIGKILL)]
            assert child.wait(timeout=10) == -signal.SIGKILL
        finally:
            child.kill()
            child.wait(timeout=10)


class TestRunCleanupAfterReap:
    def test_a_signal_after_communicate_reaped_the_child_sends_no_group_kill(
        self, scripts, monkeypatch
    ):
        """Path 1 through ``run``: the cleanup runs after ``communicate`` reaped the child."""
        common = scripts[0]
        calls = _record_killpg(monkeypatch, common._signals)

        class InterruptAfterReap(subprocess.Popen):
            def communicate(self, *args, **kwargs):
                super().communicate(*args, **kwargs)
                assert self.returncode is not None
                raise KeyboardInterrupt

        monkeypatch.setattr(common.subprocess, "Popen", InterruptAfterReap)
        monkeypatch.setattr(common._signals.os, "getpgid", lambda pid: pid)  # pid reused
        with pytest.raises(KeyboardInterrupt):
            common.run([sys.executable, "-c", "pass"], group=True)
        assert calls == []

    def test_a_spawn_failure_sends_no_group_kill(self, scripts, monkeypatch):
        """Regression pin, not a fail-before test: a failed ``Popen`` never reaches the cleanup."""
        common = scripts[0]
        calls = _record_killpg(monkeypatch, common._signals)
        done = common.run(["/nonexistent-ship-binary-7907"], group=True)
        assert done.returncode == 127
        assert calls == []


class TestKillChildRefusesUnsafePids:
    """A pid of 1 or a non-int never reaches ``os.kill`` or ``os.killpg`` (issue #7907).

    ``kill(-1, SIGKILL)`` ends every process the user owns. Each test replaces
    ``os.killpg``, ``os.kill`` and ``os.getpgid`` with recorders, so no real signal
    function runs on a pid or group the test did not create.
    """

    @staticmethod
    def _record_all(monkeypatch, signals, getpgid) -> list[tuple]:
        calls: list[tuple] = []
        monkeypatch.setattr(signals.os, "killpg", lambda *a: calls.append(("killpg", *a)))
        monkeypatch.setattr(signals.os, "kill", lambda *a: calls.append(("kill", *a)))
        monkeypatch.setattr(signals.os, "getpgid", getpgid)
        return calls

    def test_pid_one_with_a_matching_group_gets_no_signal(self, scripts, monkeypatch, capfd):
        """The hole in the first guard: getpgid(1) is 1, which is not the caller's group."""
        signals = scripts[0]._signals
        calls = self._record_all(monkeypatch, signals, lambda pid: pid)
        child = _FakeChild(1)
        with signals.Cancellation() as cancel:
            signals.kill_child(child, cancel)
        assert calls == []
        assert child.killed is False
        assert "refused to signal pid 1" in capfd.readouterr().err

    @pytest.mark.parametrize("pid", [0, -1, -5])
    def test_pid_zero_or_negative_gets_no_signal(self, scripts, monkeypatch, pid):
        signals = scripts[0]._signals
        calls = self._record_all(monkeypatch, signals, lambda pid: pid)
        child = _FakeChild(pid)
        with signals.Cancellation() as cancel:
            signals.kill_child(child, cancel)
        assert calls == []
        assert child.killed is False

    def test_a_mock_pid_gets_no_signal(self, scripts, monkeypatch):
        """A MagicMock pid is what the mutation runs passed; getpgid then returned 1."""
        from unittest.mock import MagicMock

        signals = scripts[0]._signals
        calls = self._record_all(monkeypatch, signals, lambda pid: 1)
        child = _FakeChild(MagicMock())
        with signals.Cancellation() as cancel:
            signals.kill_child(child, cancel)
        assert calls == []
        assert child.killed is False

    def test_a_bool_pid_gets_no_signal(self, scripts, monkeypatch):
        signals = scripts[0]._signals
        calls = self._record_all(monkeypatch, signals, lambda pid: pid)
        child = _FakeChild(True)
        with signals.Cancellation() as cancel:
            signals.kill_child(child, cancel)
        assert calls == []

    def test_a_non_int_group_gets_no_group_kill(self, scripts, monkeypatch):
        """A pgid that is not an int must not reach killpg, even when it equals the pid.

        ``_AlwaysEqual`` compares equal to the child pid, so only the type check stops it.
        """

        class _AlwaysEqual:
            def __eq__(self, other: object) -> bool:
                return True

            def __hash__(self) -> int:
                return 0

        signals = scripts[0]._signals
        calls = self._record_all(monkeypatch, signals, lambda pid: _AlwaysEqual())
        child = _FakeChild(os.getpid() + 100000)
        with signals.Cancellation() as cancel:
            signals.kill_child(child, cancel)
        assert calls == []
        assert child.killed is True  # the non-group path stays

    def test_pid_one_without_cancellation_gets_no_signal(self, scripts, monkeypatch):
        signals = scripts[0]._signals
        calls = self._record_all(monkeypatch, signals, lambda pid: pid)
        child = _FakeChild(1)
        signals.kill_child(child, None)
        assert calls == []
        assert child.killed is False

    def test_a_valid_leader_still_gets_the_group_kill(self, scripts, monkeypatch):
        signals = scripts[0]._signals
        pid = os.getpid() + 100000
        calls = self._record_all(monkeypatch, signals, lambda p: p)
        child = _FakeChild(pid)
        with signals.Cancellation() as cancel:
            signals.kill_child(child, cancel)
        assert calls == [("killpg", pid, signal.SIGKILL)]
        assert child.killed is True
