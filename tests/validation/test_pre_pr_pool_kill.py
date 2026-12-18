"""A killed ``pre_pr.py --jobs`` run leaves no worker process behind.

``test_pre_pr_pool.py`` covers a pool whose caller lives. This file kills the
caller: a lefthook timeout or a push driver that gave up ends the hook with a
signal, and a hook that is killed cannot shut its pool down.

Coverage:

- negative: the caller dies by ``SIGKILL`` and by ``SIGTERM`` while both workers
  are inside a gate; its process group is then empty, so the workers and
  the resource tracker are gone.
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
import sys
import time
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from scripts.validation import pre_pr_pool_stop
from tests.lib.expectations import expect, expect_equal
from tests.validation import pre_pr_pool_gates as gates

if TYPE_CHECKING:
    from collections.abc import Callable, Generator

REPO_ROOT = Path(__file__).resolve().parents[2]
_SOONER_THAN_THE_HARD_EXIT = pre_pr_pool_stop.STOP_GRACE_SECONDS - 2

# A caller that starts two gates that never return, then waits to be killed.
# The gate to start is the first argument.
_CALLER_THAT_WAITS = """
import argparse, os, signal, sys, time
from pathlib import Path
os.setsid()
os.chdir(sys.argv[2])
from scripts.validation import pre_pr_pool, pre_pr_pool_deadline
from tests.validation import pre_pr_pool_gates as gates

args = argparse.Namespace(quick=False, pid_dir=os.environ[gates.PID_DIR_ENV])
if len(sys.argv) > 3:
    if sys.argv[3] == "blocked":
        signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGTERM})
    else:
        signal.pthread_sigmask(signal.SIG_UNBLOCK, {signal.SIGTERM})
    before = signal.pthread_sigmask(signal.SIG_BLOCK, [])
    pre_pr_pool_deadline.POOL_SECONDS = 2.0
    try:
        with pre_pr_pool.open_gate_pool(gates.REGISTRY, Path.cwd(), args, 2) as pool:
            pool.submit(int(sys.argv[1]), lambda: False)()
    except pre_pr_pool_deadline.PoolTimeoutError:
        if before == signal.pthread_sigmask(signal.SIG_BLOCK, []):
            Path(args.pid_dir, "timed-out").touch()
    sys.exit()
with pre_pr_pool.open_gate_pool(gates.REGISTRY, Path.cwd(), args, 2) as pool:
    for _ in range(2):
        pool.submit(int(sys.argv[1]), lambda: True)
    time.sleep(120)
"""


def _wait_until(done: Callable[[], bool], seconds: float) -> bool:
    deadline = time.monotonic() + seconds
    while not done():
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.1)
    return True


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


def _reaped(pid: int) -> bool:
    try:
        child, _status = os.waitpid(pid, os.WNOHANG)
    except ChildProcessError:
        return True
    return child == pid


def _stop(pid: int, sig: int) -> None:
    os.kill(pid, sig)
    expect(_wait_until(lambda: _reaped(pid), 10), f"Caller {pid} did not stop")


def _pool_home(pid_dir: Path) -> Path:
    """The directory where the caller's pool makes its private directory.

    Returns:
        A directory beside the pid files, created when absent.
    """
    home = pid_dir.parent / f"{pid_dir.name}-pool"
    home.mkdir(exist_ok=True)
    return home


@contextlib.contextmanager
def _caller(gate: int, pid_dir: Path, *extra: str) -> Generator[int, None, None]:
    """Run an isolated copy of the hook and clean up its process group.

    Yields:
        The caller PID, also the process group ID.
    """
    pid = os.posix_spawn(
        sys.executable,
        [sys.executable, "-c", _CALLER_THAT_WAITS, str(gate), str(REPO_ROOT), *extra],
        {**os.environ, gates.PID_DIR_ENV: str(pid_dir), "TMPDIR": str(_pool_home(pid_dir))},
    )
    try:
        yield pid
    finally:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(pid, signal.SIGKILL)
        expect(_wait_until(lambda: _reaped(pid), 10), f"Caller {pid} survived cleanup")


@pytest.mark.skipif(
    os.name != "posix",
    reason="requires POSIX process groups",
)
class TestWorkersEndWithTheCaller:
    """A killed hook must leave no worker behind.

    Without the watch in ``pre_pr_pool_stop.watch_caller``, killing only
    the caller leaves its resource tracker and its workers
    alive, and these tests fail.
    """

    @staticmethod
    @pytest.mark.parametrize("kill_with", ["SIGKILL", "SIGTERM"])
    def test_no_process_outlives_a_killed_caller(tmp_path: Path, kill_with: str) -> None:
        with _caller(gates.WAITS_TO_BE_KILLED, tmp_path) as caller:
            # Both workers are inside a gate before the caller dies.
            worker_count = 2
            expect(
                _wait_until(lambda: len(list(tmp_path.glob("*.pid"))) == worker_count, 30),
                '_wait_until(lambda: len(list(tmp_path.glob("*.pid"))) == 2, 30)',
            )

            pool_directories = _pool_home(tmp_path).glob("pre-pr-*")
            expect_equal(len(list(pool_directories)), 1)

            _stop(caller, getattr(signal, kill_with))

            # The caller led its own process group, so an empty group means the
            # workers and the resource tracker are all gone.
            # Sooner than the hard exit: the workers stopped through their gates.
            expect(
                _wait_until(lambda: _group_is_empty(caller), _SOONER_THAN_THE_HARD_EXIT),
                "_wait_until(lambda: _group_is_empty(caller), _SOONER_THAN_THE_HARD_EXIT)",
            )
            # A killed caller cannot remove the pool directory, so a worker does.
            expect_equal(list(_pool_home(tmp_path).glob("pre-pr-*")), [])

    @staticmethod
    @pytest.mark.parametrize(
        ("gate", "children"),
        [
            (gates.WAITS_WITH_A_CHILD, 2),
            pytest.param(
                gates.WAITS_WITH_CHILDREN_IN_THREADS,
                4,
                marks=pytest.mark.skipif(
                    not Path("/proc/thread-self/children").is_file(),
                    reason="requires per-thread child discovery",
                ),
            ),
        ],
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
                    all(os.getpgid(child) != caller for child in started()),
                    "all(os.getpgid(child) != caller for child in started())",
                )

                _stop(caller, signal.SIGKILL)

                # A gate that waits on threads ends at the worker's hard exit.
                expect(
                    _wait_until(lambda: _group_is_empty(caller), 30),
                    "_wait_until(lambda: _group_is_empty(caller), 30)",
                )
                expect(
                    _wait_until(lambda: not any(_is_alive(c) for c in started()), 20),
                    "_wait_until(lambda: not any(_is_alive(c) for c in started()), 20)",
                )
        finally:
            for child in started():
                with contextlib.suppress(ProcessLookupError):
                    os.kill(child, signal.SIGKILL)


@pytest.mark.skipif(os.name != "posix", reason="requires POSIX process groups")
@pytest.mark.parametrize("mask", ["blocked", "unblocked"])
def test_deadline_ends_the_interpreter_despite_the_parent_mask(tmp_path: Path, mask: str) -> None:
    with _caller(gates.WAITS_TO_BE_KILLED, tmp_path, mask) as caller:
        expect(_wait_until(lambda: _reaped(caller), 8), "Interpreter waited for a stalled gate")
        expect((tmp_path / "timed-out").exists(), "Missing timeout or changed parent mask")
        expect_equal(len(list(tmp_path.glob("*.pid"))), 1)
