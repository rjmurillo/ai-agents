"""The worker entry points of ``pre_pr_pool``, called in this process.

``TestPooledGate``, ``TestWorkerStart`` and ``TestWorkerEntry`` call
``PooledGate``, ``start_worker`` and ``run_gate`` directly, so no worker process
starts. ``test_pre_pr_pool.py`` starts the real workers.

Coverage:

- positive: standard error is written before standard output; ``run_gate``
  holds each stream and restores its descriptor; a worker start adopts the
  state the caller computed.
- negative: a gate that raises, ``SystemExit`` included, comes back as data
  and both descriptors are restored.
- edge: a process with no caller watches nothing; outside a worker the SIGTERM
  handler is left alone; the watch starts even with no state to adopt.
"""

from __future__ import annotations

import argparse
import copy
import io
import multiprocessing
import os
import signal
import sys
import threading
from concurrent.futures import Future
from multiprocessing.reduction import ForkingPickler
from operator import is_
from pathlib import Path

import pytest

from scripts.validation import pre_pr_pool_stop, pre_pr_pool_worker
from scripts.validation.pre_pr_pooled_gate import PooledGate
from tests.lib.expectations import expect, expect_equal
from tests.validation import pre_pr_pool_gates as gates
from tests.validation.pre_pr_pool_helpers import inline as _inline

REPO_ROOT = Path(__file__).resolve().parents[2]

# Import the way production imports (issue #2223): one class per exception.
_VALIDATION_DIR = REPO_ROOT / "scripts" / "validation"
if str(_VALIDATION_DIR) not in sys.path:
    sys.path.insert(0, str(_VALIDATION_DIR))
import base_refresh
import checks_ci_parity
import checks_common
from base_refresh import BaseRefreshTimeoutError

_ARGS = argparse.Namespace(quick=False)


class _RewritesError(Exception):
    """An error whose rebuilt copy has another text: each ``__init__`` adds a mark."""

    def __init__(self, message: str) -> None:
        super().__init__(f"{message}!")


# The two classes ``pre_pr.run_validation`` catches by name, and two that reach its
# plain ``Exception`` branch: one the gates raise for a missing base ref, one plain.
_MAPPED_ERRORS = [
    pytest.param(checks_common.MissingScriptSkip("a.py not present"), id="skip"),
    pytest.param(BaseRefreshTimeoutError("origin/main", " git fetch timed out\n"), id="timeout"),
    pytest.param(checks_ci_parity.BaseRefUnavailable("no base ref"), id="unavailable"),
    pytest.param(RuntimeError("boom"), id="any-exception"),
]


def _descriptor(number: int) -> tuple[int, int]:
    status = os.fstat(number)
    return status.st_dev, status.st_ino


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
        pooled = PooledGate(future, _inline, "Gate")

        expect(is_(pooled(), True), "pooled() is True")
        expect_equal(both.getvalue(), "err\nout\n")
        expect_equal(pooled.measured_seconds, 12.5)


class TestWorkerStart:
    """``start_worker`` in this process, which has no caller to watch."""

    @staticmethod
    def test_a_process_with_no_caller_is_left_alone() -> None:
        expect(multiprocessing.parent_process() is None, "multiprocessing.parent_process() is None")

        pre_pr_pool_stop.watch_caller()

    @staticmethod
    def test_it_adopts_the_state_the_caller_computed(monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("SKIP_AUTOFIX", "0")
        adopted: list[tuple[str, ...]] = []

        pre_pr_pool_stop.start_worker(
            lambda *state: adopted.append((*state, os.environ["SKIP_AUTOFIX"])),
            ("cache", "notes"),
        )

        expect_equal(adopted, [("cache", "notes", "1")])

    @staticmethod
    def test_it_starts_the_watch_even_without_state(monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("SKIP_AUTOFIX", "0")
        started = threading.Event()
        monkeypatch.setattr(pre_pr_pool_stop, "watch_caller", lambda _directory: started.set())

        pre_pr_pool_stop.start_worker(None, ())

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
    @pytest.mark.parametrize("error", _MAPPED_ERRORS)
    def test_it_sends_every_error_the_runner_maps_to_a_state(error: Exception) -> None:
        pre_pr_pool_worker._check_transport(error)

    @staticmethod
    @pytest.mark.parametrize("error", _MAPPED_ERRORS)
    def test_the_rebuilt_error_equals_the_original(error: Exception) -> None:
        rebuilt = copy.copy(error)

        expect_equal(type(rebuilt), type(error))
        expect_equal(str(rebuilt), str(error))

    @staticmethod
    def test_it_sends_the_timeout_that_a_refresh_raises(monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(base_refresh, "_retried", {})
        timed_out = (-1, "", "Command timed out after 45s")

        with pytest.raises(BaseRefreshTimeoutError) as raised:
            base_refresh.run_with_timeout_retry(
                lambda *_a, **_k: timed_out, ["git", "fetch"], "origin/main"
            )

        pre_pr_pool_worker._check_transport(raised.value)
        expect_equal(str(copy.copy(raised.value)), str(raised.value))

    @staticmethod
    def test_it_refuses_an_error_that_arrives_with_another_message() -> None:
        error = _RewritesError("a")

        # The pickle and the rebuild both work; only the text of the rebuilt error differs.
        expect(bool(ForkingPickler.dumps(error)), "the error pickles")
        expect_equal(str(copy.copy(error)), "a!!")
        with pytest.raises(
            RuntimeError, match="_RewritesError does not cross the process"
        ) as raised:
            pre_pr_pool_worker._check_transport(error)
        expect(
            raised.value.__cause__ is None, "the refusal comes from the comparison, with no cause"
        )

    @staticmethod
    def test_it_refuses_an_error_that_does_not_pickle() -> None:
        class LocalError(Exception):
            """A class defined in a function has no importable name."""

        with pytest.raises(RuntimeError, match="LocalError does not cross the process") as raised:
            pre_pr_pool_worker._check_transport(LocalError("a"))
        expect(
            raised.value.__cause__ is not None, "the refusal carries the pickle error as its cause"
        )

    @staticmethod
    def test_outside_a_worker_the_sigterm_handler_is_left_alone() -> None:
        before = signal.getsignal(signal.SIGTERM)

        with pre_pr_pool_stop.stop_on_sigterm():
            seen = signal.getsignal(signal.SIGTERM)

        expect_equal(seen, before)
        expect(
            signal.getsignal(signal.SIGTERM) is before, "signal.getsignal(signal.SIGTERM) is before"
        )
