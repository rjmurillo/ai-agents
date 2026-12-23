"""A ``pre_pr.py --jobs`` pool that is broken still stops a worker that SIGTERM does not reach.

When a worker dies, the executor's manager thread stops the other workers and
joins them, and it holds the executor's lock while it waits.
``terminate_workers`` waits for that lock. A worker whose gate blocks SIGTERM
ends only through its watch thread, which reads the removal of the pool's
directory (``pre_pr_pool_stop.watch_caller``). So ``GatePool.close`` must
remove the directory before it asks for the lock.

The test starts a real caller in its own interpreter, because without that
order the caller never returns from ``close``. The gates live in this module
so that a worker can import them by name.

Coverage:

- negative: one gate blocks SIGTERM and waits, a second gate ends its worker,
  and the block of ``open_gate_pool`` raises; the caller exits with its own
  code soon after the hard exit of the first worker, and that worker is gone.
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest

from scripts.validation import pre_pr_pool_stop
from tests.lib.expectations import expect, expect_equal
from tests.validation.pre_pr_pool_helpers import POOL_STARTS, has_ended

if TYPE_CHECKING:
    import argparse

REPO_ROOT = Path(__file__).resolve().parents[2]
BLOCKS_SIGTERM = 0
DIES = 1
#: The caller's exit code: its own, so a crash or a kill reads as a failure.
_CALLER_EXIT = 7
#: The worker's hard exit comes ``STOP_GRACE_SECONDS`` after the directory goes.
_SECONDS_TO_END = pre_pr_pool_stop.STOP_GRACE_SECONDS + 15

# argv: the repository root, the pid directory, the exit code.
_CALLER = """
import argparse, os, sys, time
from pathlib import Path
os.chdir(sys.argv[1])
from scripts.validation import pre_pr_pool
from tests.validation import test_pre_pr_pool_broken_stop as gates

args = argparse.Namespace(quick=False, pid_dir=sys.argv[2])
with pre_pr_pool.open_gate_pool(gates.REGISTRY, Path.cwd(), args, 2) as pool:
    pool.submit(gates.BLOCKS_SIGTERM, lambda: False)
    while not list(Path(args.pid_dir).glob("*.pid")):
        time.sleep(0.05)
    dies = pool.submit(gates.DIES, lambda: True)
    # The executor wakes its manager thread before it starts the worker for a
    # submit, so the manager does not watch that worker yet. One more submit
    # wakes it again, and it then reads the end of the worker.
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
    command = [sys.executable, "-c", _CALLER, str(REPO_ROOT), str(pid_dir), str(_CALLER_EXIT)]
    try:
        done = subprocess.run(
            command,
            env={**os.environ, "TMPDIR": str(pool_home)},
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=_SECONDS_TO_END,
            check=False,
        )
    except subprocess.TimeoutExpired as stuck:
        pytest.fail(f"The caller did not end in {_SECONDS_TO_END:.0f} s: {stuck.stderr!r}")

    expect_equal(done.returncode, _CALLER_EXIT)
    blocked = [int(path.stem) for path in pid_dir.glob("*.pid")]
    expect_equal(len(blocked), 1)
    expect(has_ended(blocked[0]), f"Worker {blocked[0]} outlived the caller: {done.stderr!r}")
