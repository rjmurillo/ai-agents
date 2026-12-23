"""``pre_pr.py --jobs`` when the pool cannot start a gate: the pool ends, no gate is lost.

``test_pre_pr_pool_fallback.py`` covers a pool that a dead worker broke. This
file covers a start that raises. The failure can come from the OS,
the process transport or the executor itself.

The executor queues a gate before it starts a worker for it. So after a start
that raises, a live worker can still run the refused gate. While its workers
are alive, the pool must end the gates they hold before the caller runs a gate
itself.

Coverage:

- positive: a gate that a worker ran before the refusal keeps that result; a
  gate that the pool cancelled, the refused gate, and every later gate run in
  the caller.
- negative: each error type a start can raise is a refusal, not an escape; the
  ``with`` block ends inside a time limit when the first start raises.
- edge: a gate that the executor queued before the raise is finished when
  ``submit`` returns; the executor is not asked again after the first refusal.

The fault is injected at ``ProcessPoolExecutor.submit``, so the executor stays
whole. An actual per-user process limit would affect unrelated work.
"""

from __future__ import annotations

import argparse
import time
from concurrent.futures import Future, ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from operator import is_
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from scripts.validation import pre_pr_pool, pre_pr_pool_deadline
from tests.lib.expectations import expect, expect_equal
from tests.validation import pre_pr_pool_gates as gates
from tests.validation.pre_pr_pool_helpers import INLINE_VALUE as _INLINE_VALUE
from tests.validation.pre_pr_pool_helpers import POOL_STARTS
from tests.validation.pre_pr_pool_helpers import inline as _inline

if TYPE_CHECKING:
    from collections.abc import Callable

    from scripts.validation.pre_pr_pool_worker import GateRun, Registry

REPO_ROOT = Path(__file__).resolve().parents[2]

_ARGS = argparse.Namespace(quick=False)
_REFUSED = "the worker pool takes no more gates"
_REAL_SUBMIT = ProcessPoolExecutor.submit


class _Starts:
    """Replace ``ProcessPoolExecutor.submit``: start number ``fails_at`` raises ``error``.

    ``queue_first`` makes that start do what the executor does when it cannot
    start a worker: it queues the gate, and then it raises.
    """

    def __init__(self, fails_at: int, error: Exception, *, queue_first: bool = False) -> None:
        self.calls = 0
        self.futures: list[Future[GateRun]] = []
        self._fails_at = fails_at
        self._error = error
        self._queue_first = queue_first

    def install(self, monkeypatch: pytest.MonkeyPatch) -> None:
        starts = self

        def submit(
            executor: ProcessPoolExecutor,
            function: Callable[..., GateRun],
            /,
            *args: Registry | int | Path | argparse.Namespace,
        ) -> Future[GateRun]:
            starts.calls += 1
            fails = starts.calls == starts._fails_at
            if not fails or starts._queue_first:
                starts.futures.append(_REAL_SUBMIT(executor, function, *args))
            if fails:
                raise starts._error
            return starts.futures[-1]

        monkeypatch.setattr(ProcessPoolExecutor, "submit", submit)


@pytest.mark.skipif(not POOL_STARTS, reason="the pool starts no worker here")
class TestAStartThatRaises:
    @staticmethod
    @pytest.mark.parametrize(
        "error",
        [
            EOFError("unexpected EOF"),
            OSError("Resource temporarily unavailable"),
            RuntimeError("cannot schedule new futures after shutdown"),
            BrokenProcessPool("a child process terminated abruptly"),
            ValueError("an error no list of start errors would name"),
        ],
    )
    def test_the_first_start_that_raises_runs_every_gate_in_the_caller(
        monkeypatch: pytest.MonkeyPatch,
        capfd: pytest.CaptureFixture[str],
        error: Exception,
    ) -> None:
        starts = _Starts(1, error)
        starts.install(monkeypatch)
        began = time.monotonic()

        with pre_pr_pool.open_gate_pool(gates.REGISTRY, REPO_ROOT, _ARGS, 2) as pool:
            if pool is None:
                pytest.fail("Expected a value for pool, got None")
            refused = [pool.submit(gates.PASSES, _inline, f"Gate {n}") for n in range(3)]

        # No worker ever started, so neither the refusal nor the exit waits.
        deadline_seconds = 30
        expect(time.monotonic() - began < deadline_seconds, "Pool refusal took 30 seconds or more")
        expect(all(gate is _inline for gate in refused), "all(gate is _inline for gate in refused)")
        # The executor is asked once. One note names the error.
        expect_equal(starts.calls, 1)
        note = capfd.readouterr().err
        expect_equal(note.count(_REFUSED), 1)
        expect(f"({type(error).__name__})" in note, 'f"({type(error).__name__})" in note')

    @staticmethod
    def test_each_gate_that_started_has_one_result_from_its_worker_or_the_caller(
        monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str]
    ) -> None:
        # Two workers need about 6 s for these gates, so the last one still waits.
        earlier_count = 40
        starts = _Starts(earlier_count + 1, EOFError("unexpected EOF"))
        starts.install(monkeypatch)

        with pre_pr_pool.open_gate_pool(gates.REGISTRY, REPO_ROOT, _ARGS, 2) as pool:
            if pool is None:
                pytest.fail("Expected a value for pool, got None")
            earlier = [
                pool.submit(gates.SLEEPS_BRIEFLY, _inline, "Earlier") for _ in range(earlier_count)
            ]
            refused = pool.submit(gates.PASSES, _inline, "Refused")
            later = pool.submit(gates.PASSES, _inline, "Later")

            # The refusal waited: every gate is done in a worker or cancelled.
            expect(
                all(future.done() for future in starts.futures),
                "all(future.done() for future in starts.futures)",
            )
            expect(refused is _inline, "refused is _inline")
            expect(later is _inline, "later is _inline")
            cancelled = [future.cancelled() for future in starts.futures]
            # The first gate was in a worker before the refusal could cancel it,
            # and the last one was not: the pool cancelled it.
            expect(is_(cancelled[0], False), "cancelled[0] is False")
            expect(is_(cancelled[-1], True), "cancelled[-1] is True")
            results = [gate() for gate in earlier]

        # A cancelled gate ran in the caller; every other one kept its worker's result.
        expect_equal(results, [_INLINE_VALUE if gone else True for gone in cancelled])
        expect_equal(starts.calls, earlier_count + 1)
        note = capfd.readouterr().err
        expect_equal(note.count(_REFUSED), 1)
        # One cause cost every cancelled gate its result: one note, then one count.
        expect_equal(note.count("no result from its worker (CancelledError)"), 1)
        count = f"--jobs: {sum(cancelled)} gates had no result from their worker (CancelledError)"
        expect_equal(note.count(count), 1 if sum(cancelled) > 1 else 0)

    @staticmethod
    def test_a_gate_queued_before_the_raise_is_finished_when_submit_returns(
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        starts = _Starts(2, EOFError("unexpected EOF"), queue_first=True)
        starts.install(monkeypatch)

        with pre_pr_pool.open_gate_pool(gates.REGISTRY, REPO_ROOT, _ARGS, 2) as pool:
            if pool is None:
                pytest.fail("Expected a value for pool, got None")
            earlier = pool.submit(gates.SLEEPS_BRIEFLY, _inline, "Earlier")
            refused = pool.submit(gates.SLEEPS_BRIEFLY, _inline, "Queued, then refused")

            # The executor holds two gates: the earlier one and the refused one.
            # Neither is still running, so the caller's run of the refused
            # gate cannot overlap a worker's run of it.
            expect_equal(len(starts.futures), 2)
            expect(
                all(future.done() for future in starts.futures),
                "all(future.done() for future in starts.futures)",
            )
            expect(refused is _inline, "refused is _inline")
            expect(refused() is _INLINE_VALUE, "refused() is _INLINE_VALUE")
            expect(is_(earlier(), True), "earlier() is True")

    @staticmethod
    def test_refusal_cannot_wait_forever_for_an_earlier_gate(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        starts = _Starts(2, EOFError("unexpected EOF"))
        starts.install(monkeypatch)
        monkeypatch.setattr(pre_pr_pool_deadline, "POOL_SECONDS", 3.0)
        args = argparse.Namespace(quick=False, pid_dir=str(tmp_path))
        began = time.monotonic()
        startup_limit = 2
        wait_limit = 10

        def exercise_gate() -> None:
            with pre_pr_pool.open_gate_pool(gates.REGISTRY, REPO_ROOT, args, 2) as pool:
                if pool is None:
                    pytest.fail("Expected a worker pool")
                pool.submit(gates.WAITS_TO_BE_KILLED, _inline)
                while not list(tmp_path.glob("*.pid")) and time.monotonic() - began < startup_limit:
                    time.sleep(0.02)
                pool.submit(gates.PASSES, _inline)

        with pytest.raises(TimeoutError, match="worker shutdown"):
            exercise_gate()
        expect(time.monotonic() - began < wait_limit, "refused submission exceeded the deadline")
        expect_equal(starts.calls, 2)
