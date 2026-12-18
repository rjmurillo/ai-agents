"""Run pre-PR gates in worker processes and report them in sequence order.

``pre_pr.py`` ran its gates one after another on one core, so its wall clock
was the sum of the gate times and the largest part of a pre-push. The paired
measurement is ``.project-toolkit/metrics/gate-latency-w8.md``. This module
starts each gate in a worker process; the caller still reads the results in
sequence order, so the report, the summary, and the exit code match the serial
run. Which gates may overlap is the caller's decision (``pre_pr_jobs``).

No gate is dropped. A gate with no result from its worker (the worker died,
the pool refused the work, the result would not cross the process boundary)
runs in the calling process, and a note on standard error names it.
A pool timeout fails validation and stops the workers instead.

POSIX workers start with ``spawn`` so each process inherits the current
environment at launch. No worker waits for a forkserver to report its PID.
A worker imports the gate table
by name, so the caller passes where the table lives (a module name and an
attribute), never a closure.

A worker holds its gate's standard output and standard error and hands both
back with the result (``pre_pr_pool_worker``). The caller writes them at the
gate's place in the sequence, standard error first.
"""

from __future__ import annotations

import contextlib
import logging
import multiprocessing
import os
import shutil
import signal
import sys
import tempfile
import threading
import time
from collections.abc import Callable, Generator
from concurrent.futures import Future, ProcessPoolExecutor
from pathlib import Path
from typing import TYPE_CHECKING, Protocol, TypeVar, runtime_checkable

from scripts.validation.pre_pr_pool_children import stop_recorded
from scripts.validation.pre_pr_pool_worker import (
    STREAM_LIMIT,
    GateRun,
    Registry,
    WorkerArgs,
    run_gate,
    start_worker,
)

if TYPE_CHECKING:
    import argparse
    from types import FrameType
    from typing import TextIO

    from scripts.validation.evidence import GateResult

#: What ``worker_state`` returns: a function a worker can import, and its arguments.
WorkerState = tuple[Callable[..., None] | None, WorkerArgs]


_NO_STATE: WorkerState = (None, ())
logger = logging.getLogger(__name__)

# Reserve 30 s of the hook's 240 s run budget for cleanup and reporting.
POOL_SECONDS = 210.0
START_SECONDS = 30.0
_T = TypeVar("_T")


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
        note(f"Cannot read interrupted worker stderr ({type(error).__name__}).")
        return
    if label and tail:
        note(label)
    if size > STREAM_LIMIT:
        note(f"Interrupted worker stderr truncated to the last {STREAM_LIMIT} bytes.")
    sys.stderr.write(tail.decode("utf-8", errors="replace"))


class PoolTimeoutError(TimeoutError):
    """A pool deadline expired without a gate completion time."""

    def __init__(self, phase: str) -> None:
        super().__init__(f"Worker pool deadline {phase}")


class PoolDeadline:
    """One deadline for startup, result waits and shutdown."""

    def __init__(self) -> None:
        self._end = time.monotonic() + POOL_SECONDS
        self._expired = False

    @property
    def expired(self) -> bool:
        """Whether a wait has already exceeded this pool's deadline."""
        return self._expired

    @contextlib.contextmanager
    def startup(self) -> Generator[None, None, None]:
        """Interrupt submit in the caller so it unwinds the executor lock.

        A thread waiting to terminate the executor needs the same lock as
        submit. Only the main thread can install the temporary alarm. Leave
        periodic and earlier alarms alone and refuse that submission.

        Yields:
            One bounded call to the executor.

        Raises:
            RuntimeError: The caller cannot lend the startup alarm.
        """

        def interrupt(_signum: int, _frame: FrameType | None) -> None:
            self._expired = True
            message = "exceeded during startup"
            raise PoolTimeoutError(message)

        start = time.monotonic()
        limit = min(START_SECONDS, self._end - start)
        if limit <= 0:
            interrupt(0, None)
        if signal.SIGALRM in signal.pthread_sigmask(signal.SIG_BLOCK, []):
            message = "Worker startup alarm is blocked"
            raise RuntimeError(message)
        prior = signal.getsignal(signal.SIGALRM)
        remaining, interval = signal.getitimer(signal.ITIMER_REAL)
        if prior is None or interval or 0 < remaining <= limit:
            message = "Caller alarm conflicts with worker startup"
            raise RuntimeError(message)
        signal.signal(signal.SIGALRM, interrupt)
        try:
            signal.setitimer(signal.ITIMER_REAL, limit)
            yield
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
            signal.signal(signal.SIGALRM, prior)
            if remaining:
                signal.setitimer(
                    signal.ITIMER_REAL, max(1e-6, remaining - (time.monotonic() - start))
                )

    def read(self, future: Future[_T], name: str) -> _T:
        """Wait only for the remaining time, even when the runner catches failures.

        Returns:
            The completed result.

        Raises:
            PoolTimeoutError: The pool ran out of time.
        """
        # The runner records the timeout and continues in sequence order.
        # Later results may already hold diagnostics from completed gates.
        remaining = 0.0 if self._expired else max(0.0, self._end - time.monotonic())
        try:
            return future.result(timeout=remaining)
        except TimeoutError as exc:
            if self._expired:
                message = f"interrupted {name} before its result was available"
            else:
                message = f"exceeded while waiting for {name}"
            self._expired = True
            raise PoolTimeoutError(message) from exc


def note(message: str) -> None:
    """Print one ``NOTE:`` line on stderr; ``pre_pr_jobs`` prints its notes with it too."""
    print(f"NOTE: {message}", file=sys.stderr)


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
    """

    def __init__(
        self,
        future: Future[GateRun],
        inline: Callable[[], GateResult],
        name: str,
        deadline: PoolDeadline | None = None,
        stderr: Path | None = None,
    ) -> None:
        self._deadline = deadline or PoolDeadline()
        self._stderr = stderr
        self._future = future
        self._inline = inline
        self._name = name
        self.measured_seconds: float | None = None

    def __call__(self) -> GateResult:
        try:
            run = self._deadline.read(self._future, self._name)
        except Exception as lost:
            # A stalled gate must fail, never start again in the caller.
            if self._deadline.expired:
                if self._stderr is not None:
                    _stderr_tail(self._stderr)
                raise
            logger.debug("Lost worker result for %s", self._name, exc_info=True)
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
            why = f"{type(lost).__name__}: {lost}".splitlines()[0].removesuffix(": ")
            note(
                f"{self._name}: no result from its worker ({why}); "
                "running the gate in this process."
            )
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


class GatePool:
    """Start gates in worker processes; see :func:`open_gate_pool`."""

    def __init__(
        self,
        executor: ProcessPoolExecutor,
        registry: Registry,
        repo_root: Path,
        args: argparse.Namespace,
        directory: Path,
    ) -> None:
        self._executor = executor
        self._registry = registry
        self._repo_root = repo_root
        self._args = args
        self._directory = directory
        self._deadline = PoolDeadline()
        self._closed = False
        self._submitted = 0
        self._futures: list[Future[GateRun]] = []

    def _drain(self, done: Future[None]) -> None:
        try:
            self._executor.shutdown(wait=True, cancel_futures=True)
        except BaseException as error:
            logger.debug("Worker shutdown failed", exc_info=True)
            done.set_exception(error)
        else:
            done.set_result(None)

    def close(self, *, abort: bool = False) -> None:
        """Drain even jobs queued before a submission error, within the shared deadline.

        The deadline is for gates. When every submitted gate already has its
        result, or its failure, only idle workers are left: a drain that runs
        out of time then stops them and is not a pool timeout.

        Raises:
            PoolTimeoutError: A gate was still without a result at the deadline.
        """
        if self._closed:
            return
        self._closed = True
        if abort or self._deadline.expired:
            self._executor.terminate_workers()
            return
        settled = all(future.done() for future in self._futures)
        done: Future[None] = Future()

        try:
            threading.Thread(
                target=self._drain, args=(done,), name="pre-pr-drain", daemon=True
            ).start()
        except (RuntimeError, OSError) as error:
            self._executor.terminate_workers()
            note(f"--jobs: cannot start shutdown thread ({type(error).__name__}). Stopped workers.")
            return
        try:
            self._deadline.read(done, "worker shutdown")
        except PoolTimeoutError:
            self._executor.terminate_workers()
            if not settled:
                raise
        except BaseException:
            self._executor.terminate_workers()
            raise

    def submit(
        self, index: int, inline: Callable[[], GateResult], name: str = ""
    ) -> Callable[[], GateResult]:
        """Start gate ``index`` and return the callable that yields its result.

        ``inline`` runs the same gate in the calling process. It is returned
        as is when the pool refuses the work, and it is the fallback when the
        worker has no result. ``name`` is the gate's name in a note.

        The first refusal ends the pool: no later gate is offered to it. The
        executor queues a gate before it starts a worker for it, so a refused
        gate can still be in the queue of a live worker. This call therefore
        stops workers immediately if no earlier submission succeeded.
        Otherwise it waits for the executor: its live workers end the gates it
        handed to them, the refused gate included when it is one of those, and
        a gate that still waits behind them is cancelled, or never reaches a
        worker, and runs in this process.

        A refusal can also break the pool. The executor can then stop its
        workers without waiting for them. In that case, as after a worker
        that died, a gate can run here while its
        stopped worker still unwinds, for at most the worker's stop time limit.
        The caller starts in workers only gates that do not rewrite the tree
        (``pre_pr_jobs``), so the two runs read the same files.

        A startup timeout fails the run even when submission has queued work.

        Returns:
            A callable that waits for the gate or executes it locally.
        """
        if self._closed:
            return inline
        stderr = self._directory / f"{self._submitted}.stderr"
        try:
            with self._deadline.startup():
                future = self._executor.submit(
                    run_gate,
                    self._registry,
                    index,
                    self._repo_root,
                    self._args,
                    stderr,
                )
        except Exception as refused:
            if self._deadline.expired:
                raise
            logger.debug("Pool submission failed for gate %s", index, exc_info=True)
            note(
                f"--jobs: the worker pool takes no more gates ({type(refused).__name__}); "
                "the gates not yet started run in this process."
            )
            # Before the first successful submit there is nothing to drain.
            # A failed manager launch can leave a thread that cannot be joined.
            self.close(abort=self._submitted == 0)
            return inline
        self._submitted += 1
        self._futures.append(future)
        return PooledGate(future, inline, name or f"gate {index}", self._deadline, stderr)


def _computed(worker_state: Callable[[], WorkerState] | None) -> WorkerState:
    """Call ``worker_state``; when it fails, each worker computes its own state.

    Returns:
        Initializer arguments, empty if state preparation fails.
    """
    if worker_state is None:
        return _NO_STATE
    try:
        return worker_state()
    except Exception as failed:
        logger.debug("Could not prepare gate worker state", exc_info=True)
        note(
            f"--jobs: the state for the workers was not computed "
            f"({type(failed).__name__}: {failed}); each worker computes its own."
        )
        return _NO_STATE


@contextlib.contextmanager
def open_gate_pool(
    registry: Registry,
    repo_root: Path,
    args: argparse.Namespace,
    jobs: int,
    worker_state: Callable[[], WorkerState] | None = None,
) -> Generator[GatePool | None, None, None]:
    """Yield a :class:`GatePool` of ``jobs`` workers, or ``None`` to run serially.

    ``None`` when ``jobs`` is 1 or less, and, with a note, when the platform
    lacks POSIX alarms, the caller is a background thread or setup fails.

    ``worker_state`` is called just before the pool is created, so a pool that
    then cannot start has called it too. It returns an importable function and
    its arguments; every worker calls the function once before its first gate.

    On a normal exit the workers end after the gates they are running. When
    the block raises, work not yet started is cancelled and the workers get
    SIGTERM, so the raise does not wait for gates nobody will read.

    Yields:
        An active pool or None when this run must stay serial.
    """
    if jobs <= 1:
        yield None
        return
    if os.name != "posix" or threading.current_thread() is not threading.main_thread():
        note("--jobs: worker startup needs the POSIX main thread. Running serially.")
        yield None
        return
    with contextlib.ExitStack() as stack:
        try:
            context = multiprocessing.get_context("spawn")
            directory = stack.enter_context(tempfile.TemporaryDirectory(prefix="pre-pr-"))
            executor = ProcessPoolExecutor(
                max_workers=jobs,
                mp_context=context,
                initializer=start_worker,
                initargs=(*_computed(worker_state), Path(directory)),
            )
        except (ValueError, OSError, NotImplementedError) as refused:
            note(
                f"--jobs: no worker pool on this platform ({type(refused).__name__}: {refused}); "
                "running the gates one at a time."
            )
            yield None
            return
        pool = GatePool(executor, registry, repo_root, args, Path(directory))
        raised = True
        try:
            yield pool
            raised = False
        finally:
            pool.close(abort=raised)
