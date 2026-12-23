"""``pre_pr.py --jobs`` when no pool opens, and a ``PooledGate`` with no process.

``open_gate_pool`` returns no pool for one job, for a platform that cannot start
workers, and it keeps a pool that works when the worker state raises. A
``PooledGate`` over a future that this test completes runs its gate in the
caller. ``test_pre_pr_pool_fallback.py`` covers a pool that starts and then
has no result.

Coverage:

- positive: workers adopt the state the caller computed before their first
  gate.
- negative: a ``worker_state`` that raises leaves a pool that still works,
  with a note; a cancelled gate runs in the caller and says so.
- edge: ``--jobs 1`` opens no pool, prints nothing, and never computes worker
  state; a platform that cannot start workers opens no pool and says so, and
  so does one where ``/proc`` gives no start time or no child list; the
  worker reads its children under the path that check reads; the
  inline run time is recorded when the inline gate raises; gates that one
  cause cost their result share one note for it and one count.
"""

from __future__ import annotations

import argparse
import contextlib
import multiprocessing
import os
from concurrent.futures import Future
from operator import is_
from pathlib import Path
from typing import TYPE_CHECKING, Never

import pytest

from scripts.validation import (
    pre_pr_pool,
    pre_pr_pool_children,
    pre_pr_pool_stop,
    pre_pr_pool_worker,
)
from scripts.validation.pre_pr_pooled_gate import LostResults, PooledGate
from tests.lib.expectations import expect, expect_equal
from tests.validation import pre_pr_pool_gates as gates
from tests.validation.pre_pr_pool_helpers import INLINE_VALUE as _INLINE_VALUE
from tests.validation.pre_pr_pool_helpers import POOL_STARTS
from tests.validation.pre_pr_pool_helpers import inline as _inline

if TYPE_CHECKING:
    from scripts.validation.evidence import CheckOutcome

REPO_ROOT = Path(__file__).resolve().parents[2]

_ARGS = argparse.Namespace(quick=False)


class TestNoPool:
    @staticmethod
    def test_one_job_opens_no_pool_and_prints_nothing(capsys: pytest.CaptureFixture[str]) -> None:
        for jobs in (1, 0, -3):
            with pre_pr_pool.open_gate_pool(gates.REGISTRY, REPO_ROOT, _ARGS, jobs) as pool:
                expect(pool is None, "pool is None")

        expect_equal(capsys.readouterr().err, "")

    @staticmethod
    def test_one_job_never_computes_worker_state() -> None:
        def worker_state() -> pre_pr_pool.WorkerState:
            message = "worker state is for a pool that starts"
            raise AssertionError(message)

        with pre_pr_pool.open_gate_pool(gates.REGISTRY, REPO_ROOT, _ARGS, 1, worker_state) as pool:
            expect(pool is None, "pool is None")

    @staticmethod
    @pytest.mark.skipif(not POOL_STARTS, reason="the pool starts no worker here")
    @pytest.mark.parametrize("error", [ValueError("cannot find context"), OSError("no processes")])
    def test_a_platform_that_cannot_start_workers_opens_no_pool_and_says_so(
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
        error: Exception,
    ) -> None:
        def refuse(_method: str) -> Never:
            raise error

        monkeypatch.setattr(multiprocessing, "get_context", refuse)

        with pre_pr_pool.open_gate_pool(gates.REGISTRY, REPO_ROOT, _ARGS, 4) as pool:
            expect(pool is None, "pool is None")

        note = capsys.readouterr().err
        expect(
            "NOTE: --jobs: no worker pool on this platform" in note,
            '"NOTE: --jobs: no worker pool on this platform" in note',
        )
        expect(str(error) in note, "str(error) in note")

    @staticmethod
    @pytest.mark.skipif(os.name != "posix", reason="only POSIX reaches the /proc check")
    def test_no_proc_start_time_opens_no_pool_and_says_so(
        monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        # What macOS gives: no /proc, so a lost worker's children could not be stopped.
        monkeypatch.setattr(pre_pr_pool_children, "start_time", lambda _pid: None)

        with pre_pr_pool.open_gate_pool(gates.REGISTRY, REPO_ROOT, _ARGS, 4) as pool:
            expect(pool is None, "pool is None")

        expect_equal(
            capsys.readouterr().err,
            "NOTE: --jobs: /proc lists no child processes, so none could be stopped. "
            "Running serially.\n",
        )

    @staticmethod
    def test_a_proc_with_no_child_list_cannot_track(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        own = tmp_path / str(os.getpid())
        own.mkdir()
        # A start time alone is not enough: the worker lists its children too.
        (own / "stat").write_text(f"{os.getpid()} (python) S" + " 1" * 19, encoding="utf-8")
        monkeypatch.setattr(pre_pr_pool_children, "_PROC", tmp_path)

        expect(pre_pr_pool_children.start_time(os.getpid()) == "1", "the stand-in has a start time")
        expect(not pre_pr_pool_children.can_track(), "can_track() with no child list")

    @staticmethod
    def test_the_worker_reads_its_children_where_can_track_looks(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        # One owner of the path: a stand-in /proc moves the reader and the check together.
        for thread, children in (("7", "41 42\n"), ("8", "43"), ("9", "")):
            task = tmp_path / str(os.getpid()) / "task" / thread
            task.mkdir(parents=True)
            (task / "children").write_text(children, encoding="utf-8")
        monkeypatch.setattr(pre_pr_pool_children, "_PROC", tmp_path)

        expect_equal(sorted(pre_pr_pool_stop.child_pids()), [41, 42, 43])

    @staticmethod
    @pytest.mark.skipif(not Path("/proc/self/stat").exists(), reason="requires /proc")
    def test_this_process_can_track_where_proc_exists() -> None:
        expect(pre_pr_pool_children.can_track(), "can_track() on a host with /proc")

    @staticmethod
    @pytest.mark.skipif(not POOL_STARTS, reason="the pool starts no worker here")
    def test_workers_adopt_the_caller_state_before_their_first_gate() -> None:
        calls: list[int] = []

        def worker_state() -> pre_pr_pool.WorkerState:
            calls.append(1)
            return gates.adopt, ("adopted",)

        with pre_pr_pool.open_gate_pool(gates.REGISTRY, REPO_ROOT, _ARGS, 2, worker_state) as pool:
            if pool is None:
                pytest.fail("Expected a value for pool, got None")
            # The gate runs in a worker and reads what that worker adopted.
            expect(
                is_(pool.submit(gates.READS_WHAT_THE_WORKER_ADOPTED, _inline)(), True),
                "pool.submit(gates.READS_WHAT_THE_WORKER_ADOPTED, _inline)() is True",
            )

        expect_equal(calls, [1])
        expect_equal(gates.ADOPTED, [])

    @staticmethod
    @pytest.mark.skipif(not POOL_STARTS, reason="the pool starts no worker here")
    def test_worker_state_that_raises_leaves_a_pool_that_works(
        capfd: pytest.CaptureFixture[str],
    ) -> None:
        def worker_state() -> pre_pr_pool.WorkerState:
            message = "gh is not installed"
            raise RuntimeError(message)

        with pre_pr_pool.open_gate_pool(gates.REGISTRY, REPO_ROOT, _ARGS, 2, worker_state) as pool:
            if pool is None:
                pytest.fail("Expected a value for pool, got None")
            expect(
                is_(pool.submit(gates.PASSES, _inline)(), True),
                "pool.submit(gates.PASSES, _inline)() is True",
            )

        note = capfd.readouterr().err
        expect(
            "the state for the workers was not computed" in note,
            '"the state for the workers was not computed" in note',
        )
        expect(
            "RuntimeError: gh is not installed" in note,
            '"RuntimeError: gh is not installed" in note',
        )
        # With no state a worker sets no fetch lock, and the note says so.
        expect("its fetches take no fetch lock" in note, "The note does not name the fetch lock")


class TestPooledGateWithoutAProcess:
    """``PooledGate`` over a future this test completes: no worker needed."""

    @staticmethod
    def test_a_cancelled_gate_runs_in_the_caller(capsys: pytest.CaptureFixture[str]) -> None:
        future: Future[pre_pr_pool_worker.GateRun] = Future()
        future.cancel()
        pooled = PooledGate(future, _inline, "Cancelled Gate")

        expect(pooled() is _INLINE_VALUE, "pooled() is _INLINE_VALUE")
        expect(
            "Cancelled Gate: no result from its worker (CancelledError)"
            in (capsys.readouterr().err),
            "Missing cancellation diagnostic for Cancelled Gate",
        )

    @staticmethod
    def test_gates_lost_to_one_cause_share_one_note_and_one_count(
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        lost = LostResults()
        names = ["First", "Second", "Third"]
        for name in names:
            future: Future[pre_pr_pool_worker.GateRun] = Future()
            future.cancel()
            gate = PooledGate(future, _inline, name)
            gate.count_in(lost)
            expect(gate() is _INLINE_VALUE, f"{name} did not run in the caller")
        lost.report()

        expect_equal(
            capsys.readouterr().err,
            "NOTE: First: no result from its worker (CancelledError); "
            "running the gate in this process.\n"
            "NOTE: --jobs: 3 gates had no result from their worker (CancelledError); "
            "each ran in this process.\n",
        )

    @staticmethod
    def test_one_lost_gate_gets_no_count_note(capsys: pytest.CaptureFixture[str]) -> None:
        lost = LostResults()
        expect(lost.first("CancelledError"), "The first gate of a cause is not first")
        lost.report()

        expect_equal(capsys.readouterr().err, "")

    @staticmethod
    def test_the_inline_run_time_is_recorded_when_the_inline_gate_raises() -> None:
        def raises() -> CheckOutcome:
            message = "the gate raised in the caller"
            raise ValueError(message)

        future: Future[pre_pr_pool_worker.GateRun] = Future()
        future.cancel()
        pooled = PooledGate(future, raises, "Cancelled Gate")

        with contextlib.suppress(ValueError):
            pooled()

        if pooled.measured_seconds is None:
            pytest.fail("Expected a value for pooled.measured_seconds, got None")
