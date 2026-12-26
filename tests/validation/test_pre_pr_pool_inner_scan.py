"""A gate that runs in a ``pre_pr.py --jobs`` worker starts no scan pool of its own.

``ordered_process_pool`` fans a large scan out to processes of a forkserver.
Inside a gate worker those processes are grandchildren of the worker. The
worker records and stops its children only, so a worker that is killed leaves
them running (``pre_pr_pool_stop.child_pids``, ``pre_pr_pool_children``).

The test starts a real spawned worker, because the claim is about which
processes a worker starts. The gate lives in this module so that the worker
can import it by name.

Coverage:

- negative: a gate scans an input above the byte threshold on a machine that
  reports 4 CPUs; the worker count is 1, the scan returns the serial result,
  and the worker has no child process after it.
- positive and negative: the worker count with no worker is 4 in a process
  with no parent and 1 in a process that a pool started.
"""

from __future__ import annotations

import argparse
from operator import is_
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest

from scripts.validation import ordered_process_pool, pre_pr_pool, pre_pr_pool_stop
from tests.lib.expectations import expect, expect_equal
from tests.validation.pre_pr_pool_helpers import POOL_STARTS
from tests.validation.pre_pr_pool_helpers import inline as _inline

REPO_ROOT = Path(__file__).resolve().parents[2]


def _lengths(items: list[ordered_process_pool.Item]) -> list[int]:
    return [len(text) for _, text in items]


def _scans_a_large_input(_repo_root: Path, _args: argparse.Namespace) -> bool:
    """Scan an input large enough for a pool; say what this worker started.

    Returns:
        True when the scan ran in this process and left no child process.
    """
    items = [("a.py", "x" * ordered_process_pool.MIN_BYTES), ("b.py", "y")]
    with mock.patch("os.process_cpu_count", return_value=4):
        workers = ordered_process_pool.worker_count(items)
        found = ordered_process_pool.scan_in_processes(_lengths, items, workers)
    children = pre_pr_pool_stop.child_pids()
    print(f"workers={workers} children={len(children)}")
    return workers == 1 and found == _lengths(items) and not children


GATES = (SimpleNamespace(run=_scans_a_large_input),)
REGISTRY = (__name__, "GATES")


@pytest.mark.skipif(not POOL_STARTS, reason="the pool starts no worker here")
def test_a_gate_worker_scans_a_large_input_in_its_own_process(
    capfd: pytest.CaptureFixture[str],
) -> None:
    args = argparse.Namespace(quick=False)
    with pre_pr_pool.open_gate_pool(REGISTRY, REPO_ROOT, args, 2) as pool:
        if pool is None:
            pytest.fail("Expected a value for pool, got None")
        scanned = pool.submit(0, _inline, "scan")()

    expect(is_(scanned, True), f"The worker reported {capfd.readouterr().out.strip()!r}")


def test_worker_count_is_one_inside_a_pool_worker(monkeypatch: pytest.MonkeyPatch) -> None:
    items = [("a.py", "x")]
    monkeypatch.setattr(ordered_process_pool, "MIN_BYTES", 0)
    monkeypatch.setattr("os.process_cpu_count", lambda: 4)
    expect_equal(ordered_process_pool.worker_count(items), 4)

    # What a process that a pool started sees: it has a parent process.
    monkeypatch.setattr("multiprocessing.parent_process", object)

    expect_equal(ordered_process_pool.worker_count(items), 1)
