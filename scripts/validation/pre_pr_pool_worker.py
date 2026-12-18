"""The worker side of ``pre_pr_pool``: what one worker process does around one gate.

``pre_pr_pool`` starts the workers and reads their results. This module is the
code that runs inside a worker.

One worker holds one gate's standard output and standard error, from Python
and from child processes alike, and hands both back with the result.

How a worker stops, on SIGTERM and when the process that started the pool is
gone, is in ``pre_pr_pool_stop``.
"""

from __future__ import annotations

import contextlib
import importlib
import logging
import os
import shutil
import sys
import tempfile
import time
from multiprocessing.reduction import ForkingPickler
from operator import is_
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from scripts.validation.pre_pr_pool_debug import LOGGER
from scripts.validation.pre_pr_pool_stop import recorded_children, stop_on_sigterm

if TYPE_CHECKING:
    import argparse
    from collections.abc import Generator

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
logger = logging.getLogger(LOGGER)

STREAM_LIMIT = 64 * 1024
_STDOUT_FD = 1
_STDERR_FD = 2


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
        recorded_children(stderr.with_suffix(".children") if stderr is not None else None),
    ):
        try:
            value = gate.run(repo_root, args)
        except (Exception, SystemExit) as raised:
            logger.debug("Gate %s raised in a worker", index, exc_info=True)
            error = raised
    seconds = time.monotonic() - start
    if error is not None:
        _check_transport(error)
    return GateRun(value, error, output[0], errors[0], seconds)
