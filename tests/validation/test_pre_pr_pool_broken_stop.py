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
- negative: the worker of that test writes into the renamed tree after the
  caller's removal; nothing of the pool stays in the temp directory.
- negative: with a removal that leaves the tree, as it does when a worker
  writes into it, each path of ``GatePool.close`` that stops the workers takes
  the name away before it stops them: an abort, an interrupt, and a pool
  timeout.

``test_pre_pr_pool_directory.py`` holds the tests of the directory's removal.
"""

from __future__ import annotations

import argparse
import contextlib
import os
import signal
import sys
import threading
import time
from concurrent.futures import Future
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from scripts.validation import pre_pr_pool, pre_pr_pool_deadline, pre_pr_pool_stop
from tests.lib.expectations import expect, expect_equal
from tests.validation.pre_pr_pool_helpers import POOL_STARTS, has_ended, wait_until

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
    # The write comes from a thread: Python runs the SIGTERM handler in the main
    # thread between two of its calls, so the main thread stays in one call.
    threading.Thread(target=_writes_late, args=(Path(args.pid_dir),), daemon=True).start()
    (Path(args.pid_dir) / f"{os.getpid()}.pid").write_text("", encoding="utf-8")
    time.sleep(120)
    return True


def _writes_late(pid_dir: Path) -> None:
    """Leave a part of the pool's tree under its new name, after the caller's removal.

    A write that lands while a tree is removed leaves such a part. The file
    ``late`` in ``pid_dir`` says that this part was made.
    """
    root = Path(os.environ[pre_pr_pool_stop.PYTEST_ROOT_ENV])
    wait_until(lambda: not root.exists(), 120)
    time.sleep(1)
    pool = root.parent
    (pool.with_name(f"{pool.name}.gone") / root.name).mkdir(parents=True)
    (pid_dir / "late").write_text("", encoding="utf-8")


def _dies(_repo_root: Path, _args: argparse.Namespace) -> bool:
    os._exit(9)


_POSIX = pytest.mark.skipif(os.name != "posix", reason="worker startup requires POSIX")
GATES = (SimpleNamespace(run=_blocks_sigterm_and_waits), SimpleNamespace(run=_dies))
REGISTRY = (__name__, "GATES")


@pytest.mark.skipif(not POOL_STARTS, reason="the pool starts no worker here")
def test_a_broken_pool_that_is_aborted_ends_a_worker_that_blocks_sigterm(tmp_path: Path) -> None:
    pid_dir, pool_home = tmp_path / "pids", tmp_path / "pool"
    pid_dir.mkdir()
    pool_home.mkdir()
    ended: list[int] = []
    outlived: list[int] = []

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
        blocked = [int(path.stem) for path in pid_dir.glob("*.pid")]
        # Read before any cleanup: a kill here would hide a worker that stayed.
        outlived += [pid for pid in blocked if not has_ended(pid)]
    finally:
        if not ended:
            # The caller leads its own process group, and its workers are in it.
            for stop in (os.killpg, os.kill):
                with contextlib.suppress(ProcessLookupError):
                    stop(caller, signal.SIGKILL)
            os.waitpid(caller, 0)
        for pid in outlived:
            with contextlib.suppress(ProcessLookupError):
                os.kill(pid, signal.SIGKILL)

    expect(in_time, f"The caller did not end in {_SECONDS_TO_END:.0f} s")
    expect_equal(ended, [_CALLER_EXIT])
    expect_equal(len(blocked), 1)
    expect_equal(outlived, [])
    expect((pid_dir / "late").exists(), "The gate made no late part of the tree")
    expect_equal(list(pool_home.iterdir()), [])


def _pool_that_records_its_stops(tmp_path: Path) -> tuple[pre_pr_pool.GatePool, list[bool]]:
    """A pool with one gate that has no result, over an executor that records each stop.

    Returns:
        The pool, and one entry per stop of the workers: whether the pool's
        directory still had its name at that moment.
    """
    directory = tmp_path / "pre-pr-pool"
    directory.mkdir()
    had_its_name: list[bool] = []
    executor = Mock()
    executor.submit.return_value = Future()
    executor.terminate_workers.side_effect = lambda: had_its_name.append(directory.exists())
    args = argparse.Namespace(quick=False)
    opened = pre_pr_pool.GatePool(executor, REGISTRY, tmp_path, args, directory)
    opened.submit(BLOCKS_SIGTERM, Mock())
    return opened, had_its_name


@_POSIX  # ``submit`` sets the POSIX alarm of the startup deadline.
def test_an_aborted_close_takes_the_name_away_before_it_stops_the_workers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    opened, had_its_name = _pool_that_records_its_stops(tmp_path)
    monkeypatch.setattr("shutil.rmtree", lambda *_args, **_kwargs: None)

    opened.close(abort=True)

    expect_equal(had_its_name, [False])


@_POSIX  # ``submit`` sets the POSIX alarm of the startup deadline.
@pytest.mark.parametrize(
    "stopped", [KeyboardInterrupt(), pre_pr_pool_deadline.PoolTimeoutError("exceeded")]
)
def test_a_close_that_stops_takes_the_name_away_before_it_stops_the_workers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stopped: BaseException
) -> None:
    opened, had_its_name = _pool_that_records_its_stops(tmp_path)
    monkeypatch.setattr("shutil.rmtree", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(pre_pr_pool_deadline.PoolDeadline, "read", Mock(side_effect=stopped))

    with pytest.raises(type(stopped)):
        opened.close()

    expect_equal(had_its_name, [False])
