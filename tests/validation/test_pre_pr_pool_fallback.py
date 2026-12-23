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
  their gates.
- edge: the refusal note prints once, however many gates the pool refuses.

``TestNoResultFromTheWorker`` and ``TestABlockThatRaises`` start real worker
processes, because the claims are about processes that die.
``test_pre_pr_pool_no_pool.py`` covers a pool that never opens and a
``PooledGate`` with no process.
"""

from __future__ import annotations

import argparse
import contextlib
import os
import signal
import time
from operator import is_
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from scripts.validation import pre_pr_pool
from scripts.validation.pre_pr_pooled_gate import PooledGate
from tests.lib.expectations import expect, expect_equal
from tests.validation import pre_pr_pool_gates as gates
from tests.validation.pre_pr_pool_helpers import INLINE_VALUE as _INLINE_VALUE
from tests.validation.pre_pr_pool_helpers import POOL_STARTS
from tests.validation.pre_pr_pool_helpers import inline as _inline
from tests.validation.pre_pr_pool_helpers import is_alive as _is_alive
from tests.validation.pre_pr_pool_helpers import wait_until as _wait_until

if TYPE_CHECKING:
    from collections.abc import Callable

    from scripts.validation.evidence import GateResult

REPO_ROOT = Path(__file__).resolve().parents[2]

_ARGS = argparse.Namespace(quick=False)
_NO_RESULT = "no result from its worker"
_REFUSED = "the worker pool takes no more gates"


# Files in the pid directory when both workers wait: one per worker, one per child.
_FILES_WHEN_WAITING = {
    gates.WAITS_TO_BE_KILLED: 2,
    gates.WAITS_WITH_A_CHILD: 4,
    gates.WAITS_WITH_CHILDREN_IN_THREADS: 6,
}


@pytest.mark.skipif(not POOL_STARTS, reason="the pool starts no worker here")
class TestNoResultFromTheWorker:
    @staticmethod
    def test_a_dead_worker_runs_its_gate_in_the_caller_and_says_so(
        capfd: pytest.CaptureFixture[str],
    ) -> None:
        with pre_pr_pool.open_gate_pool(gates.REGISTRY, REPO_ROOT, _ARGS, 2) as pool:
            if pool is None:
                pytest.fail("Expected a value for pool, got None")
            dying = pool.submit(gates.DIES, _inline, "Dying Gate")
            if not isinstance(dying, PooledGate):
                pytest.fail("Expected dying to be a PooledGate")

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


@pytest.mark.skipif(not POOL_STARTS, reason="the pool starts no worker here")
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
            # Four gates, one note for each cause, not one for each gate. The gates
            # that waited lost their workers. A pending gate ends cancelled, or it
            # ends broken with the pool when the executor had queued it for a worker
            # before the workers ended. So the second cause appears in some runs only.
            notes = [line for line in capfd.readouterr().err.splitlines() if _NO_RESULT in line]
            causes = [line.partition("(")[2].partition(")")[0].partition(":")[0] for line in notes]
            expect(
                causes in (["BrokenProcessPool"], ["BrokenProcessPool", "CancelledError"]),
                f"one note for each cause, the lost workers first: {causes}",
            )
        finally:
            for path in tmp_path.glob("*.child"):
                with contextlib.suppress(ProcessLookupError):
                    os.kill(int(path.stem), signal.SIGKILL)
