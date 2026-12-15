#!/usr/bin/env python3
"""The worker side of ``pre_pr_pool``: what one worker process does around one gate.

``pre_pr_pool`` starts the workers and reads their results. This module is the
code that runs inside a worker.

One worker holds one gate's standard output and standard error, from Python
and from child processes alike, and hands both back with the result.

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
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from scripts.validation.evidence import GateResult

if TYPE_CHECKING:
    import argparse

#: Where a worker finds the gate table: ``(module name, attribute name)``.
Registry = tuple[str, str]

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
class GateRun:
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


def run_gate(registry: Registry, index: int, repo_root: Path, args: argparse.Namespace) -> GateRun:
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
    return GateRun(value, error, "".join(output), "".join(errors), seconds)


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


def start_worker(adopt: Callable[..., None] | None, state: tuple[object, ...]) -> None:
    """Worker initializer: watch the caller, then adopt the state it computed."""
    threading.Thread(target=_end_with_the_caller, name="pre-pr-caller-watch", daemon=True).start()
    if adopt is not None:
        adopt(*state)
