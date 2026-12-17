"""A killed ``pre_pr.py --jobs`` run leaves no worker process behind.

``test_pre_pr_pool.py`` covers a pool whose caller lives. This file kills the
caller: a lefthook timeout or a push driver that gave up ends the hook with a
signal, and a hook that is killed cannot shut its pool down.

Coverage:

- negative: the caller dies by ``SIGKILL`` and by ``SIGTERM`` while both workers
  are inside a gate; its process group is then empty, so the workers, the
  forkserver, and the resource tracker are all gone.
- edge: a gate's child process runs in a session of its own, outside the
  caller's process group; it is gone too, because the worker stops through
  the gate and the gate stops its child. The children of a gate that waits on
  threads are gone too: that gate does not unwind, so the worker kills them at
  its hard exit.

The tests start real processes, because the claim is about which processes are
still alive. Each wait is short enough that a failed test ends inside the
suite's per-test timeout.
"""

from __future__ import annotations

import contextlib
import os
import signal
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from scripts.validation import pre_pr_pool_worker
from tests.lib.expectations import expect
from tests.validation import pre_pr_pool_gates as gates

REPO_ROOT = Path(__file__).resolve().parents[2]
_SOONER_THAN_THE_HARD_EXIT = pre_pr_pool_worker._STOP_GRACE_SECONDS - 2

# A caller that starts two gates that never return, then waits to be killed.
# The gate to start is the first argument.
_CALLER_THAT_WAITS = """
import argparse, os, sys, time
from pathlib import Path
from scripts.validation import pre_pr_pool
from tests.validation import pre_pr_pool_gates as gates

args = argparse.Namespace(quick=False, pid_dir=os.environ[gates.PID_DIR_ENV])
with pre_pr_pool.open_gate_pool(gates.REGISTRY, Path.cwd(), args, 2) as pool:
    for _ in range(2):
        pool.submit(int(sys.argv[1]), lambda: True)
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


def _is_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


@contextlib.contextmanager
def _caller(gate: int, pid_dir: Path) -> Iterator[subprocess.Popen[bytes]]:
    """Start the caller as the leader of a new process group; kill the group after."""
    caller = subprocess.Popen(
        [sys.executable, "-c", _CALLER_THAT_WAITS, str(gate)],
        cwd=REPO_ROOT,
        env={**os.environ, gates.PID_DIR_ENV: str(pid_dir)},
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    try:
        yield caller
    finally:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(caller.pid, signal.SIGKILL)
        caller.wait(timeout=10)


@pytest.mark.skipif(sys.platform == "win32", reason="no forkserver and no process groups")
class TestWorkersEndWithTheCaller:
    """A killed hook must leave no worker behind.

    Without the watch in ``pre_pr_pool_worker._end_with_the_caller``, killing only
    the caller leaves its forkserver, its resource tracker, and its workers
    alive, and these tests fail.
    """

    @staticmethod
    @pytest.mark.parametrize("kill_with", [signal.SIGKILL, signal.SIGTERM])
    def test_no_process_outlives_a_killed_caller(tmp_path: Path, kill_with: int) -> None:
        with _caller(gates.WAITS_TO_BE_KILLED, tmp_path) as caller:
            # Both workers are inside a gate before the caller dies.
            expect(
                _wait_until(lambda: len(list(tmp_path.glob("*.pid"))) == 2, 30),
                '_wait_until(lambda: len(list(tmp_path.glob("*.pid"))) == 2, 30)',
            )

            caller.send_signal(kill_with)
            caller.wait(timeout=10)

            # The caller led its own process group, so an empty group means the
            # workers, the forkserver, and the resource tracker are all gone.
            # Sooner than the hard exit: the workers stopped through their gates.
            expect(
                _wait_until(lambda: _group_is_empty(caller.pid), _SOONER_THAN_THE_HARD_EXIT),
                "_wait_until(lambda: _group_is_empty(caller.pid), _SOONER_THAN_THE_HARD_EXIT)",
            )

    @staticmethod
    @pytest.mark.parametrize(
        ("gate", "children"),
        [(gates.WAITS_WITH_A_CHILD, 2), (gates.WAITS_WITH_CHILDREN_IN_THREADS, 4)],
    )
    def test_a_gate_child_in_its_own_session_ends_too(
        tmp_path: Path, gate: int, children: int
    ) -> None:
        def started() -> list[int]:
            return [int(path.stem) for path in tmp_path.glob("*.child")]

        try:
            with _caller(gate, tmp_path) as caller:
                expect(
                    _wait_until(lambda: len(started()) == children, 30),
                    "_wait_until(lambda: len(started()) == children, 30)",
                )
                # The children are outside the caller's group: killing the
                # group would not reach them.
                expect(
                    all(os.getpgid(child) != caller.pid for child in started()),
                    "all(os.getpgid(child) != caller.pid for child in started())",
                )

                caller.kill()
                caller.wait(timeout=10)

                # A gate that waits on threads ends at the worker's hard exit.
                expect(
                    _wait_until(lambda: _group_is_empty(caller.pid), 30),
                    "_wait_until(lambda: _group_is_empty(caller.pid), 30)",
                )
                expect(
                    _wait_until(lambda: not any(_is_alive(c) for c in started()), 20),
                    "_wait_until(lambda: not any(_is_alive(c) for c in started()), 20)",
                )
        finally:
            for child in started():
                with contextlib.suppress(ProcessLookupError):
                    os.kill(child, signal.SIGKILL)
