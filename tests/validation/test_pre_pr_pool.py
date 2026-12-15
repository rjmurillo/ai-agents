"""``pre_pr.py --jobs`` runs gates in worker processes and drops none of them.

The pre-push ``pre-pr-validation`` job ran its gates one after another and was
the largest part of a push. ``pre_pr_pool`` starts each gate in a worker
process, and the runner still reads the results in sequence order.

The tests in ``TestRealWorkers`` start real ``forkserver`` workers on the gate
table in ``pre_pr_pool_gates.py``, because the claims are about a process
boundary: output held in another process, an exception raised in this one, a
dead worker. The rest replace the pool or the worker with a fake.

Coverage:

- positive: a worker returns the same value the gate returns in this process;
  its output, a child process's output included, prints only when the caller
  asks for the result.
- negative: a gate's raise, ``SystemExit`` included, is raised in the caller; a
  dead worker, a result that cannot cross the process boundary, and a pool that
  refuses work all run the gate in the caller, so no failure mode loses a gate.
- edge: ``--jobs 1`` and a platform with no ``forkserver`` open no pool; the
  worker restores the standard output descriptor; standard error is not held;
  a worker start in a process with no caller watches nothing.

``test_pre_pr_pool_kill.py`` covers a caller that is killed in the middle of a
run.

``test_pre_pr_jobs.py`` covers the sequence loop, the CLI flag, and the hook.
"""

from __future__ import annotations

import argparse
import contextlib
import multiprocessing
import os
import sys
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from scripts.validation import pre_pr_pool
from scripts.validation.evidence import CheckOutcome, EvidenceState
from tests.validation import pre_pr_pool_gates as gates

REPO_ROOT = Path(__file__).resolve().parents[2]

# Import the way production imports (issue #2223), as the registry tests do.
_VALIDATION_DIR = REPO_ROOT / "scripts" / "validation"
if str(_VALIDATION_DIR) not in sys.path:
    sys.path.insert(0, str(_VALIDATION_DIR))

_ARGS = argparse.Namespace(quick=False)
_INLINE_VALUE = CheckOutcome.passed("ran in the caller", revision="HEAD", scope="one gate")


def _inline() -> CheckOutcome:
    return _INLINE_VALUE


@contextlib.contextmanager
def _pool(jobs: int = 2, args: argparse.Namespace = _ARGS) -> Iterator[pre_pr_pool.GatePool]:
    with pre_pr_pool.open_gate_pool(gates.REGISTRY, REPO_ROOT, args, jobs) as pool:
        assert pool is not None
        yield pool


class TestRealWorkers:
    """Claims about the process boundary, checked with real worker processes."""

    def test_a_worker_returns_the_gate_value_and_holds_its_output(
        self, capfd: pytest.CaptureFixture[str]
    ) -> None:
        with _pool() as pool:
            passing = pool.submit(gates.PASSES, _inline)
            failing = pool.submit(gates.FAILS_WITH_OUTCOME, _inline)

            # Nothing prints until the caller asks, in the order it asks.
            failed = failing()
            assert capfd.readouterr().out == "docs/probe.md:3 finding\n"
            assert passing() is True
            assert capfd.readouterr().out == f"[OK] scanned {REPO_ROOT.name}\n"

        assert isinstance(failed, CheckOutcome)
        assert (failed.state, failed.detail) == (EvidenceState.FAIL, gates.FAILED_DETAIL)

    def test_a_worker_reports_its_own_run_time(self) -> None:
        with _pool() as pool:
            pooled = pool.submit(gates.PASSES, _inline)
            assert isinstance(pooled, pre_pr_pool.PooledGate)
            assert pooled.measured_seconds is None
            pooled()

        assert pooled.measured_seconds is not None
        assert pooled.measured_seconds >= 0.0

    def test_a_child_process_output_is_held_with_the_gate_output(
        self, capfd: pytest.CaptureFixture[str]
    ) -> None:
        with _pool() as pool:
            pooled = pool.submit(gates.PRINTS_FROM_A_CHILD, _inline)
            pool.submit(gates.PASSES, _inline)()
            capfd.readouterr()
            assert pooled() is True

        assert capfd.readouterr().out == f"line from the gate\n{gates.CHILD_LINE}\n"

    def test_the_worker_receives_the_caller_arguments(self) -> None:
        with _pool(args=argparse.Namespace(quick=True)) as pool:
            assert pool.submit(gates.READS_QUICK, _inline)() is True
        with _pool(args=argparse.Namespace(quick=False)) as pool:
            assert pool.submit(gates.READS_QUICK, _inline)() is False

    def test_a_gate_raise_is_raised_in_the_caller_after_its_output(
        self, capfd: pytest.CaptureFixture[str]
    ) -> None:
        with _pool() as pool:
            pooled = pool.submit(gates.RAISES, _inline)
            with pytest.raises(gates.GateSignalError, match="the validator raised"):
                pooled()

        assert capfd.readouterr().out == "before the raise\n"

    def test_a_gate_exit_is_raised_in_the_caller_and_the_pool_survives(self) -> None:
        with _pool() as pool:
            exiting = pool.submit(gates.EXITS, _inline)
            later = pool.submit(gates.PASSES, _inline)
            with pytest.raises(SystemExit) as raised:
                exiting()
            assert raised.value.code == 3
            assert later() is True

    def test_a_dead_worker_runs_its_gate_in_the_caller(self) -> None:
        with _pool() as pool:
            dying = pool.submit(gates.DIES, _inline)
            assert dying() is _INLINE_VALUE
            # The pool is broken now. Work it refuses also runs in the caller.
            assert pool.submit(gates.PASSES, _inline)() is _INLINE_VALUE

    @pytest.mark.parametrize("index", [gates.UNPICKLABLE_VALUE, gates.UNPICKLABLE_ERROR])
    def test_a_result_that_cannot_cross_the_boundary_runs_in_the_caller(self, index: int) -> None:
        with _pool() as pool:
            assert pool.submit(index, _inline)() is _INLINE_VALUE

    def test_work_not_asked_for_is_cancelled_on_exit(self) -> None:
        with _pool(jobs=2) as pool:
            pending = [pool.submit(gates.PASSES, _inline) for _ in range(6)]

        # After exit a result is either done or cancelled; a cancelled gate
        # runs in the caller, so asking for it still yields a result.
        assert all(result() in (True, _INLINE_VALUE) for result in pending)


class TestWorkerStart:
    """``_start_worker`` in this process, which has no caller to watch."""

    def test_a_process_with_no_caller_is_left_alone(self) -> None:
        assert multiprocessing.parent_process() is None

        pre_pr_pool._end_with_the_caller()

    def test_it_adopts_the_state_the_caller_computed(self) -> None:
        adopted: list[tuple[object, ...]] = []

        pre_pr_pool._start_worker(lambda *state: adopted.append(state), ("cache", "notes"))

        assert adopted == [("cache", "notes")]

    def test_it_accepts_no_state(self) -> None:
        pre_pr_pool._start_worker(None, ())


class TestWorkerEntry:
    """``_run_gate`` in this process: what one worker does around one gate."""

    def test_it_restores_the_standard_output_descriptor(
        self, capfd: pytest.CaptureFixture[str]
    ) -> None:
        before = os.fstat(1)
        run = pre_pr_pool._run_gate(gates.REGISTRY, gates.PASSES, REPO_ROOT, _ARGS)
        after = os.fstat(1)
        print("printed after the gate")

        assert (before.st_dev, before.st_ino) == (after.st_dev, after.st_ino)
        assert run.output == f"[OK] scanned {REPO_ROOT.name}\n"
        assert capfd.readouterr().out == "printed after the gate\n"

    def test_it_restores_the_descriptor_when_the_gate_raises(self) -> None:
        before = os.fstat(1)
        run = pre_pr_pool._run_gate(gates.REGISTRY, gates.RAISES, REPO_ROOT, _ARGS)
        after = os.fstat(1)

        assert (before.st_dev, before.st_ino) == (after.st_dev, after.st_ino)
        assert isinstance(run.error, gates.GateSignalError)
        assert run.output == "before the raise\n"

    def test_standard_error_is_not_held(self, capfd: pytest.CaptureFixture[str]) -> None:
        run = pre_pr_pool._run_gate(gates.REGISTRY, gates.WRITES_TO_STDERR, REPO_ROOT, _ARGS)

        assert run.output == ""
        assert capfd.readouterr().err == "note on stderr\n"

    def test_it_returns_a_system_exit_as_data(self) -> None:
        run = pre_pr_pool._run_gate(gates.REGISTRY, gates.EXITS, REPO_ROOT, _ARGS)

        assert isinstance(run.error, SystemExit)
        assert run.error.code == 3


class TestNoPool:
    def test_one_job_opens_no_pool(self) -> None:
        for jobs in (1, 0, -3):
            with pre_pr_pool.open_gate_pool(gates.REGISTRY, REPO_ROOT, _ARGS, jobs) as pool:
                assert pool is None

    def test_one_job_never_computes_worker_state(self) -> None:
        def worker_state() -> tuple[Callable[..., None], tuple[object, ...]]:
            raise AssertionError("worker state is for a pool that starts")

        with pre_pr_pool.open_gate_pool(gates.REGISTRY, REPO_ROOT, _ARGS, 1, worker_state) as pool:
            assert pool is None

    @pytest.mark.parametrize("error", [ValueError("cannot find context"), OSError("no processes")])
    def test_a_platform_that_cannot_start_workers_opens_no_pool(
        self, monkeypatch: pytest.MonkeyPatch, error: Exception
    ) -> None:
        def refuse(_method: str) -> object:
            raise error

        monkeypatch.setattr(multiprocessing, "get_context", refuse)

        with pre_pr_pool.open_gate_pool(gates.REGISTRY, REPO_ROOT, _ARGS, 4) as pool:
            assert pool is None

    def test_workers_adopt_the_caller_state_before_their_first_gate(self) -> None:
        calls: list[int] = []

        def worker_state() -> tuple[Callable[..., None], tuple[object, ...]]:
            calls.append(1)
            return gates.adopt, ("adopted",)

        with pre_pr_pool.open_gate_pool(gates.REGISTRY, REPO_ROOT, _ARGS, 2, worker_state) as pool:
            assert pool is not None
            assert pool.submit(gates.PASSES, _inline)() is True

        assert calls == [1]
