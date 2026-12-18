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
the gate unwinds, stops its child, and then the worker exits. A gate that
waits on threads does not unwind until they end, so the stop has a time limit.
At the limit the worker kills the children it still has and exits.
"""

from __future__ import annotations

import contextlib
import importlib
import logging
import multiprocessing
import os
import shutil
import signal
import sys
import tempfile
import threading
import time
from multiprocessing.reduction import ForkingPickler
from operator import is_
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from scripts.validation import pre_pr_pool_children

if TYPE_CHECKING:
    import argparse
    from collections.abc import Callable, Generator
    from types import FrameType

    from scripts.validation.evidence import GateResult

#: Where a worker finds the gate table: ``(module name, attribute name)``.
Registry = tuple[str, str]
WorkerArgs = tuple[
    str
    | Path
    | dict[tuple[str, str, str], str | None]
    | frozenset[str]
    | frozenset[tuple[str, str, str]],
    ...,
]
logger = logging.getLogger(__name__)

STREAM_LIMIT = 64 * 1024
_STDOUT_FD = 1
_STDERR_FD = 2
# A stopped worker has no result and no reader, so its exit status is only 1.
_STOPPED_EXIT = 1
# A stopping worker gets this long to unwind its gate, which stops the gate's
# child process (``subprocess_runner._TERM_GRACE`` is 5s), before the hard exit.
STOP_GRACE_SECONDS = 10.0
# How often the watch thread looks for a stop that SIGTERM began.
_WATCH_SECONDS = 0.2


class _Stop:
    """Whether SIGTERM began a stop; the handler sets it and the watch thread reads it."""

    requested = False


_stop = _Stop()


class _Children:
    """Where the watch thread records the children of the gate that runs now."""

    path: Path | None = None
    known: set[int]


_children = _Children()


class _WorkerStoppedError(BaseException):
    """SIGTERM arrived while a gate ran; the gate unwinds, then the worker exits.

    A ``BaseException``: a gate that catches ``Exception`` must not swallow it.
    """

    def __init__(self) -> None:
        super().__init__("The gate worker received SIGTERM")


class GateRun(NamedTuple):
    """What one worker hands back: the gate's result, both streams, and run time."""

    value: GateResult = False
    error: BaseException | None = None
    output: str | Path = ""
    errors: str | Path = ""
    seconds: float = 0.0


@contextlib.contextmanager
def _held(
    descriptor: int, text: list[str | Path], directory: Path | None, live: Path | None = None
) -> Generator[None, None, None]:
    """Send one standard stream to a file and append what it received to ``text``.

    Both the descriptor and the Python stream move, so a child process's
    writes are held with the gate's own.

    Raises:
        BufferError: A direct caller supplied no directory for a large result.
    """
    is_stdout = descriptor == _STDOUT_FD
    redirect = contextlib.redirect_stdout if is_stdout else contextlib.redirect_stderr
    # ``newline=""``: a gate's carriage returns come back as the gate wrote them.
    with (
        live.open("x+", encoding="utf-8", errors="replace", buffering=1, newline="")
        if live is not None
        else tempfile.TemporaryFile(
            "w+", encoding="utf-8", errors="replace", buffering=1, newline=""
        )
    ) as sink:
        (sys.stdout if is_stdout else sys.stderr).flush()
        saved = os.dup(descriptor)
        try:
            os.dup2(sink.fileno(), descriptor)
            with redirect(sink):
                yield
        finally:
            try:
                try:
                    sink.flush()
                finally:
                    os.dup2(saved, descriptor)
            finally:
                os.close(saved)
        sink.seek(0)
        prefix = sink.read(STREAM_LIMIT + 1)
        if len(prefix) <= STREAM_LIMIT:
            text.append(prefix)
        elif live is not None:
            text.append(live)
        else:
            if directory is None:
                message = "Large gate output requires a pool spill directory"
                raise BufferError(message)
            with tempfile.NamedTemporaryFile(
                "w", dir=directory, encoding="utf-8", newline="", delete=False
            ) as spill:
                spill.write(prefix)
                shutil.copyfileobj(sink, spill, STREAM_LIMIT)
                text.append(Path(spill.name))


def child_pids() -> list[int]:
    """The pids of this process's children; none where ``/proc`` does not list them.

    Returns:
        Child process IDs reported for all threads of this worker.
    """
    found: list[int] = []
    with contextlib.suppress(OSError):
        for task in Path(f"/proc/{os.getpid()}/task").iterdir():
            # A thread can exit between listing its directory and reading it.
            with contextlib.suppress(OSError, ValueError):
                children = (task / "children").read_text(encoding="utf-8")
                found.extend(int(pid) for pid in children.split())
    return found


def _exit_now() -> None:
    """End this worker at once; first kill the gate children it still has.

    After a gate that unwound there are none. A gate that started children
    from threads still has them, and nothing else would stop them: each runs in
    a session of its own, and the worker that held their timeout is gone.
    """
    for child in child_pids():
        with contextlib.suppress(OSError):
            if os.getpgid(child) == child:
                os.killpg(child, signal.SIGKILL)
            else:
                os.kill(child, signal.SIGKILL)
    os._exit(_STOPPED_EXIT)


@contextlib.contextmanager
def stop_on_sigterm() -> Generator[None, None, None]:
    """In a worker, turn SIGTERM into :class:`_WorkerStoppedError` while a gate runs.

    The default action would end the worker at once and leave the gate's child
    process running in its own session. ``subprocess_runner._sigterm_raises``
    covers that with ``SystemExit``, which the pool takes for a gate's own exit
    and survives; a worker that survives SIGTERM blocks the pool's shutdown.

    Outside a worker's main thread nothing changes: a test that calls
    ``run_gate`` in its own process keeps its handlers.
    """
    in_worker = multiprocessing.parent_process() is not None
    if not in_worker or threading.current_thread() is not threading.main_thread():
        yield
        return

    def stop(_signum: int, _frame: FrameType | None) -> None:
        # A second SIGTERM must not cut the unwinding short.
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        # The watch thread reads this and starts the clock on the hard exit. A
        # handler must not start a thread: the gate may hold a threading lock.
        _stop.requested = True
        raise _WorkerStoppedError

    previous = signal.signal(signal.SIGTERM, stop)
    try:
        yield
    except _WorkerStoppedError:
        _exit_now()
    finally:
        signal.signal(signal.SIGTERM, previous)


def _same_error(error: BaseException) -> bool:
    # Process pools on Python 3.14 use protocol 5.
    reduced = error.__reduce_ex__(5)
    if isinstance(reduced, str):
        return False
    build, arguments, *rest = reduced
    rebuilt = build(*arguments)
    if rest and rest[0]:
        rebuilt.__setstate__(rest[0])
    return is_(type(rebuilt), type(error)) and str(rebuilt) == str(error)


def _check_transport(error: BaseException) -> None:
    """Reject exceptions that the caller cannot reconstruct faithfully.

    The caller rebuilds an exception from its pickle: it calls what
    ``__reduce_ex__`` names and then sets the state. A class whose ``__init__``
    takes other arguments than its ``args`` fails there, which would break the
    pool for every gate, and one that rewrites its message arrives with a
    different message. This does the same rebuild here, with no unpickling,
    and compares.

    Raises:
        RuntimeError: The exception cannot be sent without changing its type or text.
    """
    message = f"{type(error).__name__} does not cross the process boundary"
    try:
        ForkingPickler.dumps(error)
        matches = _same_error(error)
    except Exception as cause:
        raise RuntimeError(message) from cause
    if not matches:
        raise RuntimeError(message)


def run_gate(
    registry: Registry,
    index: int,
    repo_root: Path,
    args: argparse.Namespace,
    stderr: Path | None = None,
) -> GateRun:
    """Worker entry: run gate ``index`` of the registry and hold both its streams.

    A raise is returned as data, so the caller raises it in its own process,
    where the serial run would have raised it, after the gate's output. That
    includes ``SystemExit``. A raise that would not arrive as it was raised
    becomes a failure of this call, so the caller runs the gate itself.
    The pool supplies a unique stderr path before launch. A direct caller
    without a path can only receive short streams in memory.

    Returns:
        The gate outcome or exception with captured output and elapsed time.
    """
    directory = stderr.parent if stderr is not None else None
    module_name, attribute = registry
    gate = getattr(importlib.import_module(module_name), attribute)[index]
    value: GateResult = False
    error: BaseException | None = None
    output: list[str | Path] = []
    errors: list[str | Path] = []
    start = time.monotonic()
    with (
        stop_on_sigterm(),
        _held(_STDOUT_FD, output, directory),
        _held(_STDERR_FD, errors, directory, stderr),
    ):
        _children.known = set()
        _children.path = stderr.with_suffix(".children") if stderr is not None else None
        try:
            value = gate.run(repo_root, args)
        except (Exception, SystemExit) as raised:
            logger.debug("Gate %s raised in a worker", index, exc_info=True)
            error = raised
        finally:
            _children.path = None
    seconds = time.monotonic() - start
    if error is not None:
        _check_transport(error)
    return GateRun(value, error, output[0], errors[0], seconds)


def watch_caller(directory: Path | None = None) -> None:
    """Block until the caller is gone or a stop began; then end this process.

    When the caller is gone: SIGTERM first, sent to the main thread so that it
    interrupts the call the gate waits in. An idle worker dies at once, and a
    worker inside a gate unwinds so the gate stops its child process. In both
    cases the hard exit is the backstop for a gate that does not unwind in time.
    """
    caller = multiprocessing.parent_process()
    if caller is None:
        return
    while caller.is_alive() and not _stop.requested:
        # Pool teardown removes its private directory. This also starts
        # the hard exit timer if a gate has blocked or ignored SIGTERM.
        if directory is not None and not directory.exists():
            break
        # The caller stops these children when this worker dies with no result.
        if (record := _children.path) is not None:
            pre_pr_pool_children.record(record, _children.known, child_pids())
        caller.join(_WATCH_SECONDS)
    if directory is not None and not caller.is_alive():
        # A caller that was killed cannot remove the pool's directory, and its
        # files have no reader now. Each worker tries; the first one wins.
        shutil.rmtree(directory, ignore_errors=True)
    main_thread = threading.main_thread().ident
    if not _stop.requested and main_thread is not None:
        with contextlib.suppress(OSError):
            signal.pthread_kill(main_thread, signal.SIGTERM)
    time.sleep(STOP_GRACE_SECONDS)
    _exit_now()


def start_worker(
    adopt: Callable[..., None] | None, state: WorkerArgs, directory: Path | None = None
) -> None:
    """Start the caller watch and adopt cached state in the fresh process."""
    os.environ["SKIP_AUTOFIX"] = "1"
    if multiprocessing.parent_process() is not None:
        signal.signal(signal.SIGTERM, signal.SIG_DFL)
        signal.pthread_sigmask(signal.SIG_UNBLOCK, {signal.SIGTERM})
    threading.Thread(
        target=watch_caller, args=(directory,), name="pre-pr-caller-watch", daemon=True
    ).start()
    if adopt is not None:
        adopt(*state)
