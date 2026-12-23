"""One gate that ``pre_pr_pool`` started in a worker: wait, write its output, return.

The caller reads the results in sequence order. :class:`PooledGate` is the
callable that the sequence loop calls at the gate's place. It waits for the
worker inside the pool's deadline (``pre_pr_pool_deadline``), writes the
gate's standard error and then its standard output, and returns or raises
what the gate returned or raised.

A gate with no result from its worker runs in the calling process. Before
that run the caller prints what the lost worker wrote to standard error and
stops the gate children that the worker recorded (``pre_pr_pool_children``).
A gate that is still without a result at the deadline fails: it never starts
again in the caller.
"""

from __future__ import annotations

import logging
import os
import shutil
import sys
import time
from collections import Counter
from typing import TYPE_CHECKING, Protocol, runtime_checkable

from scripts.validation.pre_pr_pool_children import stop_recorded
from scripts.validation.pre_pr_pool_deadline import PoolDeadline
from scripts.validation.pre_pr_pool_debug import LOGGER
from scripts.validation.pre_pr_pool_worker import STREAM_LIMIT

if TYPE_CHECKING:
    from collections.abc import Callable
    from concurrent.futures import Future
    from pathlib import Path
    from typing import TextIO

    from scripts.validation.evidence import GateResult
    from scripts.validation.pre_pr_pool_worker import GateRun

logger = logging.getLogger(LOGGER)


def note(message: str) -> None:
    """Print one ``NOTE:`` line on stderr; ``pre_pr_jobs`` prints its notes with it too."""
    print(f"NOTE: {message}", file=sys.stderr)


def _replay(stream: str | Path, destination: TextIO) -> None:
    """Replay a short string or stream a large result from the pool directory."""
    if isinstance(stream, str):
        destination.write(stream)
        return
    with stream.open(encoding="utf-8", errors="replace", newline="") as source:
        shutil.copyfileobj(source, destination, STREAM_LIMIT)
    stream.unlink()


def _stderr_tail(path: Path, label: str = "") -> None:
    """Snapshot the flushed tail without waiting for an unfinished writer.

    ``label`` is a note printed before a tail that is not empty.
    """
    try:
        with path.open("rb") as source:
            size = source.seek(0, os.SEEK_END)
            source.seek(max(0, size - STREAM_LIMIT))
            tail = source.read(min(size, STREAM_LIMIT))
    except FileNotFoundError:
        return  # A queued gate may never have started.
    except OSError as error:
        logger.debug("Cannot read interrupted worker stderr", exc_info=True)
        note(f"Cannot read interrupted worker stderr ({type(error).__name__}).")
        return
    if label and tail:
        note(label)
    if size > STREAM_LIMIT:
        note(f"Interrupted worker stderr truncated to the last {STREAM_LIMIT} bytes.")
    sys.stderr.write(tail.decode("utf-8", errors="replace"))


class LostResults:
    """The causes that cost gates of one pool their worker result, with a count each.

    A broken pool loses every gate it still holds, for one cause. The first
    gate of a cause gets the full note; :meth:`report` then gives the count,
    so the cause is on standard error once and not once for each gate. A
    cause is an error type with the first line of its message; :func:`_cause`
    leaves out the file that an ``OSError`` names.
    """

    def __init__(self) -> None:
        self._gates: Counter[str] = Counter()

    def first(self, cause: str) -> bool:
        """Count one gate lost to ``cause``.

        Returns:
            True for the first gate of that cause.
        """
        self._gates[cause] += 1
        return self._gates[cause] == 1

    def report(self) -> None:
        """Print one note for each cause that cost more than one gate its result."""
        for cause, gates in self._gates.items():
            if gates > 1:
                note(
                    f"--jobs: {gates} gates had no result from their worker ({cause}); "
                    "each ran in this process."
                )


def _cause(lost: BaseException, why: str) -> str:
    """Name the cause of a lost result whose note text is ``why``.

    An ``OSError`` names the file it failed on, and each gate has its own
    files. With the file in the cause, one full disk would be one cause for
    each gate.

    Returns:
        ``why`` without the file name for an ``OSError`` that names a file,
        else ``why``.
    """
    if isinstance(lost, OSError) and lost.filename is not None and lost.strerror:
        return f"{type(lost).__name__}: [Errno {lost.errno}] {lost.strerror}"
    return why


@runtime_checkable
class TimesItself(Protocol):
    """A gate callback that carries its own run time; ``None`` until it ran.

    ``pre_pr.run_validation`` records that time in place of its own clock.
    :class:`PooledGate` is the one implementation.
    """

    measured_seconds: float | None


class PooledGate:
    """A gate started in a worker; calling it waits, writes its output, and returns.

    ``measured_seconds`` is the gate's own run time: in the worker, or in this
    process when the worker had no result. It is ``None`` until the call.
    ``pre_pr.run_validation`` records it in place of its own clock, which
    would count only the wait.

    ``ran_in_caller`` is true once the gate ran in this process because its
    worker had no result. The summary JSON names those gates
    (``pre_pr_jobs.PoolUse``).

    ``count_in`` gives the gate the count of lost results that the gates of
    one pool share (``pre_pr_pool.GatePool.submit``), so only the first gate of
    a cause prints the note for it. A gate on its own counts for itself.
    """

    def __init__(
        self,
        future: Future[GateRun],
        inline: Callable[[], GateResult],
        name: str,
        deadline: PoolDeadline | None = None,
        stderr: Path | None = None,
    ) -> None:
        self._lost = LostResults()
        self._deadline = deadline or PoolDeadline()
        self._stderr = stderr
        self._future = future
        self._inline = inline
        self._name = name
        self.measured_seconds: float | None = None
        self._ran_in_caller = False

    def count_in(self, lost: LostResults) -> None:
        """Count this gate's lost result in ``lost``, the count of its pool."""
        self._lost = lost

    @property
    def ran_in_caller(self) -> bool:
        """Whether the gate ran in this process because its worker had no result."""
        return self._ran_in_caller

    def __call__(self) -> GateResult:
        try:
            run = self._deadline.read(self._future, self._name)
        except Exception as lost:
            logger.debug("No worker result for %s", self._name, exc_info=True)
            # A stalled gate must fail, never start again in the caller.
            if self._deadline.expired:
                if self._stderr is not None:
                    _stderr_tail(
                        self._stderr, f"{self._name}: standard error of the stalled worker follows."
                    )
                raise
            # A gate's own raise arrives as data in ``run.error``. A raise here
            # is the transport: the worker died, the pool was stopped, or a
            # result would not cross the process boundary. The gate has no
            # result, so it runs here: a failed pool costs time, never a gate.
            if self._stderr is not None:
                # What the first run wrote is the only record of why it was lost.
                _stderr_tail(
                    self._stderr, f"{self._name}: standard error of the lost worker follows."
                )
                # A killed worker cannot stop its gate's children. One that
                # still ran would overlap the run below, with no time limit.
                if stopped := stop_recorded(self._stderr.with_suffix(".children")):
                    note(f"{self._name}: stopped {stopped} child process(es) of the lost worker.")
            # The note gives the type and the first line of the message. Two
            # errors of one type with two messages are two causes, unless the
            # messages differ only in the file an ``OSError`` names (``_cause``).
            why = f"{type(lost).__name__}: {lost}".splitlines()[0].removesuffix(": ")
            if self._lost.first(_cause(lost, why)):
                note(
                    f"{self._name}: no result from its worker ({why}); "
                    "running the gate in this process."
                )
            self._ran_in_caller = True
            start = time.monotonic()
            try:
                return self._inline()
            finally:
                self.measured_seconds = time.monotonic() - start
        # Short stderr travels with the result. Keep the live file until
        # delivery so a timeout during result transport can still read it.
        if self._stderr is not None and isinstance(run.errors, str):
            self._stderr.unlink(missing_ok=True)
        _replay(run.errors, sys.stderr)
        _replay(run.output, sys.stdout)
        self.measured_seconds = run.seconds
        if run.error is not None:
            raise run.error
        return run.value
