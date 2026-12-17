"""``pre_pr.py --jobs`` when the pool has no result: the gate still runs, and says so.

``test_pre_pr_pool.py`` covers a worker that returns a result. This file covers
every way one does not: the worker died, the result would not cross the
process boundary, the pool refused the work, the pool never started, or the
block that holds the pool raised. In each case the gate runs in the calling
process, and a note on standard error names what happened, so a slow run is
never a silent one.

Coverage:

- positive: on a normal exit, work nobody asked for is done or cancelled, and
  asking for it later still yields a result.
- negative: a dead worker, a value and an error that cannot be pickled, and a
  broken pool each run the gate in the caller, with a note and a run time; a
  block that raises ends the running workers at once and does not wait for
  their gates; a ``worker_state`` that raises leaves a pool that still works.
- edge: ``--jobs 1`` opens no pool, prints nothing, and never computes worker
  state; a platform with no ``forkserver`` opens no pool and says so; the
  refusal note prints once, however many gates the pool refuses.

``TestNoResultFromTheWorker`` and ``TestABlockThatRaises`` start real worker
processes, because the claims are about processes that die.
"""

from __future__ import annotations

import argparse
import contextlib
import multiprocessing
import os
import signal
import time
from concurrent.futures import Future
from operator import is_
from pathlib import Path
from typing import TYPE_CHECKING, Never

import pytest

from scripts.validation import pre_pr_pool, pre_pr_pool_worker
from scripts.validation.evidence import CheckOutcome, GateResult
from tests.lib.expectations import expect, expect_equal
from tests.validation import pre_pr_pool_gates as gates

if TYPE_CHECKING:
    from collections.abc import Callable

REPO_ROOT = Path(__file__).resolve().parents[2]

_ARGS = argparse.Namespace(quick=False)
_INLINE_VALUE = CheckOutcome.passed("ran in the caller", revision="HEAD", scope="one gate")
_NO_RESULT = "no result from its worker"
_REFUSED = "the worker pool takes no more gates"


# Files in the pid directory when both workers wait: one per worker, one per child.
_FILES_WHEN_WAITING = {
    gates.WAITS_TO_BE_KILLED: 2,
    gates.WAITS_WITH_A_CHILD: 4,
    gates.WAITS_WITH_CHILDREN_IN_THREADS: 6,
}


def _inline() -> CheckOutcome:
    return _INLINE_VALUE


def _is_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def _wait_until(done: Callable[[], bool], seconds: float) -> bool:
    deadline = time.monotonic() + seconds
    while not done():
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.1)
    return True


@pytest.mark.skipif(
    "forkserver" not in multiprocessing.get_all_start_methods(), reason="requires forkserver"
)
class TestNoResultFromTheWorker:
    @staticmethod
    def test_a_dead_worker_runs_its_gate_in_the_caller_and_says_so(
        capfd: pytest.CaptureFixture[str],
    ) -> None:
        with pre_pr_pool.open_gate_pool(gates.REGISTRY, REPO_ROOT, _ARGS, 2) as pool:
            if pool is None:
                pytest.fail("Expected a value for pool, got None")
            dying = pool.submit(gates.DIES, _inline, "Dying Gate")
            if not isinstance(dying, pre_pr_pool.PooledGate):
                pytest.fail("Expected dying to be a pre_pr_pool.PooledGate")

            expect(dying() is _INLINE_VALUE, "dying() is _INLINE_VALUE")

            # The note carries the pool's own words for what happened to the worker.
            note = "NOTE: Dying Gate: no result from its worker (BrokenProcessPool: A process"
            expect(note in capfd.readouterr().err, "note in capfd.readouterr().err")
            # The run time is the run in this process, so the record is not empty.
            if dying.measured_seconds is None:
                pytest.fail("Expected a value for dying.measured_seconds, got None")

            # The pool is broken now. Work it refuses also runs in the caller,
            # and one note covers every refusal.
            expect(
                pool.submit(gates.PASSES, _inline, "Later Gate") is _inline,
                'pool.submit(gates.PASSES, _inline, "Later Gate") is _inline',
            )
            expect(
                pool.submit(gates.PASSES, _inline, "Last Gate") is _inline,
                'pool.submit(gates.PASSES, _inline, "Last Gate") is _inline',
            )
            expect_equal(capfd.readouterr().err.count(_REFUSED), 1)

    @staticmethod
    @pytest.mark.parametrize("index", [gates.UNPICKLABLE_VALUE, gates.UNPICKLABLE_ERROR])
    def test_a_result_that_cannot_cross_the_boundary_runs_in_the_caller(
        index: int, capfd: pytest.CaptureFixture[str]
    ) -> None:
        with pre_pr_pool.open_gate_pool(gates.REGISTRY, REPO_ROOT, _ARGS, 2) as pool:
            if pool is None:
                pytest.fail("Expected a value for pool, got None")
            expect(
                pool.submit(index, _inline)() is _INLINE_VALUE,
                "pool.submit(index, _inline)() is _INLINE_VALUE",
            )

        # A gate with no name in the call is named by its place in the table.
        expect(
            f"NOTE: gate {index}: {_NO_RESULT}" in capfd.readouterr().err,
            f"Missing fallback note for gate {index}",
        )

    @staticmethod
    @pytest.mark.parametrize("index", [gates.REWRITES_ITS_MESSAGE, gates.TWO_ARGUMENT_ERROR])
    def test_a_raise_that_would_arrive_changed_runs_in_the_caller_and_keeps_the_pool(
        index: int, capfd: pytest.CaptureFixture[str]
    ) -> None:
        with pre_pr_pool.open_gate_pool(gates.REGISTRY, REPO_ROOT, _ARGS, 2) as pool:
            if pool is None:
                pytest.fail("Expected a value for pool, got None")
            changed = pool.submit(index, _inline, "Changed")
            later = pool.submit(gates.PASSES, _inline, "Later")

            expect(changed() is _INLINE_VALUE, "changed() is _INLINE_VALUE")
            # One gate had no result. The pool is whole: the next one has its own.
            expect(is_(later(), True), "later() is True")

        expect_equal(capfd.readouterr().err.count(_NO_RESULT), 1)

    @staticmethod
    def test_work_not_asked_for_is_done_or_cancelled_on_a_normal_exit() -> None:
        with pre_pr_pool.open_gate_pool(gates.REGISTRY, REPO_ROOT, _ARGS, 2) as pool:
            if pool is None:
                pytest.fail("Expected a value for pool, got None")
            pending = [pool.submit(gates.PASSES, _inline) for _ in range(6)]

        # A cancelled gate runs in the caller, so asking still yields a result.
        expect(
            all(result() in {True, _INLINE_VALUE} for result in pending),
            "all(result() in {True, _INLINE_VALUE} for result in pending)",
        )


@pytest.mark.skipif(
    "forkserver" not in multiprocessing.get_all_start_methods(), reason="requires forkserver"
)
class TestABlockThatRaises:
    """The block raised, so nobody reads the gates that are still running.

    ``WAITS_WITH_A_CHILD`` is the hard case. Its gate waits in
    ``subprocess_runner``, which turns SIGTERM into ``SystemExit``; a worker
    that returned that as the gate's result would live on with nothing to do.
    ``WAITS_WITH_CHILDREN_IN_THREADS`` does not unwind at all, so the worker
    ends at its time limit and kills the children it still has.
    """

    @staticmethod
    @pytest.mark.parametrize(
        "gate",
        [
            gates.WAITS_TO_BE_KILLED,
            gates.WAITS_WITH_A_CHILD,
            pytest.param(
                gates.WAITS_WITH_CHILDREN_IN_THREADS,
                marks=pytest.mark.skipif(
                    not Path("/proc/thread-self/children").is_file(),
                    reason="requires per-thread child discovery",
                ),
            ),
        ],
    )
    def test_running_workers_end_at_once_and_pending_gates_run_in_the_caller(
        tmp_path: Path, capfd: pytest.CaptureFixture[str], gate: int
    ) -> None:
        args = argparse.Namespace(quick=False, pid_dir=str(tmp_path))
        started = time.monotonic()

        waiting: list[Callable[[], GateResult]] = []
        pending: list[Callable[[], GateResult]] = []

        def interrupt() -> None:
            nonlocal waiting, pending
            with pre_pr_pool.open_gate_pool(gates.REGISTRY, REPO_ROOT, args, 2) as pool:
                if pool is None:
                    pytest.fail("Expected a value for pool, got None")
                waiting = [pool.submit(gate, _inline, "Waiting") for _ in range(2)]
                pending = [pool.submit(gates.PASSES, _inline, "Pending") for _ in range(2)]
                # Both workers are inside a gate that waits 120s.
                files = _FILES_WHEN_WAITING[gate]
                expect(
                    _wait_until(lambda: len(list(tmp_path.iterdir())) == files, 30),
                    "_wait_until(lambda: len(list(tmp_path.iterdir())) == files, 30)",
                )
                message = "the loop raised"
                raise RuntimeError(message)

        try:
            with pytest.raises(RuntimeError, match="the loop raised"):
                interrupt()

            # The exit did not wait for the two gates.
            max_wait = 60
            expect(time.monotonic() - started < max_wait, "Worker shutdown took 60 seconds or more")
            processes = [int(path.stem) for path in tmp_path.iterdir()]
            # A gate that waits on threads ends at the worker's hard exit, not before.
            expect(
                _wait_until(lambda: not any(_is_alive(pid) for pid in processes), 30),
                "_wait_until(lambda: not any(_is_alive(pid) for pid in processes), 30)",
            )
            expect(
                all(result() is _INLINE_VALUE for result in waiting + pending),
                "all(result() is _INLINE_VALUE for result in waiting + pending)",
            )
            expect_equal(capfd.readouterr().err.count(_NO_RESULT), 4)
        finally:
            for path in tmp_path.glob("*.child"):
                with contextlib.suppress(ProcessLookupError):
                    os.kill(int(path.stem), signal.SIGKILL)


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
    @pytest.mark.skipif(
        "forkserver" not in multiprocessing.get_all_start_methods(), reason="requires forkserver"
    )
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
    @pytest.mark.skipif(
        "forkserver" not in multiprocessing.get_all_start_methods(), reason="requires forkserver"
    )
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


class TestPooledGateWithoutAProcess:
    """``PooledGate`` over a future this test completes: no worker needed."""

    @staticmethod
    def test_a_cancelled_gate_runs_in_the_caller(capsys: pytest.CaptureFixture[str]) -> None:
        future: Future[pre_pr_pool_worker.GateRun] = Future()
        future.cancel()
        pooled = pre_pr_pool.PooledGate(future, _inline, "Cancelled Gate")

        expect(pooled() is _INLINE_VALUE, "pooled() is _INLINE_VALUE")
        expect(
            "Cancelled Gate: no result from its worker (CancelledError)"
            in (capsys.readouterr().err),
            "Missing cancellation diagnostic for Cancelled Gate",
        )

    @staticmethod
    def test_the_inline_run_time_is_recorded_when_the_inline_gate_raises() -> None:
        def raises() -> CheckOutcome:
            message = "the gate raised in the caller"
            raise ValueError(message)

        future: Future[pre_pr_pool_worker.GateRun] = Future()
        future.cancel()
        pooled = pre_pr_pool.PooledGate(future, raises, "Cancelled Gate")

        with contextlib.suppress(ValueError):
            pooled()

        if pooled.measured_seconds is None:
            pytest.fail("Expected a value for pooled.measured_seconds, got None")
