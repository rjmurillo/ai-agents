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

Workers start with ``forkserver``, as ``scripts/validation/ordered_process_pool.py``
does: the caller may hold threads, and ``fork`` would copy their locks.
``spawn`` is also safe and was not measured. A worker imports the gate table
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
import sys
import time
from collections.abc import Callable, Generator
from concurrent.futures import Future, ProcessPoolExecutor
from typing import TYPE_CHECKING, Protocol, runtime_checkable

from scripts.validation.pre_pr_pool_worker import (
    GateRun,
    Registry,
    WorkerArgs,
    run_gate,
    start_worker,
)

if TYPE_CHECKING:
    import argparse
    from pathlib import Path

    from scripts.validation.evidence import GateResult

#: What ``worker_state`` returns: a function a worker can import, and its arguments.
WorkerState = tuple[Callable[..., None] | None, WorkerArgs]


_NO_STATE: WorkerState = (None, ())
logger = logging.getLogger(__name__)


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
        self, future: Future[GateRun], inline: Callable[[], GateResult], name: str
    ) -> None:
        self._future = future
        self._inline = inline
        self._name = name
        self.measured_seconds: float | None = None

    def __call__(self) -> GateResult:
        try:
            run = self._future.result()
        except Exception as lost:
            logger.debug("Lost worker result for %s", self._name, exc_info=True)
            # A gate's own raise arrives as data in ``run.error``. A raise here
            # is the transport: the worker died, the pool was stopped, or a
            # result would not cross the process boundary. The gate has no
            # result, so it runs here: a failed pool costs time, never a gate.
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

        The first refusal ends the pool: no later gate is offered to it. The
        executor queues a gate before it starts a worker for it, so a refused
        gate can still be in the queue of a live worker. This call therefore
        waits for the executor: its live workers end the gates that it already
        handed to them, the refused gate included when it is one of those, and
        a gate that still waits behind them is cancelled, or never reaches a
        worker, and runs in this process.

        A refusal can also break the pool: a forkserver that cannot fork ends,
        and the executor then stops its workers and does not wait for them. In
        that case, as after a worker that died, a gate can run here while its
        stopped worker still unwinds, for at most the worker's stop time limit.
        The caller starts in workers only gates that do not rewrite the tree
        (``pre_pr_jobs``), so the two runs read the same files.

        Returns:
            A callable that waits for the gate or executes it locally.
        """
        if self._refused:
            return inline
        try:
            future = self._executor.submit(
                run_gate, self._registry, index, self._repo_root, self._args
            )
        except Exception as refused:
            logger.debug("Pool submission failed for gate %s", index, exc_info=True)
            # Not a list of types: a forkserver that cannot fork answers with
            # ``EOFError``, and no list of what a start method raises is given.
            self._refused = True
            note(
                f"--jobs: the worker pool takes no more gates ({type(refused).__name__}); "
                "the gates not yet started run in this process."
            )
            self._executor.shutdown(wait=True, cancel_futures=True)
            return inline
        return PooledGate(future, inline, name or f"gate {index}")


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
    has no ``forkserver`` start method (Windows) or the pool cannot be created.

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
    try:
        context = multiprocessing.get_context("forkserver")
        executor = ProcessPoolExecutor(
            max_workers=jobs,
            mp_context=context,
            initializer=start_worker,
            initargs=_computed(worker_state),
        )
    except (ValueError, OSError) as refused:
        note(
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
