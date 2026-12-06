"""Shared helpers for the subprocess_runner process-tree tests (issue #6412)."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from types import FunctionType
from typing import TYPE_CHECKING

import pytest

from tests.require_support import require

if TYPE_CHECKING:
    from collections.abc import Callable

POSIX_ONLY = pytest.mark.skipif(not hasattr(os, "killpg"), reason="process groups are POSIX-only")

_ANY_PID_GROUP = 4242  # one group for every pid, so a caller sees "no group of its own"


def _group_of_any_pid(_pid: int) -> int:
    return _ANY_PID_GROUP


def _refuse_group_signal(_pgid: int, _sig: int) -> None:
    require(condition=False, message="a group signal reached os.killpg")


def block_group_signals(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep a fake child's pid away from the real group calls.

    ``os.getpgid`` answers one group for every pid, so the caller's own-group guard sees no
    group to signal. ``os.killpg`` fails the test if anything still reaches it. Neither exists
    on Windows, so both are set with ``raising=False``. Both patches are process wide: they
    cover the ``os`` module for every caller and thread until ``monkeypatch`` undoes them.
    """
    monkeypatch.setattr("os.getpgid", _group_of_any_pid, raising=False)
    monkeypatch.setattr("os.killpg", _refuse_group_signal, raising=False)


def pin_in_rebuilt(
    monkeypatch: pytest.MonkeyPatch,
    rebuilt: FunctionType | type,
    **names: Callable[..., float | None] | float | bool,
) -> None:
    """Set module-level names inside a ``mutant_of`` copy.

    The copy runs in its own globals, so a patch on the real module never reaches it. A
    recorder or a constant the check relies on must be set here too, or the check measures the
    copy's own fresh names and fails for a reason other than the change under test.
    """
    require(isinstance(rebuilt, FunctionType), "the rebuilt object is not a function")
    for name, value in names.items():
        monkeypatch.setitem(rebuilt.__globals__, name, value)


def child(body: str) -> list[str]:
    return [sys.executable, "-c", body]


def _proc_state(pid: int) -> str | None:
    """Return the state letter from ``/proc/<pid>/stat``, or None where /proc is absent."""
    try:
        return Path(f"/proc/{pid}/stat").read_text(encoding="utf-8").rsplit(")", 1)[1].split()[0]
    except (OSError, IndexError):
        return None


def _ps_state(pid: int) -> str | None:
    """Return the state ``ps`` reports for ``pid`` (macOS has no /proc), or None."""
    try:
        result = subprocess.run(
            ["ps", "-o", "stat=", "-p", str(pid)],
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return result.stdout.strip() or None


def _exists(pid: int) -> bool:
    """True when the kernel still has an entry for ``pid``, zombie included."""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def alive(pid: int) -> bool:
    """True when ``pid`` is a running process; a zombie awaiting reaping is dead."""
    if not _exists(pid):
        return False
    state = _proc_state(pid) or _ps_state(pid)
    if state is None:
        # No state to read: either no /proc and no ps, or the pid was reaped
        # after the first probe (issue #6621). Probe again to tell them apart.
        return _exists(pid)
    return not state.startswith("Z")


def kill_if_alive(pid: int) -> None:
    """SIGKILL ``pid`` when it still runs. A process that exits first is not an error.

    The group kill can land between the ``alive`` check and ``os.kill``, so the
    process may already be gone (issue #6621). Pid 0 means no pid was read.
    """
    if not pid or not alive(pid):
        return
    try:
        os.kill(pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


def wait_dead(pid: int, seconds: float = 5.0) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if not alive(pid):
            return True
        time.sleep(0.05)
    return not alive(pid)


# Clock kept: this helper polls for a file that a real child process writes, so no count or
# injected clock can see the wait. Most callers read it after the run ended, and the file
# exists. The slowest caller, the SIGTERM test in test_subprocess_runner_tree_kill.py, starts
# the child and waits for it. Measured 2026-12-06 over 5 runs of the test files that call it:
# 0.0001 s for the callers that read after the run, and 0.1002 s in all 5 runs for the SIGTERM
# test. The bound is 5 s, which is about 50 times the slowest wait. The real outer gate is the
# 120 s per-test ``--timeout`` in pyproject.toml. A loaded runner can fail this with correct
# code.
def read_pid(pid_file: Path) -> int:
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        text = pid_file.read_text(encoding="utf-8") if pid_file.exists() else ""
        if text:
            return int(text)
        time.sleep(0.05)
    raise AssertionError("grandchild pid file was never written")
