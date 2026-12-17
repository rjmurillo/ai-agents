"""``pre_pr.py --jobs`` runs gates in worker processes and drops none of them.

The pre-push ``pre-pr-validation`` job ran its gates one after another and was
the largest part of a push. ``pre_pr_pool`` starts each gate in a worker
process, and the runner still reads the results in sequence order.

The tests in ``TestRealWorkers`` start real ``forkserver`` workers on the gate
table in ``pre_pr_pool_gates.py``, because the claims are about a process
boundary: output held in another process, an exception raised in this one.
``TestWorkerEntry`` and ``TestWorkerStart`` call the worker's functions in this
process.

Coverage:

- positive: a worker returns the same value the gate returns in this process;
  both its streams, a child process's output included, print only when the
  caller asks for the result, standard error first.
- negative: a gate's raise, ``SystemExit`` included, is raised in the caller
  after the gate's output, and the pool survives it.
- edge: the worker restores both standard descriptors, also when the gate
  raises; outside a worker the SIGTERM handler is left alone; a worker start
  in a process with no caller watches nothing.

Other files:

- ``test_pre_pr_pool_fallback.py``: a gate with no result from its worker, a
  pool that does not start, and a block that raises.
- ``test_pre_pr_pool_kill.py``: a caller that is killed in the middle of a run.
- ``test_pre_pr_jobs.py``: which gates start, and the worker count.
- ``test_pre_pr_jobs_equivalence.py``: the serial run and the pooled run
  through the real runner.
- ``test_pre_pr_jobs_flag.py``: the CLI flag and the lefthook job.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import multiprocessing
import os
import signal
import sys
import threading
import time
from concurrent.futures import Future
from operator import is_
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from scripts.validation import pre_pr_pool, pre_pr_pool_worker
from scripts.validation.evidence import CheckOutcome, EvidenceState
from tests.lib.expectations import expect, expect_equal
from tests.validation import pre_pr_pool_gates as gates

if TYPE_CHECKING:
    from collections.abc import Generator

REPO_ROOT = Path(__file__).resolve().parents[2]

_ARGS = argparse.Namespace(quick=False)
_INLINE_VALUE = CheckOutcome.passed("ran in the caller", revision="HEAD", scope="one gate")


def _inline() -> CheckOutcome:
    return _INLINE_VALUE


@contextlib.contextmanager
def _pool(
    jobs: int = 2, args: argparse.Namespace = _ARGS
) -> Generator[pre_pr_pool.GatePool, None, None]:
    with pre_pr_pool.open_gate_pool(gates.REGISTRY, REPO_ROOT, args, jobs) as pool:
        if pool is None:
            pytest.fail("Expected a value for pool, got None")
        yield pool


def _descriptor(number: int) -> tuple[int, int]:
    status = os.fstat(number)
    return status.st_dev, status.st_ino


@pytest.mark.skipif(
    "forkserver" not in multiprocessing.get_all_start_methods(), reason="requires forkserver"
)
class TestRealWorkers:
    """Claims about the process boundary, checked with real worker processes."""

    @staticmethod
    def test_a_worker_returns_the_gate_value_and_holds_its_output(
        capfd: pytest.CaptureFixture[str],
    ) -> None:
        with _pool() as pool:
            passing = pool.submit(gates.PASSES, _inline)
            failing = pool.submit(gates.FAILS_WITH_OUTCOME, _inline)

            # Nothing prints until the caller asks, in the order it asks.
            failed = failing()
            expect_equal(capfd.readouterr().out, "docs/probe.md:3 finding\n")
            expect(is_(passing(), True), "passing() is True")
            expect_equal(capfd.readouterr().out, f"[OK] scanned {REPO_ROOT.name}\n")

        if not isinstance(failed, CheckOutcome):
            pytest.fail("Expected failed to be a CheckOutcome")
        expect_equal((failed.state, failed.detail), (EvidenceState.FAIL, gates.FAILED_DETAIL))

    @staticmethod
    def test_a_worker_reports_its_own_run_time_not_the_wait_for_it() -> None:
        with _pool() as pool:
            pooled = pool.submit(gates.SLEEPS_BRIEFLY, _inline)
            if not isinstance(pooled, pre_pr_pool.PooledGate):
                pytest.fail("Expected pooled to be a pre_pr_pool.PooledGate")
            expect(pooled.measured_seconds is None, "pooled.measured_seconds is None")
            # The caller asks late, as it does for a gate far down the order.
            time.sleep(gates.SLEEP_SECONDS * 4)
            pooled()

        if pooled.measured_seconds is None:
            pytest.fail("Expected a value for pooled.measured_seconds, got None")
        expect(
            gates.SLEEP_SECONDS <= pooled.measured_seconds < gates.SLEEP_SECONDS * 3,
            "gates.SLEEP_SECONDS <= pooled.measured_seconds < gates.SLEEP_SECONDS * 3",
        )

    @staticmethod
    def test_a_child_process_output_is_held_with_the_gate_output(
        capfd: pytest.CaptureFixture[str],
    ) -> None:
        with _pool() as pool:
            pooled = pool.submit(gates.PRINTS_FROM_A_CHILD, _inline)
            pool.submit(gates.PASSES, _inline)()
            capfd.readouterr()
            expect(is_(pooled(), True), "pooled() is True")

        expect_equal(capfd.readouterr().out, f"line from the gate\n{gates.CHILD_LINE}\n")

    @staticmethod
    def test_both_streams_are_held_until_the_caller_asks(capfd: pytest.CaptureFixture[str]) -> None:
        with _pool() as pool:
            pooled = pool.submit(gates.WRITES_TO_BOTH_STREAMS, _inline)
            pool.submit(gates.PASSES, _inline)()
            # The gate ended in its worker, and nothing of it is on this
            # process's streams yet.
            expect(
                "line on" not in "".join(capfd.readouterr()),
                '"line on" not in "".join(capfd.readouterr())',
            )
            expect(is_(pooled(), True), "pooled() is True")

        expect_equal(capfd.readouterr(), ("line on stdout\n", "line on stderr\n"))

    @staticmethod
    def test_carriage_returns_arrive_as_the_gate_wrote_them(
        capfd: pytest.CaptureFixture[str],
    ) -> None:
        with _pool() as pool:
            expect(
                is_(pool.submit(gates.PRINTS_CARRIAGE_RETURNS, _inline)(), True),
                "pool.submit(gates.PRINTS_CARRIAGE_RETURNS, _inline)() is True",
            )

        expect_equal(capfd.readouterr().out, "progress 10%\rprogress 100%\r\n")

    @staticmethod
    def test_the_worker_receives_the_caller_arguments() -> None:
        with _pool(args=argparse.Namespace(quick=True)) as pool:
            expect(
                is_(pool.submit(gates.READS_QUICK, _inline)(), True),
                "pool.submit(gates.READS_QUICK, _inline)() is True",
            )
        with _pool(args=argparse.Namespace(quick=False)) as pool:
            expect(
                is_(pool.submit(gates.READS_QUICK, _inline)(), False),
                "pool.submit(gates.READS_QUICK, _inline)() is False",
            )

    @staticmethod
    def test_a_gate_raise_is_raised_in_the_caller_after_its_output(
        capfd: pytest.CaptureFixture[str],
    ) -> None:
        with _pool() as pool:
            pooled = pool.submit(gates.RAISES, _inline)
            with pytest.raises(gates.GateSignalError, match="the validator raised"):
                pooled()

        captured = capfd.readouterr()
        expect_equal(captured.out, "before the raise\n")
        # The raise is the gate's own, so no note says the worker had no result.
        expect_equal(captured.err, "")

    @staticmethod
    def test_a_standard_error_with_fields_is_raised_in_the_caller_with_no_second_run(
        capfd: pytest.CaptureFixture[str],
    ) -> None:
        with _pool() as pool:
            pooled = pool.submit(gates.STANDARD_ERROR_WITH_FIELDS, _inline)
            with pytest.raises(FileNotFoundError, match=r"scripts/gone\.py"):
                pooled()

        expect_equal(capfd.readouterr().err, "")

    @staticmethod
    def test_a_gate_exit_is_raised_in_the_caller_and_the_pool_survives() -> None:
        with _pool() as pool:
            exiting = pool.submit(gates.EXITS, _inline)
            later = pool.submit(gates.PASSES, _inline)
            with pytest.raises(SystemExit) as raised:
                exiting()
            expect_equal(raised.value.code, 3)
            expect(is_(later(), True), "later() is True")


class TestPooledGate:
    """``PooledGate`` over a result this test supplies: no worker needed."""

    @staticmethod
    def test_standard_error_is_written_before_standard_output(
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        # One stream for both, so their order shows.
        both = io.StringIO()
        monkeypatch.setattr(sys, "stdout", both)
        monkeypatch.setattr(sys, "stderr", both)
        future: Future[pre_pr_pool_worker.GateRun] = Future()
        future.set_result(
            pre_pr_pool_worker.GateRun(value=True, output="out\n", errors="err\n", seconds=12.5)
        )
        pooled = pre_pr_pool.PooledGate(future, _inline, "Gate")

        expect(is_(pooled(), True), "pooled() is True")
        expect_equal(both.getvalue(), "err\nout\n")
        expect_equal(pooled.measured_seconds, 12.5)


class TestWorkerStart:
    """``start_worker`` in this process, which has no caller to watch."""

    @staticmethod
    def test_a_process_with_no_caller_is_left_alone() -> None:
        expect(multiprocessing.parent_process() is None, "multiprocessing.parent_process() is None")

        pre_pr_pool_worker.watch_caller()

    @staticmethod
    def test_it_adopts_the_state_the_caller_computed(monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("SKIP_AUTOFIX", "0")
        adopted: list[tuple[str, ...]] = []

        pre_pr_pool_worker.start_worker(
            lambda *state: adopted.append((*state, os.environ["SKIP_AUTOFIX"])),
            ("cache", "notes"),
            {},
        )

        expect_equal(adopted, [("cache", "notes", "1")])

    @staticmethod
    def test_it_starts_the_watch_even_without_state(monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("SKIP_AUTOFIX", "0")
        started = threading.Event()
        monkeypatch.setattr(pre_pr_pool_worker, "watch_caller", started.set)

        pre_pr_pool_worker.start_worker(None, (), {})

        expect(started.wait(timeout=5), "started.wait(timeout=5)")


class TestWorkerEntry:
    """``run_gate`` in this process: what one worker does around one gate."""

    @staticmethod
    def test_it_holds_standard_output_and_restores_the_descriptor(
        capfd: pytest.CaptureFixture[str],
    ) -> None:
        before = _descriptor(1)
        run = pre_pr_pool_worker.run_gate(gates.REGISTRY, gates.PASSES, REPO_ROOT, _ARGS)
        print("printed after the gate")

        expect_equal(_descriptor(1), before)
        expect_equal((run.output, run.errors), (f"[OK] scanned {REPO_ROOT.name}\n", ""))
        expect_equal(capfd.readouterr().out, "printed after the gate\n")

    @staticmethod
    def test_it_holds_standard_error_and_restores_the_descriptor(
        capfd: pytest.CaptureFixture[str],
    ) -> None:
        before = _descriptor(2)
        run = pre_pr_pool_worker.run_gate(gates.REGISTRY, gates.WRITES_TO_STDERR, REPO_ROOT, _ARGS)

        expect_equal(_descriptor(2), before)
        expect_equal((run.output, run.errors), ("", "note on stderr\n"))
        expect_equal(capfd.readouterr().err, "")

    @staticmethod
    def test_it_restores_both_descriptors_when_the_gate_raises() -> None:
        before = _descriptor(1), _descriptor(2)
        run = pre_pr_pool_worker.run_gate(gates.REGISTRY, gates.RAISES, REPO_ROOT, _ARGS)

        expect_equal((_descriptor(1), _descriptor(2)), before)
        if not isinstance(run.error, gates.GateSignalError):
            pytest.fail("Expected run.error to be a gates.GateSignalError")
        expect_equal(run.output, "before the raise\n")

    @staticmethod
    def test_it_returns_a_system_exit_as_data() -> None:
        run = pre_pr_pool_worker.run_gate(gates.REGISTRY, gates.EXITS, REPO_ROOT, _ARGS)

        if not isinstance(run.error, SystemExit):
            pytest.fail("Expected run.error to be a SystemExit")
        expect_equal(run.error.code, 3)

    @staticmethod
    def test_outside_a_worker_the_sigterm_handler_is_left_alone() -> None:
        before = signal.getsignal(signal.SIGTERM)

        with pre_pr_pool_worker.stop_on_sigterm():
            seen = signal.getsignal(signal.SIGTERM)

        expect_equal(seen, before)
        expect(
            signal.getsignal(signal.SIGTERM) is before, "signal.getsignal(signal.SIGTERM) is before"
        )
