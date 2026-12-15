#!/usr/bin/env python3
"""Run pre-PR gates in worker processes and report them in sequence order.

``pre_pr.py`` ran its gates one after another on one core, so its wall clock
was the sum of the gate times and the largest part of a pre-push. The paired
measurement is in ``.project-toolkit/metrics/gate-latency-w8/``. This module
starts each gate in a worker process; the caller still reads the results in
sequence order, so the report, the summary, and the exit code match the serial
run. Which gates may overlap is the caller's decision (``pre_pr_jobs``).

No gate is dropped. A gate with no result from its worker (the worker died,
the pool refused the work, the result would not cross the process boundary)
runs in the calling process, and a note on standard error names it.

Workers start with ``forkserver``, as ``scripts/validation/ordered_process_pool.py``
does: the caller may hold threads, and ``fork`` would copy their locks.
``spawn`` is also safe and was not measured. A worker imports the gate table
by name, so the caller passes where the table lives (a module name and an
attribute), never a closure.

One worker holds one gate's standard output and standard error, from Python
and from child processes alike, and hands both back with the result. The
caller writes them at the gate's place in the sequence, standard error first.

A worker ends when it gets SIGTERM and when the process that started the pool
is gone. A hook that is killed (a lefthook timeout, a push driver that gave
up) cannot shut the pool down, and a worker with no caller would wait for work
that never comes. A gate's child process runs in a session of its own
(``subprocess_runner._run_in_group``), so the worker stops through the gate:
the gate unwinds, stops its child, and then the worker exits.
"""

from __future__ import annotations

import contextlib
import importlib
import multiprocessing
import os
import signal
import sys
import tempfile
import threading
import time
from collections.abc import Callable, Iterator
from concurrent.futures import Future, ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from scripts.validation.evidence import GateResult

if TYPE_CHECKING:
    import argparse

#: Where a worker finds the gate table: ``(module name, attribute name)``.
Registry = tuple[str, str]
#: What ``worker_state`` returns: a function a worker can import, and its arguments.
WorkerState = tuple[Callable[..., None] | None, tuple[object, ...]]

_STDOUT_FD = 1
_STDERR_FD = 2
# A stopped worker has no result and no reader, so its exit status is only 1.
_STOPPED_EXIT = 1
# After its own SIGTERM a worker gets this long to stop the gate's child process
# (``subprocess_runner._TERM_GRACE`` is 5s) before the hard exit.
_STOP_GRACE_SECONDS = 15.0


class _WorkerStoppedError(BaseException):
    """SIGTERM arrived while a gate ran; the gate unwinds, then the worker exits.

    A ``BaseException``: a gate that catches ``Exception`` must not swallow it.
    """


@dataclass(frozen=True)
class _GateRun:
    """What one worker hands back: the gate's result, both streams, and run time."""

    value: GateResult = False
    error: BaseException | None = None
    output: str = ""
    errors: str = ""
    seconds: float = 0.0


@contextlib.contextmanager
def _held(descriptor: int, text: list[str]) -> Iterator[None]:
    """Send one standard stream to a file and append what it received to ``text``.

    Both the descriptor and the Python stream move, so a child process's
    writes are held with the gate's own.
    """
    is_stdout = descriptor == _STDOUT_FD
    redirect = contextlib.redirect_stdout if is_stdout else contextlib.redirect_stderr
    with tempfile.TemporaryFile("w+", encoding="utf-8", errors="replace", buffering=1) as sink:
        (sys.stdout if is_stdout else sys.stderr).flush()
        saved = os.dup(descriptor)
        try:
            os.dup2(sink.fileno(), descriptor)
            with redirect(sink):
                yield
        finally:
            sink.flush()
            os.dup2(saved, descriptor)
            os.close(saved)
            sink.seek(0)
            text.append(sink.read())


@contextlib.contextmanager
def _stops_on_sigterm() -> Iterator[None]:
    """In a worker, turn SIGTERM into :class:`_WorkerStoppedError` while a gate runs.

    The default action would end the worker at once and leave the gate's child
    process running in its own session. ``subprocess_runner._sigterm_raises``
    covers that with ``SystemExit``, which the pool takes for a gate's own exit
    and survives; a worker that survives SIGTERM blocks the pool's shutdown.

    Outside a worker's main thread nothing changes: a test that calls
    ``_run_gate`` in its own process keeps its handlers.
    """
    in_worker = multiprocessing.parent_process() is not None
    if not in_worker or threading.current_thread() is not threading.main_thread():
        yield
        return

    def stop(_signum: int, _frame: object) -> None:
        # A second SIGTERM must not cut the unwinding short.
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        raise _WorkerStoppedError

    previous = signal.signal(signal.SIGTERM, stop)
    try:
        yield
    finally:
        signal.signal(signal.SIGTERM, previous)


def _run_gate(
    registry: Registry, index: int, repo_root: Path, args: argparse.Namespace
) -> _GateRun:
    """Worker entry: run gate ``index`` of the registry and hold both its streams.

    A raise is returned as data, so the caller raises it in its own process,
    where the serial run would have raised it, after the gate's output. That
    includes ``SystemExit``.
    """
    module_name, attribute = registry
    gate = getattr(importlib.import_module(module_name), attribute)[index]
    value: GateResult = False
    error: BaseException | None = None
    output: list[str] = []
    errors: list[str] = []
    start = time.monotonic()
    try:
        with (
            _stops_on_sigterm(),
            _held(_STDOUT_FD, output),
            _held(_STDERR_FD, errors),
        ):
            try:
                value = gate.run(repo_root, args)
            except (Exception, SystemExit) as raised:
                error = raised
    except _WorkerStoppedError:
        os._exit(_STOPPED_EXIT)
    seconds = time.monotonic() - start
    return _GateRun(value, error, "".join(output), "".join(errors), seconds)


def _end_with_the_caller() -> None:
    """Block until the process that started the pool is gone, then end this one.

    SIGTERM first: an idle worker dies at once, and a worker inside a gate
    unwinds so the gate stops its child process. The hard exit is the backstop
    for a gate that does not unwind in time.
    """
    caller = multiprocessing.parent_process()
    if caller is None:
        return
    caller.join()
    with contextlib.suppress(OSError):
        os.kill(os.getpid(), signal.SIGTERM)
    time.sleep(_STOP_GRACE_SECONDS)
    os._exit(_STOPPED_EXIT)


def _start_worker(adopt: Callable[..., None] | None, state: tuple[object, ...]) -> None:
    """Worker initializer: watch the caller, then adopt the state it computed."""
    threading.Thread(target=_end_with_the_caller, name="pre-pr-caller-watch", daemon=True).start()
    if adopt is not None:
        adopt(*state)


def _note(message: str) -> None:
    print(f"NOTE: {message}", file=sys.stderr)


class PooledGate:
    """A gate started in a worker; calling it waits, writes its output, and returns.

    ``measured_seconds`` is the gate's own run time: in the worker, or in this
    process when the worker had no result. It is ``None`` until the call.
    ``pre_pr.run_validation`` records it in place of its own clock, which
    would count only the wait.
    """

    def __init__(
        self, future: Future[_GateRun], inline: Callable[[], GateResult], name: str
    ) -> None:
        self._future = future
        self._inline = inline
        self._name = name
        self.measured_seconds: float | None = None

    def __call__(self) -> GateResult:
        try:
            run = self._future.result()
        except Exception as lost:
            # A gate's own raise arrives as data in ``run.error``. A raise here
            # is the transport: the worker died, the pool was stopped, or a
            # result would not cross the process boundary. The gate has no
            # result, so it runs here: a failed pool costs time, never a gate.
            _note(
                f"{self._name}: no result from its worker ({type(lost).__name__}); "
                "running the gate in this process."
            )
            start = time.monotonic()
            try:
                return self._inline()
            finally:
                self.measured_seconds = time.monotonic() - start
        sys.stderr.write(run.errors)
        sys.stdout.write(run.output)
        self.measured_seconds = run.seconds
        if run.error is not None:
            raise run.error
        return run.value


class GatePool:
    """Start gates in worker processes; see :func:`open_gate_pool`."""

    def __init__(
        self,
        executor: ProcessPoolExecutor,
        registry: Registry,
        repo_root: Path,
        args: argparse.Namespace,
    ) -> None:
        self._executor = executor
        self._registry = registry
        self._repo_root = repo_root
        self._args = args
        self._refused = False

    def submit(
        self, index: int, inline: Callable[[], GateResult], name: str = ""
    ) -> Callable[[], GateResult]:
        """Start gate ``index`` and return the callable that yields its result.

        ``inline`` runs the same gate in the calling process. It is returned
        as is when the pool refuses the work, and it is the fallback when the
        worker has no result. ``name`` is the gate's name in a note.
        """
        try:
            future = self._executor.submit(
                _run_gate, self._registry, index, self._repo_root, self._args
            )
        except (BrokenProcessPool, RuntimeError, OSError) as refused:
            if not self._refused:
                self._refused = True
                _note(
                    f"--jobs: the worker pool takes no more gates ({type(refused).__name__}); "
                    "the gates not yet started run in this process."
                )
            return inline
        return PooledGate(future, inline, name or f"gate {index}")


def _computed(worker_state: Callable[[], WorkerState] | None) -> WorkerState:
    """Call ``worker_state``; when it fails, each worker computes its own state."""
    if worker_state is None:
        return None, ()
    try:
        return worker_state()
    except Exception as failed:
        _note(
            f"--jobs: the state for the workers was not computed "
            f"({type(failed).__name__}: {failed}); each worker computes its own."
        )
        return None, ()


@contextlib.contextmanager
def open_gate_pool(
    registry: Registry,
    repo_root: Path,
    args: argparse.Namespace,
    jobs: int,
    worker_state: Callable[[], WorkerState] | None = None,
) -> Iterator[GatePool | None]:
    """Yield a :class:`GatePool` of ``jobs`` workers, or ``None`` to run serially.

    ``None`` when ``jobs`` is 1 or less, and, with a note, when the platform
    has no ``forkserver`` start method (Windows) or the pool cannot be created.

    ``worker_state`` is called only when a pool will start. It returns an
    importable function and its arguments; every worker calls the function
    once before its first gate, to adopt state the caller already computed.

    On a normal exit the workers end after the gates they are running. When
    the block raises, work not yet started is cancelled and the workers get
    SIGTERM, so the raise does not wait for gates nobody will read.
    """
    if jobs <= 1:
        yield None
        return
    try:
        context = multiprocessing.get_context("forkserver")
        executor = ProcessPoolExecutor(
            max_workers=jobs,
            mp_context=context,
            initializer=_start_worker,
            initargs=_computed(worker_state),
        )
    except (ValueError, OSError) as refused:
        _note(
            f"--jobs: no worker pool on this platform ({type(refused).__name__}: {refused}); "
            "running the gates one at a time."
        )
        yield None
        return
    raised = True
    try:
        yield GatePool(executor, registry, repo_root, args)
        raised = False
    finally:
        if raised:
            executor.terminate_workers()
        else:
            executor.shutdown(wait=True, cancel_futures=True)
