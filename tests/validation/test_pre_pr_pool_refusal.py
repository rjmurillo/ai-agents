"""``pre_pr.py --jobs`` when the pool cannot start a gate: the pool ends, no gate is lost.

``test_pre_pr_pool_fallback.py`` covers a pool that a dead worker broke. This
file covers a start that raises. A forkserver that cannot fork a worker (the
host is at its process limit) answers the start with ``EOFError``, which is
not an ``OSError``. Before the fix that error left ``open_gate_pool`` and
``pre_pr.py`` ended with a traceback, although the serial run would pass.

The executor queues a gate before it starts a worker for it. So after a start
that raises, a live worker can still run the refused gate. The pool must end
the gates its workers hold before the caller runs a gate itself.

Coverage:

- positive: gates that started before the refusal keep the result of their
  worker; the refused gate and every later gate run in the caller.
- negative: each error type a start can raise is a refusal, not an escape; the
  ``with`` block ends inside a time limit when the first start raises.
- edge: a gate that the executor queued before the raise is finished when
  ``submit`` returns; the executor is not asked again after the first refusal.

The fault is injected at ``ProcessPoolExecutor.submit``. A process limit on the
forkserver is not usable in CI: the limit counts every process of the user and
does not bind a root user.
"""

from __future__ import annotations

import argparse
import time
from collections.abc import Callable
from concurrent.futures import Future, ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from pathlib import Path

import pytest

from scripts.validation import pre_pr_pool
from scripts.validation.evidence import CheckOutcome
from tests.validation import pre_pr_pool_gates as gates

REPO_ROOT = Path(__file__).resolve().parents[2]

_ARGS = argparse.Namespace(quick=False)
_INLINE_VALUE = CheckOutcome.passed("ran in the caller", revision="HEAD", scope="one gate")
_REFUSED = "the worker pool takes no more gates"
_REAL_SUBMIT = ProcessPoolExecutor.submit


def _inline() -> CheckOutcome:
    return _INLINE_VALUE


class _Starts:
    """Replace ``ProcessPoolExecutor.submit``: start number ``fails_at`` raises ``error``.

    ``queue_first`` makes that start do what the executor does when it cannot
    start a worker: it queues the gate, and then it raises.
    """

    def __init__(self, fails_at: int, error: Exception, *, queue_first: bool = False) -> None:
        self.calls = 0
        self.futures: list[Future[object]] = []
        self._fails_at = fails_at
        self._error = error
        self._queue_first = queue_first

    def install(self, monkeypatch: pytest.MonkeyPatch) -> None:
        starts = self

        def submit(
            executor: ProcessPoolExecutor,
            function: Callable[..., object],
            /,
            *args: object,
            **kwargs: object,
        ) -> Future[object]:
            starts.calls += 1
            fails = starts.calls == starts._fails_at
            if not fails or starts._queue_first:
                starts.futures.append(_REAL_SUBMIT(executor, function, *args, **kwargs))
            if fails:
                raise starts._error
            return starts.futures[-1]

        monkeypatch.setattr(ProcessPoolExecutor, "submit", submit)


class TestAStartThatRaises:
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
        self,
        monkeypatch: pytest.MonkeyPatch,
        capfd: pytest.CaptureFixture[str],
        error: Exception,
    ) -> None:
        starts = _Starts(1, error)
        starts.install(monkeypatch)
        began = time.monotonic()

        with pre_pr_pool.open_gate_pool(gates.REGISTRY, REPO_ROOT, _ARGS, 2) as pool:
            assert pool is not None
            refused = [pool.submit(gates.PASSES, _inline, f"Gate {n}") for n in range(3)]

        # No worker ever started, so neither the refusal nor the exit waits.
        assert time.monotonic() - began < 30
        assert all(gate is _inline for gate in refused)
        # The executor is asked once. One note names the error.
        assert starts.calls == 1
        note = capfd.readouterr().err
        assert note.count(_REFUSED) == 1
        assert f"({type(error).__name__})" in note

    def test_gates_that_started_keep_the_result_of_their_worker(
        self, monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str]
    ) -> None:
        starts = _Starts(3, EOFError("unexpected EOF"))
        starts.install(monkeypatch)

        with pre_pr_pool.open_gate_pool(gates.REGISTRY, REPO_ROOT, _ARGS, 2) as pool:
            assert pool is not None
            earlier = [pool.submit(gates.SLEEPS_BRIEFLY, _inline, "Earlier") for _ in range(2)]
            refused = pool.submit(gates.PASSES, _inline, "Refused")
            later = pool.submit(gates.PASSES, _inline, "Later")

            # The refusal waited for the two workers: their gates are done.
            assert all(future.done() for future in starts.futures)
            assert refused is _inline
            assert later is _inline
            assert [gate() for gate in earlier] == [True, True]

        assert starts.calls == 3
        note = capfd.readouterr().err
        assert note.count(_REFUSED) == 1
        assert "no result from its worker" not in note

    def test_a_gate_queued_before_the_raise_is_finished_when_submit_returns(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        starts = _Starts(2, EOFError("unexpected EOF"), queue_first=True)
        starts.install(monkeypatch)

        with pre_pr_pool.open_gate_pool(gates.REGISTRY, REPO_ROOT, _ARGS, 2) as pool:
            assert pool is not None
            earlier = pool.submit(gates.SLEEPS_BRIEFLY, _inline, "Earlier")
            refused = pool.submit(gates.SLEEPS_BRIEFLY, _inline, "Queued, then refused")

            # The executor holds two gates: the earlier one and the refused one.
            # Neither is still running, so the caller's run of the refused
            # gate cannot overlap a worker's run of it.
            assert len(starts.futures) == 2
            assert all(future.done() for future in starts.futures)
            assert refused is _inline
            assert refused() is _INLINE_VALUE
            assert earlier() is True
