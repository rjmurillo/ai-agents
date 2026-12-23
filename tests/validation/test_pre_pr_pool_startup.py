"""Exercise launch, shutdown and reporting failures through the real caller."""

from __future__ import annotations

import argparse
import errno
import os
import signal
import tempfile
import threading
import time
from concurrent.futures import Future
from typing import TYPE_CHECKING
from unittest.mock import Mock

import pytest

from scripts.validation import pre_pr, pre_pr_pool_deadline
from scripts.validation import pre_pr_pool as pool
from scripts.validation import pre_pr_pool_worker as worker
from scripts.validation.pre_pr_pooled_gate import PooledGate
from tests.lib.expectations import expect, expect_equal
from tests.validation import pre_pr_pool_gates as gates
from tests.validation.pre_pr_pool_helpers import POOL_STARTS

if TYPE_CHECKING:
    from pathlib import Path

_ARGS = argparse.Namespace(quick=False)
_POSIX = pytest.mark.skipif(os.name != "posix", reason="worker startup requires POSIX")
_WORKERS = pytest.mark.skipif(not POOL_STARTS, reason="the pool starts no worker here")


@_WORKERS
def test_unsupported_semaphore_limits_fall_back_to_serial(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    constructor = Mock(side_effect=NotImplementedError("system provides too few semaphores"))
    monkeypatch.setattr(pool, "ProcessPoolExecutor", constructor)
    with pool.open_gate_pool(gates.REGISTRY, tmp_path, _ARGS, 2) as opened:
        expect(opened is None, "An unsupported pool must run serially")
    constructor.assert_called_once()
    expect("too few semaphores" in capsys.readouterr().err, "Missing fallback reason")


@_WORKERS
def test_a_pool_directory_that_cannot_be_removed_does_not_raise(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(pool, "ProcessPoolExecutor", Mock())
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    remove = os.rmdir

    def busy(path: str, *, dir_fd: int | None = None) -> None:
        # A stopped worker that still writes makes the kernel refuse the removal.
        if "pre-pr-" in os.fspath(path):
            raise OSError(errno.ENOTEMPTY, "Directory not empty", os.fspath(path))
        remove(path, dir_fd=dir_fd)

    monkeypatch.setattr(os, "rmdir", busy)

    with pool.open_gate_pool(gates.REGISTRY, tmp_path, _ARGS, 2) as opened:
        expect(opened is not None, "Expected a pool")

    left = [entry.name for entry in tmp_path.iterdir()]
    expect_equal(len(left), 1)
    expect(left[0].startswith("pre-pr-"), f"Expected the pool directory, got {left}")


@_WORKERS
def test_the_callers_work_before_the_pool_counts_against_the_pool_deadline(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(pool, "ProcessPoolExecutor", Mock())
    monkeypatch.setattr(pre_pr_pool_deadline, "POOL_SECONDS", 0.2)

    no_state: pool.WorkerState = (None, ())

    def slow_state() -> pool.WorkerState:
        # Longer than the whole limit, as a base-ref fetch that waits can be.
        time.sleep(0.25)
        return no_state

    inline = Mock(return_value=True)
    with pool.open_gate_pool(gates.REGISTRY, tmp_path, _ARGS, 2, slow_state) as opened:
        if opened is None:
            pytest.fail("Expected a pool, got a serial run")
        with pytest.raises(pre_pr_pool_deadline.PoolTimeoutError, match="during startup"):
            opened.submit(0, inline)
    inline.assert_not_called()


# The refused submit arms the startup alarm first, and Windows has no SIGALRM.
@pytest.mark.parametrize("refuse", [False, pytest.param(True, marks=_POSIX)])
def test_drain_thread_failure_stops_workers_and_preserves_refusal_fallback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, refuse: bool
) -> None:
    executor = Mock()
    executor.submit.side_effect = [Future(), RuntimeError("cannot start worker")]
    opened = pool.GatePool(executor, gates.REGISTRY, tmp_path, _ARGS, tmp_path)
    start = Mock(side_effect=RuntimeError("cannot start drain"))
    monkeypatch.setattr(threading.Thread, "start", start)
    inline = Mock(return_value=True)
    if refuse:
        opened.submit(1, inline)
        expect(opened.submit(0, inline)(), "Refused gate did not run")
        inline.assert_called_once()
    opened.close()
    opened.close()
    start.assert_called_once()
    executor.terminate_workers.assert_called_once()


@_POSIX
@pytest.mark.parametrize(
    "stopped", [KeyboardInterrupt(), pre_pr_pool_deadline.PoolTimeoutError("exceeded")]
)
def test_a_shutdown_that_stops_removes_the_pool_directory_before_it_stops_the_workers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stopped: BaseException
) -> None:
    directory = tmp_path / "pool"
    directory.mkdir()
    executor = Mock()
    # A gate with no result, so a timeout here is a pool timeout.
    executor.submit.return_value = Future()
    # After a shutdown request the real call can wait for workers that only
    # the removal of the directory ends.
    executor.terminate_workers.side_effect = lambda: expect(
        not directory.exists(), "The workers were stopped before the directory was removed"
    )
    opened = pool.GatePool(executor, gates.REGISTRY, tmp_path, _ARGS, directory)
    opened.submit(0, Mock())
    monkeypatch.setattr(pre_pr_pool_deadline.PoolDeadline, "read", Mock(side_effect=stopped))

    with pytest.raises(type(stopped)):
        opened.close()

    executor.terminate_workers.assert_called_once()


@_WORKERS
def test_launch_deadline_interrupts_a_blocked_submit_inside_the_executor_lock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A wait in submit holds the same lock that termination needs.
    lock = threading.Lock()
    executor = Mock()
    guard = 2.0

    def stall() -> None:
        with lock:
            time.sleep(guard)

    def terminate() -> None:
        expect(not lock.locked(), "Startup must release the lock before termination")

    executor.submit.side_effect = lambda *_args: stall()
    executor.terminate_workers.side_effect = terminate
    monkeypatch.setattr(pool, "ProcessPoolExecutor", Mock(return_value=executor))
    monkeypatch.setattr(pre_pr_pool_deadline, "POOL_SECONDS", 0.1)
    old = signal.getsignal(signal.SIGALRM)
    before = signal.getitimer(signal.ITIMER_REAL)
    began = time.monotonic()

    def launch() -> None:
        with pool.open_gate_pool(gates.REGISTRY, tmp_path, _ARGS, 2) as opened:
            if opened is None:
                pytest.fail("Expected a pool")
            opened.submit(0, lambda: False)

    with pytest.raises(TimeoutError, match="startup"):
        launch()
    expect(time.monotonic() - began < guard, "Startup stayed blocked")
    executor.terminate_workers.assert_called_once()
    expect_equal(signal.getsignal(signal.SIGALRM), old)
    after = signal.getitimer(signal.ITIMER_REAL)
    expect_equal(after[1], before[1])
    expect(before[0] - guard <= after[0] <= before[0], "Changed the caller's alarm")


@pytest.mark.parametrize("passed", [True, False])
def test_compact_worker_output_spills_and_cleans_the_worker_file(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    *,
    passed: bool,
) -> None:
    marker = "sample\r\n" * worker.STREAM_LIMIT
    path = tmp_path / "stdout"
    path.write_text(marker, encoding="utf-8", newline="")
    future: Future[worker.GateRun] = Future()
    future.set_result(worker.GateRun(value=passed, output=path, errors="", seconds=1.0))
    callback = PooledGate(future, lambda: False, "large")
    disk = Mock(wraps=tempfile.TemporaryFile)
    monkeypatch.setattr(tempfile, "TemporaryFile", disk)
    state = pre_pr.ValidationState(compact=True)
    expect_equal(pre_pr.run_validation("large", state, callback), passed)
    expect(not path.exists(), "The worker spill survived replay")
    disk.assert_called_once()
    text = capsys.readouterr().out
    if passed:
        expect_equal(text, "")
    else:
        expect(marker in text, "Failure lost worker output")


def test_timeout_duration_is_reported_as_wait_time(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    state = pre_pr.ValidationState(compact=True)
    monkeypatch.setattr(pre_pr_pool_deadline, "POOL_SECONDS", 0.0)
    deadline = pre_pr_pool_deadline.PoolDeadline()
    for name in ("expired", "interrupted"):
        callback = PooledGate(Future(), lambda: True, name, deadline)
        expect(not pre_pr.run_validation(name, state, callback), "Timeout accepted")
        expect("caller wait" in state.outcomes()[-1].detail, "Summary lacks duration source")
        text = capsys.readouterr().out
        expect("caller wait" in text and "completed in" not in text, "Claimed a completion")


@_POSIX
@pytest.mark.parametrize("blocked", [True, False])
def test_unavailable_alarm_preserves_the_caller_timer_and_runs_inline(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, blocked: bool
) -> None:
    executor = Mock()
    opened = pool.GatePool(executor, gates.REGISTRY, tmp_path, _ARGS, tmp_path)
    mask = {signal.SIGALRM} if blocked else set()
    monkeypatch.setattr(signal, "pthread_sigmask", Mock(return_value=mask))
    monkeypatch.setattr(signal, "getitimer", Mock(return_value=(1.0, 0.0)))
    arm = Mock()
    monkeypatch.setattr(signal, "setitimer", arm)
    inline = Mock(return_value=True)
    expect(opened.submit(0, inline)(), "Unavailable alarm lost a gate")
    inline.assert_called_once()
    arm.assert_not_called()
    executor.submit.assert_not_called()
    executor.terminate_workers.assert_called_once()


def test_timer_start_failure_still_reports_compact_failure(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(threading.Timer, "start", Mock(side_effect=RuntimeError("no threads")))
    state = pre_pr.ValidationState(compact=True)
    expect(not pre_pr.run_validation("fixture", state, lambda: False), "Failure accepted")
    text = capsys.readouterr().out
    expect("slow timer unavailable" in text and "[FAIL] fixture" in text, "Missing failure")


@_WORKERS
def test_manager_launch_failure_uses_inline_once_per_gate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    real_start = threading.Thread.start
    failed: list[str] = []

    def start(thread: threading.Thread) -> None:
        if not failed and type(thread).__name__ == "_ExecutorManagerThread":
            failed.append(thread.name)
            message = "manager launch refused"
            raise RuntimeError(message)
        real_start(thread)

    monkeypatch.setattr(threading.Thread, "start", start)
    first = Mock(return_value=True)
    later = Mock(return_value=False)
    with pool.open_gate_pool(gates.REGISTRY, tmp_path, _ARGS, 2) as opened:
        if opened is None:
            pytest.fail("Expected a pool")
        expect(opened.submit(gates.PASSES, first)(), "First gate was lost")
        expect(not opened.submit(gates.PASSES, later)(), "Later gate was lost")
    expect_equal(len(failed), 1)
    first.assert_called_once()
    later.assert_called_once()
    expect_equal(capsys.readouterr().err.count("takes no more gates"), 1)
