"""A killed ``pre_pr.py --jobs`` run leaves no worker process behind.

``test_pre_pr_pool.py`` covers a pool whose caller lives. This file kills the
caller: a lefthook timeout or a push driver that gave up ends the hook with a
signal, and a hook that is killed cannot shut its pool down.

Coverage:

- negative: the caller dies by ``SIGKILL`` and by ``SIGTERM`` while both workers
  are inside a gate; its process group is then empty, so the workers, the
  forkserver, and the resource tracker are all gone.

The tests start real processes, because the claim is about which processes are
still alive.
"""

from __future__ import annotations

import contextlib
import os
import signal
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

import pytest

from tests.validation import pre_pr_pool_gates as gates

REPO_ROOT = Path(__file__).resolve().parents[2]

# A caller that starts two gates that never return, then waits to be killed.
_CALLER_THAT_WAITS = """
import argparse, time
from pathlib import Path
from scripts.validation import pre_pr_pool
from tests.validation import pre_pr_pool_gates as gates

args = argparse.Namespace(quick=False)
with pre_pr_pool.open_gate_pool(gates.REGISTRY, Path.cwd(), args, 2) as pool:
    for _ in range(2):
        pool.submit(gates.WAITS_TO_BE_KILLED, lambda: True)
    time.sleep(120)
"""


def _wait_until(done: Callable[[], bool], seconds: float) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if done():
            return True
        time.sleep(0.1)
    return done()


def _group_is_empty(group: int) -> bool:
    try:
        os.killpg(group, 0)
    except ProcessLookupError:
        return True
    return False


@pytest.mark.skipif(sys.platform == "win32", reason="no forkserver and no process groups")
class TestWorkersEndWithTheCaller:
    """A killed hook must leave no worker behind.

    Killing only the caller of ``pre_pr.py --jobs 8`` left its forkserver, its
    resource tracker, and its workers alive for as long as anyone looked (11
    processes, 90s, measured 2026-12-15). Each worker now ends when the process
    that started the pool is gone.
    """

    @pytest.mark.parametrize("kill_with", [signal.SIGKILL, signal.SIGTERM])
    def test_no_process_outlives_a_killed_caller(self, tmp_path: Path, kill_with: int) -> None:
        caller = subprocess.Popen(
            [sys.executable, "-c", _CALLER_THAT_WAITS],
            cwd=REPO_ROOT,
            env={**os.environ, gates.PID_DIR_ENV: str(tmp_path)},
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        try:
            # Both workers are inside a gate before the caller dies.
            assert _wait_until(lambda: len(list(tmp_path.glob("*.pid"))) == 2, 60)

            caller.send_signal(kill_with)
            caller.wait(timeout=30)

            # The caller led its own process group, so an empty group means the
            # workers, the forkserver, and the resource tracker are all gone.
            assert _wait_until(lambda: _group_is_empty(caller.pid), 30)
        finally:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(caller.pid, signal.SIGKILL)
            caller.wait(timeout=30)
