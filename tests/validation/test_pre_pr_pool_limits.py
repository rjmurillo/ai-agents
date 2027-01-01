"""Bound the worker wait and output without hiding a failed gate or a byte of output."""

from __future__ import annotations

import argparse
import contextlib
import errno
import os
import sys
import tempfile
import time
from concurrent.futures import Future
from operator import is_
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest

from scripts.validation import pre_pr_headroom, pre_pr_pool_deadline, pre_pr_pool_stop
from scripts.validation import pre_pr_pool as pool
from scripts.validation import pre_pr_pool_worker as worker
from scripts.validation.pre_pr_pooled_gate import PooledGate
from tests.lib.expectations import expect, expect_equal
from tests.validation import pre_pr_pool_gates as gates
from tests.validation.pre_pr_pool_helpers import POOL_STARTS, has_ended, wait_until

if TYPE_CHECKING:
    from collections.abc import Generator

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
    run = worker.run_gate(gates.REGISTRY, 0, tmp_path, _ARGS, tmp_path / "stderr")
    expect_equal(isinstance(run.output, Path), extra > 0)
    expect_equal(isinstance(run.errors, Path), extra > 0)
    future: Future[worker.GateRun] = Future()
    future.set_result(run)
    expect(
        is_(PooledGate(future, _never_inline, "output", stderr=tmp_path / "stderr")(), True),
        "gate failed",
    )
    expect_equal(tuple(capfd.readouterr()), (content, content))
    expect_equal(list(tmp_path.iterdir()), [])


@pytest.mark.skipif(not POOL_STARTS, reason="the pool starts no worker here")
@pytest.mark.parametrize("read", [True, False])
def test_deadline_stops_live_workers_on_read_or_shutdown(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, read: bool
) -> None:
    args = argparse.Namespace(quick=False, pid_dir=str(tmp_path))
    monkeypatch.setattr(pre_pr_pool_deadline, "POOL_SECONDS", 3.0)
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


@pytest.mark.skipif(not POOL_STARTS, reason="the pool starts no worker here")
@pytest.mark.parametrize("daemon", [False, True])
def test_a_worker_that_does_not_end_after_its_last_gate_is_stopped_at_the_deadline(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capfd: pytest.CaptureFixture[str],
    *,
    daemon: bool,
) -> None:
    # The thread outlives every limit here, so only the pool can end a worker that waits for it.
    args = argparse.Namespace(quick=False, pid_dir=str(tmp_path), daemon=daemon, thread_seconds=30)
    limit = 4.0
    slack = 2.0
    monkeypatch.setattr(pre_pr_pool_deadline, "POOL_SECONDS", limit)

    @contextlib.contextmanager
    def kept(**_options: str | bool) -> Generator[str, None, None]:
        # Nothing removes this directory before ``close``, so only ``close`` can
        # stop the worker through it.
        (tmp_path / "pool").mkdir()
        yield str(tmp_path / "pool")

    monkeypatch.setattr(tempfile, "TemporaryDirectory", kept)
    began = time.monotonic()

    with pool.open_gate_pool(gates.REGISTRY, tmp_path, args, 2) as opened:
        if opened is None:
            pytest.fail("Expected a worker pool")
        expect(is_(opened.submit(gates.LEAVES_A_THREAD, _never_inline)(), True), "gate failed")
        read = time.monotonic()
    closed = time.monotonic()

    if daemon:
        # Negative control: a worker that can end does, and the pool does not wait.
        expect(closed - read < slack, "The pool waited for a worker that could end")
    else:
        expect(closed - began >= limit, "The pool did not give the worker its deadline")
        expect(closed - began < limit + slack, "The pool waited for the worker past its deadline")
    # The wait is in no gate row, so a note names it; a pool that did not wait prints none.
    stopped = "NOTE: --jobs: stopped workers that had no gate left after a wait of "
    expect_equal(capfd.readouterr().err.count(stopped), 0 if daemon else 1)
    (record,) = tmp_path.glob("*.pid")
    expect(wait_until(lambda: has_ended(int(record.stem)), 5), "The worker still runs")


@pytest.mark.skipif(not POOL_STARTS, reason="the pool starts no worker here")
def test_each_pool_reads_the_callers_marker_policy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for policy in ("0", "1", "true", None):
        for key in (
            "REVIEW_MARKER_ENFORCED",
            "CI",
            "GITHUB_ACTIONS",
            "STRICT_CANONICAL_CHECK",
            "GH_REPO",
        ):
            if policy is None:
                monkeypatch.delenv(key, raising=False)
            else:
                monkeypatch.setenv(key, policy)
        args = argparse.Namespace(marker_policy=policy)
        with pool.open_gate_pool(gates.REGISTRY, tmp_path, args, 2) as opened:
            if opened is None:
                pytest.fail("Expected a worker pool")
            read = opened.submit(gates.READS_MARKER_POLICY, _never_inline)
            expect(is_(read(), True), f"Worker missed marker policy {policy!r}")


def test_timeout_keeps_completed_findings_and_duration(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv(pre_pr_headroom.FAST_STAGE_RAN_ENV, raising=False)
    monkeypatch.setattr(pre_pr_pool_deadline, "POOL_SECONDS", 0.0)
    deadline = pre_pr_pool_deadline.PoolDeadline()
    stalled: Future[worker.GateRun] = Future()
    ready: Future[worker.GateRun] = Future()
    ready.set_result(worker.GateRun(value=False, output="out\n", errors="finding\n", seconds=1.25))
    with pytest.raises(TimeoutError, match=r"deadline exceeded.*stalled"):
        PooledGate(stalled, _never_inline, "stalled", deadline)()
    completed = PooledGate(ready, _never_inline, "ready", deadline)
    expect(is_(completed(), False), "Lost completed failure")
    expect_equal(completed.measured_seconds, 1.25)
    expect_equal(tuple(capsys.readouterr()), ("out\n", "finding\n"))
    with pytest.raises(TimeoutError, match=r"interrupted.*pending"):
        PooledGate(stalled, _never_inline, "pending", deadline)()
    expect(deadline.expired, "Reading a completed result cleared the timeout")


def test_child_scan_continues_after_a_thread_exits(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    live = tmp_path / "live"
    live.mkdir()
    (live / "children").write_text("12345 12346", encoding="utf-8")
    with monkeypatch.context() as patch:
        patch.setattr(Path, "iterdir", lambda _root: iter((tmp_path / "gone", live)))
        children = pre_pr_pool_stop.child_pids()
    expect_equal(children, [12345, 12346])


@pytest.mark.skipif(not POOL_STARTS, reason="the pool starts no worker here")
def test_timeout_replays_bounded_stderr_in_order_and_cleans_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    args = argparse.Namespace(quick=False, pid_dir=str(tmp_path), diagnostic=True)
    monkeypatch.setattr(pre_pr_pool_deadline, "POOL_SECONDS", 3.0)
    with pool.open_gate_pool(gates.REGISTRY, tmp_path, args, 2) as opened:
        if opened is None:
            pytest.fail("Expected a worker pool")
        stalled = opened.submit(gates.WAITS_TO_BE_KILLED, _never_inline, "stalled")
        completed = opened.submit(gates.WRITES_TO_STDERR, _never_inline, "completed")
        with pytest.raises(pre_pr_pool_deadline.PoolTimeoutError):
            stalled()
        expect(is_(completed(), True), "Lost neighbor result")
        (directory,) = tmp_path.glob("pre-pr-*")
    text = capsys.readouterr().err
    expect_equal(text.count("stalled diagnostic"), 1)
    expect_equal(text.count("note on stderr"), 1)
    expect(text.endswith("stalled diagnostic\nnote on stderr\n"), "Reordered stderr")
    expect(text.count("x") < worker.STREAM_LIMIT, "Timeout replay was unbounded")
    expect(not directory.exists(), "Stderr files survived shutdown")
