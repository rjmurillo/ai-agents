"""Bound the worker wait and output without hiding a failed gate or a byte of output."""

from __future__ import annotations

import argparse
import errno
import multiprocessing
import os
import sys
import time
from concurrent.futures import Future
from operator import is_
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts.validation import pre_pr_pool as pool
from scripts.validation import pre_pr_pool_worker as worker
from tests.lib.expectations import expect, expect_equal
from tests.validation import pre_pr_pool_gates as gates

_ARGS = argparse.Namespace(quick=False)


def _never_inline() -> bool:
    pytest.fail("A timeout must not run a stalled gate again")


def test_capture_restores_and_closes_saved_descriptors_on_flush_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = os.dup
    before = [os.fstat(fd) for fd in (1, 2)]
    saved: list[int] = []

    def track(fd: int) -> int:
        saved.append(original(fd))
        return saved[-1]

    def fail() -> None:
        message = "injected flush failure"
        raise OSError(message)

    def gate(_root: Path, _args: argparse.Namespace) -> bool:
        monkeypatch.setattr(sys.stderr, "flush", fail)
        return True

    monkeypatch.setattr(gates, "GATES", (SimpleNamespace(run=gate),))
    monkeypatch.setattr(os, "dup", track)
    with pytest.raises(OSError, match="injected flush failure"):
        worker.run_gate(gates.REGISTRY, 0, tmp_path, _ARGS)

    expect_equal([os.fstat(fd) for fd in (1, 2)], before)
    expect_equal(len(saved), 2)
    for descriptor in saved:
        with pytest.raises(OSError, match=os.strerror(errno.EBADF)):
            os.fstat(descriptor)


@pytest.mark.parametrize("extra", [0, 1, worker.STREAM_LIMIT * 2])
def test_large_output_streams_without_losing_line_endings(
    extra: int, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str]
) -> None:
    content = "x" * (worker.STREAM_LIMIT + extra - 3) + "é\r\n"

    def gate(_root: Path, _args: argparse.Namespace) -> bool:
        print(content, end="")
        print(content, end="", file=sys.stderr)
        return True

    monkeypatch.setattr(gates, "GATES", (SimpleNamespace(run=gate),))
    run = worker.run_gate(gates.REGISTRY, 0, tmp_path, _ARGS, tmp_path)
    expect_equal(isinstance(run.output, Path), extra > 0)
    expect_equal(isinstance(run.errors, Path), extra > 0)
    future: Future[worker.GateRun] = Future()
    future.set_result(run)
    expect(is_(pool.PooledGate(future, _never_inline, "output")(), True), "gate failed")
    expect_equal(tuple(capfd.readouterr()), (content, content))
    expect_equal(list(tmp_path.iterdir()), [])


@pytest.mark.skipif(
    "forkserver" not in multiprocessing.get_all_start_methods(), reason="requires forkserver"
)
@pytest.mark.parametrize("read", [True, False])
def test_deadline_stops_live_workers_on_read_or_shutdown(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, read: bool
) -> None:
    args = argparse.Namespace(quick=False, pid_dir=str(tmp_path))
    monkeypatch.setattr(pool, "POOL_SECONDS", 3.0)
    began = time.monotonic()
    startup_limit = 2
    wait_limit = 10

    def exercise_gate() -> None:
        with pool.open_gate_pool(gates.REGISTRY, tmp_path, args, 2) as opened:
            if opened is None:
                pytest.fail("Expected a worker pool")
            blocked = opened.submit(gates.WAITS_TO_BE_KILLED, _never_inline)
            while not list(tmp_path.glob("*.pid")) and time.monotonic() - began < startup_limit:
                time.sleep(0.02)
            if read:
                blocked()

    with pytest.raises(TimeoutError, match="deadline exceeded"):
        exercise_gate()
    expect(time.monotonic() - began < wait_limit, "deadline did not bound the wait")
    (record,) = tmp_path.glob("*.pid")
    pid = int(record.stem)
    cleanup_limit = 15
    while time.monotonic() - began < cleanup_limit:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return
        time.sleep(0.05)
    pytest.fail("Worker still alive after shutdown")
