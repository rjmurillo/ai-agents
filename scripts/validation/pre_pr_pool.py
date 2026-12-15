#!/usr/bin/env python3
"""Run pre-PR gates in worker processes and report them in sequence order.

``pre_pr.py`` ran its gates one after another on one core, so its wall clock
was the sum of the gate times and the largest part of a pre-push. The paired
measurement is in ``.project-toolkit/metrics/gate-latency-w8/``. The gates only
read the tree, so they can overlap. This module starts each gate in a worker
process; the caller still reads the results in sequence order, so the report,
the summary, and the exit code match the serial run.

No gate is dropped. A gate whose worker dies, or a pool that cannot start,
runs in the calling process as before.

Workers start with ``forkserver``, the choice
``scripts/validation/ordered_process_pool.py`` made for the same reason: the
caller may hold threads, and ``fork`` would copy their locks. A worker
therefore imports the gate table by name, so the caller passes where the table
lives (a module name and an attribute), never a closure.

One worker holds one gate's standard output, from Python and from child
processes alike, and hands the text back with the result. The caller prints it
at the gate's place in the sequence. Standard error is not held, in a worker
or in the serial run.

A worker ends when the process that started the pool is gone. A hook that is
killed (a lefthook timeout, a push driver that gave up) cannot shut the pool
down, and a worker with no caller would wait for work that never comes.
"""

from __future__ import annotations

import contextlib
import importlib
import multiprocessing
import os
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

_STDOUT_FD = 1
# A worker's exit status when it ends because its caller is gone.
_CALLER_GONE_EXIT = 70


@dataclass(frozen=True)
class _GateRun:
    """What one worker hands back: the gate's result, output, and run time."""

    value: GateResult = False
    error: BaseException | None = None
    output: str = ""
    seconds: float = 0.0


def _run_gate(
    registry: Registry, index: int, repo_root: Path, args: argparse.Namespace
) -> _GateRun:
    """Worker entry: run gate ``index`` of the registry and hold its standard output.

    A raise is returned as data, so the caller raises it in its own process,
    where the serial run would have raised it. That includes ``SystemExit``:
    left to end the worker, it would take the pool down with it.
    """
    module_name, attribute = registry
    gate = getattr(importlib.import_module(module_name), attribute)[index]
    value: GateResult = False
    error: BaseException | None = None
    with tempfile.TemporaryFile("w+", encoding="utf-8", errors="replace", buffering=1) as sink:
        sys.stdout.flush()
        saved = os.dup(_STDOUT_FD)
        os.dup2(sink.fileno(), _STDOUT_FD)
        start = time.monotonic()
        try:
            with contextlib.redirect_stdout(sink):
                try:
                    value = gate.run(repo_root, args)
                except (Exception, SystemExit) as raised:
                    error = raised
        finally:
            seconds = time.monotonic() - start
            sink.flush()
            os.dup2(saved, _STDOUT_FD)
            os.close(saved)
        sink.seek(0)
        return _GateRun(value=value, error=error, output=sink.read(), seconds=seconds)


def _end_with_the_caller() -> None:
    """Block until the process that started the pool is gone, then end this one.

    ``os._exit`` and not ``sys.exit``: the main thread may sit inside a gate,
    and nobody is left to read a result. A child process the gate started is
    not stopped; it ends under its own timeout.
    """
    caller = multiprocessing.parent_process()
    if caller is None:
        return
    caller.join()
    os._exit(_CALLER_GONE_EXIT)


def _start_worker(adopt: Callable[..., None] | None, state: tuple[object, ...]) -> None:
    """Worker initializer: watch the caller, then adopt the state it computed."""
    threading.Thread(target=_end_with_the_caller, name="pre-pr-caller-watch", daemon=True).start()
    if adopt is not None:
        adopt(*state)


class PooledGate:
    """A gate started in a worker; calling it waits, prints the output, and returns.

    ``measured_seconds`` is the gate's own run time in the worker. It stays
    ``None`` when the gate ran in the calling process, where the caller's
    clock around the call is already the run time.
    """

    def __init__(self, future: Future[_GateRun], inline: Callable[[], GateResult]) -> None:
        self._future = future
        self._inline = inline
        self.measured_seconds: float | None = None

    def __call__(self) -> GateResult:
        try:
            run = self._future.result()
        except Exception:
            # A gate's own raise arrives as data in ``run.error``. A raise here
            # is the transport: the worker died, the pool was shut down, or a
            # result would not cross the process boundary. The gate has no
            # result, so it runs here: a failed pool costs time, never a gate.
            return self._inline()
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

    def submit(self, index: int, inline: Callable[[], GateResult]) -> Callable[[], GateResult]:
        """Start gate ``index`` and return the callable that yields its result.

        ``inline`` runs the same gate in the calling process. It is returned
        as is when the pool refuses the work, and it is the fallback when the
        worker dies.
        """
        try:
            future = self._executor.submit(
                _run_gate, self._registry, index, self._repo_root, self._args
            )
        except (BrokenProcessPool, RuntimeError, OSError):
            return inline
        return PooledGate(future, inline)


@contextlib.contextmanager
def open_gate_pool(
    registry: Registry,
    repo_root: Path,
    args: argparse.Namespace,
    jobs: int,
    worker_state: Callable[[], tuple[Callable[..., None], tuple[object, ...]]] | None = None,
) -> Iterator[GatePool | None]:
    """Yield a :class:`GatePool` of ``jobs`` workers, or ``None`` to run serially.

    ``None`` when ``jobs`` is 1 or less, when the platform has no
    ``forkserver`` start method (Windows), and when the pool cannot be
    created. On exit, work not yet started is cancelled and the workers end.

    ``worker_state`` is called only when a pool will start. It returns an
    importable function and its arguments; every worker calls the function
    once before its first gate, to adopt state the caller already computed.
    Every worker also ends when this process is gone (``_end_with_the_caller``).
    """
    if jobs <= 1:
        yield None
        return
    try:
        context = multiprocessing.get_context("forkserver")
        adopt, state = (None, ()) if worker_state is None else worker_state()
        executor = ProcessPoolExecutor(
            max_workers=jobs, mp_context=context, initializer=_start_worker, initargs=(adopt, state)
        )
    except (ValueError, OSError):
        yield None
        return
    try:
        yield GatePool(executor, registry, repo_root, args)
    finally:
        executor.shutdown(wait=True, cancel_futures=True)
