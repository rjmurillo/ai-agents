"""An interrupt must not leave ``Popen.__exit__`` closing a pipe a reader holds.

CWE-667: on Windows, closing a pipe object while a reader thread is blocked in
a synchronous read can block the closing thread. The timeout path already
abandons live streams first. These tests drive the interrupt path with a fake
whose ``__exit__`` records what stream state ``Popen.__exit__`` would see.
"""

from __future__ import annotations

import io
import subprocess
import sys
import threading
import time
from types import SimpleNamespace
from typing import Any, cast

import pytest

from scripts.validation import subprocess_runner, windows_pipes
from scripts.validation.subprocess_runner import _run_in_group
from scripts.validation.windows_pipes import (
    _PIPE_STATE_ATTR,
    _abandon_live_pipe_streams,
    _PipeReader,
    _windows_pipe_readers,
)


class _InterruptedPopen:
    """Fake child whose ``communicate`` is interrupted, as Ctrl-C would."""

    pid = 4242
    returncode = -9

    def __init__(self, readers: dict[str, _PipeReader] | None) -> None:
        self.stdout: object | None = object()
        self.stderr: object | None = object()
        self.seen_at_exit: tuple[object | None, object | None] | None = None
        self.kills = 0
        if readers is not None:
            setattr(self, _PIPE_STATE_ATTR, readers)

    def communicate(self, timeout: float | None = None) -> tuple[str, str]:
        raise KeyboardInterrupt

    def kill(self) -> None:
        self.kills += 1

    def wait(self, timeout: float | None = None) -> int:
        return self.returncode

    def __enter__(self) -> _InterruptedPopen:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.seen_at_exit = (self.stdout, self.stderr)


class _Job:
    def __init__(self, *, terminate_error: Exception | None = None) -> None:
        self.events: list[str] = []
        self._terminate_error = terminate_error

    def terminate(self) -> None:
        self.events.append("terminate")
        if self._terminate_error is not None:
            raise self._terminate_error

    def close(self) -> None:
        self.events.append("close")


def _live_reader(release: threading.Event) -> _PipeReader:
    thread = threading.Thread(target=release.wait, daemon=True)
    thread.start()
    return _PipeReader([], thread)


def _finished_reader() -> _PipeReader:
    thread = threading.Thread(target=lambda: None)
    thread.start()
    thread.join()
    return _PipeReader([], thread)


def _install(monkeypatch: pytest.MonkeyPatch, proc: _InterruptedPopen, job: _Job | None) -> None:
    monkeypatch.setattr(subprocess_runner.os, "name", "nt")
    monkeypatch.setattr(subprocess_runner.sys, "platform", "win32")
    monkeypatch.setattr(subprocess_runner, "_SUPPORTS_PGROUP", False)
    monkeypatch.setattr(subprocess_runner.subprocess, "Popen", lambda *_a, **_k: proc)
    monkeypatch.setattr(subprocess_runner, "_windows_creation_flags", lambda: 0)
    if job is not None:
        started = cast(Any, job)
        started.resume = lambda _proc: None
        monkeypatch.setattr(subprocess_runner, "_WindowsJob", lambda _proc: started)


def test_interrupt_abandons_a_stream_whose_reader_thread_is_alive(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    release = threading.Event()
    proc = _InterruptedPopen({"stdout": _live_reader(release), "stderr": _finished_reader()})
    job = _Job()
    _install(monkeypatch, proc, job)
    try:
        with pytest.raises(KeyboardInterrupt):
            _run_in_group(["tool"], 5, None, None)
    finally:
        release.set()

    assert proc.seen_at_exit is not None
    assert proc.seen_at_exit[0] is None, "a live reader's stdout was left for Popen.__exit__"
    assert proc.seen_at_exit[1] is not None, "a finished reader's stderr must stay closable"
    assert job.events == ["terminate", "close"]


def test_interrupt_keeps_streams_whose_readers_have_finished(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    proc = _InterruptedPopen({"stdout": _finished_reader(), "stderr": _finished_reader()})
    job = _Job()
    _install(monkeypatch, proc, job)

    with pytest.raises(KeyboardInterrupt):
        _run_in_group(["tool"], 5, None, None)

    assert proc.seen_at_exit is not None
    assert proc.seen_at_exit[0] is not None
    assert proc.seen_at_exit[1] is not None
    assert job.events == ["terminate", "close"]


def test_interrupt_without_reader_state_is_a_no_op_for_the_streams(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    proc = _InterruptedPopen(None)
    job = _Job()
    _install(monkeypatch, proc, job)

    with pytest.raises(KeyboardInterrupt):
        _run_in_group(["tool"], 5, None, None)

    assert proc.seen_at_exit is not None
    assert proc.seen_at_exit[0] is not None
    assert proc.seen_at_exit[1] is not None


def test_abandon_still_runs_when_terminating_the_job_raises(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A failing ``_terminate`` must not skip the stream release."""
    release = threading.Event()
    proc = _InterruptedPopen({"stdout": _live_reader(release), "stderr": _live_reader(release)})
    job = _Job(terminate_error=RuntimeError("job gone"))
    _install(monkeypatch, proc, job)
    monkeypatch.setattr(
        subprocess_runner,
        "_terminate",
        lambda _proc, _job=None: (_ for _ in ()).throw(RuntimeError("terminate failed")),
    )
    try:
        with pytest.raises(RuntimeError, match="terminate failed"):
            _run_in_group(["tool"], 5, None, None)
    finally:
        release.set()

    assert proc.seen_at_exit == (None, None)
    assert job.events == ["close"]


class _FakeThread:
    """Thread stand-in whose ``start`` can raise on a chosen call."""

    started: list[_FakeThread] = []
    interrupt_on_start = 2

    def __init__(self, *, target: object, args: tuple[object, ...], daemon: bool) -> None:
        self.alive = False
        self.ident: int | None = None

    def start(self) -> None:
        if len(_FakeThread.started) + 1 == _FakeThread.interrupt_on_start:
            raise KeyboardInterrupt
        _FakeThread.started.append(self)
        self.alive = True
        self.ident = id(self)

    def is_alive(self) -> bool:
        return self.alive


class _PipedProc:
    """Minimal ``Popen`` shape: two pipe streams and no reader state yet."""

    def __init__(self) -> None:
        self.stdout: object | None = object()
        self.stderr: object | None = object()


def _patch_threads(monkeypatch: pytest.MonkeyPatch, *, interrupt_on_start: int) -> None:
    _FakeThread.started = []
    _FakeThread.interrupt_on_start = interrupt_on_start
    monkeypatch.setattr(windows_pipes, "threading", SimpleNamespace(Thread=_FakeThread))


def test_reader_state_is_published_before_a_later_thread_start_is_interrupted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An interrupt on the second start must leave the first reader registered."""
    _patch_threads(monkeypatch, interrupt_on_start=2)
    proc = _PipedProc()

    with pytest.raises(KeyboardInterrupt):
        _windows_pipe_readers(cast(Any, proc))

    state = getattr(proc, _PIPE_STATE_ATTR)
    assert set(state) == {"stdout", "stderr"}
    assert state["stdout"].thread is _FakeThread.started[0]
    assert state["stdout"].thread.is_alive()
    assert not state["stderr"].thread.is_alive()


def test_cleanup_abandons_the_started_stream_after_an_interrupted_startup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_threads(monkeypatch, interrupt_on_start=2)
    proc = _PipedProc()
    stderr = proc.stderr

    with pytest.raises(KeyboardInterrupt):
        _windows_pipe_readers(cast(Any, proc))
    _abandon_live_pipe_streams(cast(Any, proc))

    assert proc.stdout is None, "a started reader's stdout was left for Popen.__exit__"
    assert proc.stderr is stderr, "an unstarted reader's stderr must stay closable"


def test_state_is_published_even_when_the_first_start_is_interrupted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_threads(monkeypatch, interrupt_on_start=1)
    proc = _PipedProc()

    with pytest.raises(KeyboardInterrupt):
        _windows_pipe_readers(cast(Any, proc))

    state = getattr(proc, _PIPE_STATE_ATTR)
    assert set(state) == {"stdout"}
    assert not state["stdout"].thread.is_alive()
    _abandon_live_pipe_streams(cast(Any, proc))
    assert proc.stdout is not None
    assert proc.stderr is not None


def test_readers_are_started_and_returned_when_startup_completes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_threads(monkeypatch, interrupt_on_start=0)
    proc = _PipedProc()

    readers = _windows_pipe_readers(cast(Any, proc))

    assert readers is getattr(proc, _PIPE_STATE_ATTR)
    assert set(readers) == {"stdout", "stderr"}
    assert len(_FakeThread.started) == 2
    assert _windows_pipe_readers(cast(Any, proc)) is readers
    assert len(_FakeThread.started) == 2


def test_abandon_drops_a_live_stream_whose_detach_fails() -> None:
    """A closed wrapper refuses ``detach``. The stream must still be dropped."""
    release = threading.Event()
    stream = io.TextIOWrapper(io.BytesIO())
    stream.close()
    with pytest.raises(ValueError, match="closed file"):
        stream.detach()
    proc = SimpleNamespace(stdout=stream, stderr=None)
    setattr(proc, _PIPE_STATE_ATTR, {"stdout": _live_reader(release)})
    try:
        _abandon_live_pipe_streams(cast(Any, proc))
    finally:
        release.set()

    assert proc.stdout is None


# Clock kept: a reader thread blocked in a real read on a real pipe is the behavior. A call that
# closes the pipe waits until that read ends, which no step count or injected clock sees, and a
# control would need a second real child. Measured 2026-12-06 over 3 runs of this test: the
# abandon call took 1.6e-05 s, 1.6e-05 s and 1.8e-05 s. The bound is bound_seconds, 10 s, more
# than 500,000 times the slowest run. A loaded runner can fail this with correct code.
def test_abandon_returns_while_another_process_still_holds_the_pipes() -> None:
    """Real pipes and real reader threads: the fakes above can never block.

    The child keeps both pipes open for longer than the bound. The readiness
    marker confirms that the child has started while the readers are live.
    """
    hold_seconds, bound_seconds = 30, 10
    child = (
        "import sys, time; sys.stdout.buffer.write(b'ready\\n'); sys.stdout.buffer.flush(); "
        f"time.sleep({hold_seconds})"
    )
    proc = subprocess.Popen(
        [sys.executable, "-c", child],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        encoding="utf-8",
        errors="replace",
    )
    # The reader threads own these once the text wrappers are abandoned.
    byte_streams = [cast(Any, proc.stdout).buffer, cast(Any, proc.stderr).buffer]
    try:
        readers = _windows_pipe_readers(proc)
        deadline = time.monotonic() + bound_seconds
        while not readers["stdout"].chunks and time.monotonic() < deadline:
            time.sleep(0.01)
        assert readers["stdout"].chunks, "the child never wrote, so no reader is known to block"

        started = time.monotonic()
        _abandon_live_pipe_streams(proc)
        elapsed = time.monotonic() - started
    finally:
        proc.kill()
        proc.wait()
    for reader in readers.values():
        reader.thread.join(bound_seconds)
    for byte_stream in byte_streams:
        byte_stream.close()

    assert elapsed < bound_seconds, (
        f"abandoning took {elapsed:.1f}s behind a blocked reader, bound {bound_seconds}s"
    )
    assert (proc.stdout, proc.stderr) == (None, None)
    assert not any(reader.thread.is_alive() for reader in readers.values())
    assert b"".join(readers["stdout"].chunks) == b"ready\n"
