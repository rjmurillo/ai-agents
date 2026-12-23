"""A ``pre_pr.py --jobs`` pool that is broken still stops a worker that SIGTERM does not reach.

When a worker dies, the executor's manager thread stops the other workers and
joins them, and it holds the executor's lock while it waits.
``terminate_workers`` waits for that lock. A worker whose gate blocks SIGTERM
ends only through its watch thread, which reads the end of the pool's
directory (``pre_pr_pool_stop.watch_caller``). So ``GatePool.close`` must
remove the directory before it asks for the lock, and the removal must take
the directory's name away even when a worker writes into it at that moment.

The first test starts a real caller in its own interpreter, because without
that order the caller never returns from ``close``. The gates live in this
module so that a worker can import them by name.

Coverage:

- negative: one gate blocks SIGTERM and waits, a second gate ends its worker,
  and the block of ``open_gate_pool`` raises; the caller exits with its own
  code soon after the hard exit of the first worker, and that worker is gone.
- negative: the removal of the tree leaves the directory, as it does when a
  worker writes into it; the directory's name is gone all the same.
- positive: the removal leaves no tree behind, under either name.
- edge: a directory that is absent already raises nothing.
"""

from __future__ import annotations

import contextlib
import os
import signal
import sys
import time
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest

from scripts.validation import pre_pr_pool_stop
from tests.lib.expectations import expect, expect_equal
from tests.validation.pre_pr_pool_helpers import POOL_STARTS, has_ended, wait_until

if TYPE_CHECKING:
    import argparse

REPO_ROOT = Path(__file__).resolve().parents[2]
BLOCKS_SIGTERM = 0
DIES = 1
#: The caller's exit code: its own, so a crash or a kill reads as a failure.
_CALLER_EXIT = 7
#: The worker's hard exit comes ``STOP_GRACE_SECONDS`` after the directory goes.
_SECONDS_TO_END = pre_pr_pool_stop.STOP_GRACE_SECONDS + 30

# argv: the repository root, the pid directory, the exit code.
_CALLER = """
import argparse, os, sys, time
from pathlib import Path
os.setsid()
os.chdir(sys.argv[1])
from scripts.validation import pre_pr_pool
from tests.validation import test_pre_pr_pool_broken_stop as gates

args = argparse.Namespace(quick=False, pid_dir=sys.argv[2])
with pre_pr_pool.open_gate_pool(gates.REGISTRY, Path.cwd(), args, 2) as pool:
    pool.submit(gates.BLOCKS_SIGTERM, lambda: False)
    while not list(Path(args.pid_dir).glob("*.pid")):
        time.sleep(0.05)
    dies = pool.submit(gates.DIES, lambda: True)
    # ``ProcessPoolExecutor.submit`` wakes the manager thread before it starts
    # the worker for the gate, so the manager can miss that worker until it
    # wakes again. One more submit wakes it, and it then reads the worker's end.
    pool.submit(gates.DIES, lambda: True)
    # The dead worker has no result, so this gate runs here: the pool is broken.
    dies()
    sys.exit(int(sys.argv[3]))
"""


def _blocks_sigterm_and_waits(_repo_root: Path, args: argparse.Namespace) -> bool:
    signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGTERM})
    (Path(args.pid_dir) / f"{os.getpid()}.pid").write_text("", encoding="utf-8")
    time.sleep(120)
    return True


def _dies(_repo_root: Path, _args: argparse.Namespace) -> bool:
    os._exit(9)


GATES = (SimpleNamespace(run=_blocks_sigterm_and_waits), SimpleNamespace(run=_dies))
REGISTRY = (__name__, "GATES")


@pytest.mark.skipif(not POOL_STARTS, reason="the pool starts no worker here")
def test_a_broken_pool_that_is_aborted_ends_a_worker_that_blocks_sigterm(tmp_path: Path) -> None:
    pid_dir, pool_home = tmp_path / "pids", tmp_path / "pool"
    pid_dir.mkdir()
    pool_home.mkdir()
    ended: list[int] = []

    def _reaped() -> bool:
        child, status = os.waitpid(caller, os.WNOHANG)
        if child == caller:
            ended.append(os.waitstatus_to_exitcode(status))
        return bool(ended)

    caller = os.posix_spawn(
        sys.executable,
        [sys.executable, "-c", _CALLER, str(REPO_ROOT), str(pid_dir), str(_CALLER_EXIT)],
        {**os.environ, "TMPDIR": str(pool_home)},
    )
    try:
        in_time = wait_until(_reaped, _SECONDS_TO_END)
    finally:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(caller, signal.SIGKILL)
        if not ended:
            os.waitpid(caller, 0)

    expect(in_time, f"The caller did not end in {_SECONDS_TO_END:.0f} s")
    expect_equal(ended, [_CALLER_EXIT])
    blocked = [int(path.stem) for path in pid_dir.glob("*.pid")]
    expect_equal(len(blocked), 1)
    expect(has_ended(blocked[0]), f"Worker {blocked[0]} outlived the caller")


def test_the_name_goes_when_the_removal_of_the_tree_leaves_the_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    directory = tmp_path / "pre-pr-pool"
    directory.mkdir()
    (directory / "0.stderr").write_text("late write", encoding="utf-8")
    # A write that lands while the tree is removed leaves the directory behind.
    monkeypatch.setattr("shutil.rmtree", lambda *_args, **_kwargs: None)

    pre_pr_pool_stop.remove_directory(directory)

    expect(not directory.exists(), "A watch thread would still read the directory")


def test_the_removal_leaves_no_tree_behind(tmp_path: Path) -> None:
    directory = tmp_path / "pre-pr-pool"
    (directory / "pytest-1").mkdir(parents=True)
    (directory / "pytest-1" / "0.stderr").write_text("text", encoding="utf-8")

    pre_pr_pool_stop.remove_directory(directory)

    expect_equal(list(tmp_path.iterdir()), [])


def test_a_directory_that_is_absent_raises_nothing(tmp_path: Path) -> None:
    pre_pr_pool_stop.remove_directory(tmp_path / "pre-pr-pool")

    expect_equal(list(tmp_path.iterdir()), [])
