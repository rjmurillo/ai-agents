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
- negative: with that same removal, each path of ``GatePool.close`` that stops
  the workers takes the name away before it stops them: an abort, an
  interrupt, and a pool timeout.
- positive: the removal leaves no tree behind, under either name.
- negative: a tree that the first removal left under its new name is removed
  when the pool's directory ends, and ``open_gate_pool`` uses that directory.
- negative: the worker of the first test writes into the renamed tree after
  the caller's removal; nothing of the pool stays in the temp directory.
- negative: a worker that ends removes the tree that the caller renamed.
- negative: a rename that is refused logs a debug record, and the tree is
  removed in place.
- edge: a directory that is absent already raises nothing and logs no record.
"""

from __future__ import annotations

import argparse
import contextlib
import logging
import os
import shutil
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
from scripts.validation.pre_pr_pool_debug import LOGGER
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


def test_the_removal_leaves_no_tree_behind(tmp_path: Path) -> None:
    directory = tmp_path / "pre-pr-pool"
    (directory / "pytest-1").mkdir(parents=True)
    (directory / "pytest-1" / "0.stderr").write_text("text", encoding="utf-8")

    pre_pr_pool_stop.remove_directory(directory)

    expect_equal(list(tmp_path.iterdir()), [])


def test_a_directory_that_is_absent_raises_nothing(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.DEBUG, logger=LOGGER):
        pre_pr_pool_stop.remove_directory(tmp_path / "pre-pr-pool")

    expect_equal(list(tmp_path.iterdir()), [])
    expect_equal(caplog.records, [])


def test_a_tree_that_the_first_removal_left_is_removed_when_the_pool_ends(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("tempfile.tempdir", str(tmp_path))
    remove_tree = shutil.rmtree

    with pre_pr_pool_stop.pool_directory() as name:
        directory = Path(name)
        (directory / "pytest-1").mkdir()
        # A worker that still writes makes the first removal leave the tree.
        monkeypatch.setattr("shutil.rmtree", lambda *_args, **_kwargs: None)
        pre_pr_pool_stop.remove_directory(directory)
        left = list(tmp_path.iterdir())
        monkeypatch.setattr("shutil.rmtree", remove_tree)

    expect_equal(left, [directory.with_name(f"{directory.name}.gone")])
    expect_equal(list(tmp_path.iterdir()), [])


def test_a_worker_that_ends_removes_the_tree_that_the_caller_renamed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    directory = tmp_path / "pre-pr-pool"
    directory.mkdir()
    monkeypatch.setenv("SKIP_AUTOFIX", "")
    monkeypatch.setenv(pre_pr_pool_stop.PYTEST_ROOT_ENV, "")
    monkeypatch.setattr(vars(pre_pr_pool_stop)["_stop"], "renamed", None)
    monkeypatch.setattr(pre_pr_pool_stop, "child_pids", list)
    exits: list[int] = []
    monkeypatch.setattr(os, "_exit", exits.append)
    pre_pr_pool_stop.start_worker(None, (), directory)
    pre_pr_pool_stop.remove_directory(directory)
    # The gate of this worker writes after the caller's removal.
    late = directory.with_name(f"{directory.name}.gone") / "pytest-1"
    late.mkdir(parents=True)

    vars(pre_pr_pool_stop)["_exit_now"]()

    expect_equal(list(tmp_path.iterdir()), [])
    expect_equal(len(exits), 1)


@_POSIX  # ``open_gate_pool`` starts a pool only on the POSIX main thread.
def test_the_pool_removes_a_tree_that_the_first_removal_left(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("tempfile.tempdir", str(tmp_path))
    monkeypatch.setattr(pre_pr_pool, "ProcessPoolExecutor", Mock())
    monkeypatch.setattr(pre_pr_pool, "can_track", lambda: True)
    remove_tree = shutil.rmtree
    removals: list[str] = []

    def leaves_the_first_tree(path: str | Path, **options: bool) -> None:
        # A worker that still writes makes the removal in ``close`` leave the tree.
        removals.append(str(path))
        if len(removals) > 1:
            remove_tree(path, **options)

    monkeypatch.setattr("shutil.rmtree", leaves_the_first_tree)
    args = argparse.Namespace(quick=False)

    with pytest.raises(KeyboardInterrupt), pre_pr_pool.open_gate_pool(REGISTRY, tmp_path, args, 2):
        raise KeyboardInterrupt

    expect(removals[0].endswith(".gone"), "The close did not remove the renamed tree first")
    expect_equal(list(tmp_path.iterdir()), [])


def test_a_rename_that_is_refused_logs_a_record_and_removes_the_tree_in_place(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    directory = tmp_path / "pre-pr-pool"
    (directory / "pytest-1").mkdir(parents=True)
    monkeypatch.setattr(Path, "rename", Mock(side_effect=PermissionError("refused")))

    with caplog.at_level(logging.DEBUG, logger=LOGGER):
        pre_pr_pool_stop.remove_directory(directory)

    expect_equal(list(tmp_path.iterdir()), [])
    (record,) = caplog.records
    expect("Cannot rename the pool directory" in record.getMessage(), "wrong record")
    expect(record.exc_info is not None, "The record holds no traceback")
