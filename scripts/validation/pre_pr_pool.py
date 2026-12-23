"""Run pre-PR gates in worker processes and report them in sequence order.

``pre_pr.py`` ran its gates one after another on one core, so its wall clock
was the sum of the gate times and the largest part of a pre-push. The paired
measurement is ``.project-toolkit/metrics/gate-latency-w8.md``. This module
starts each gate in a worker process; the caller still reads the results in
sequence order, so the report, the summary, and the exit code match the serial
run. Which gates may overlap is the caller's decision (``pre_pr_jobs``).

No gate is dropped. A gate with no result from its worker (the worker died,
the pool refused the work, the result would not cross the process boundary)
runs in the calling process. Standard error gets one note for each cause.
A pool timeout fails validation and stops the workers instead.

POSIX workers start with ``spawn`` so each process inherits the current
environment at launch. No worker waits for a forkserver to report its PID.
A worker imports the gate table by name, so the caller passes where the table
lives (a module name and an attribute), never a closure.

A worker holds its gate's standard output and standard error and hands both
back with the result (``pre_pr_pool_worker``). The caller writes them at the
gate's place in the sequence, standard error first.

``pre_pr_pool_deadline`` holds the one time limit of a run.
``pre_pr_pooled_gate`` reads one gate's result at its place in the sequence.
``pre_pr_pool_debug`` prints the debug records of these modules on request.
"""

from __future__ import annotations

import contextlib
import logging
import multiprocessing
import os
import shutil
import tempfile
import threading
import time
from collections.abc import Callable, Generator
from concurrent.futures import Future, ProcessPoolExecutor
from pathlib import Path
from typing import TYPE_CHECKING

from scripts.validation.pre_pr_pool_children import can_track
from scripts.validation.pre_pr_pool_deadline import PoolDeadline, PoolTimeoutError
from scripts.validation.pre_pr_pool_debug import LOGGER, show_debug_records
from scripts.validation.pre_pr_pool_stop import start_worker
from scripts.validation.pre_pr_pool_worker import WorkerArgs, run_gate
from scripts.validation.pre_pr_pooled_gate import LostResults, PooledGate, note

if TYPE_CHECKING:
    import argparse

    from scripts.validation.evidence import GateResult
    from scripts.validation.pre_pr_pool_worker import GateRun, Registry

#: What ``worker_state`` returns: a function a worker can import, and its arguments.
WorkerState = tuple[Callable[..., None] | None, WorkerArgs]

_NO_STATE: WorkerState = (None, ())
logger = logging.getLogger(LOGGER)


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
        self.lost = LostResults()

    def count_from(self, began: float) -> None:
        """Count the deadline from ``began``: the caller's work before this pool is in it."""
        self._deadline.count_from(began)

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
        result, or its failure, only workers with no gate are left: a drain
        that runs out of time then stops them and is not a pool timeout. The
        stop is the removal of the pool's directory, so it does not wait.

        Raises:
            PoolTimeoutError: A gate was still without a result at the deadline.
        """
        if self._closed:
            return
        self._closed = True
        # The manager thread of an executor that is broken, or was asked to
        # shut down, can hold the executor's lock until every worker ends, and
        # ``terminate_workers`` waits for that lock. So the pool's directory
        # goes first: it needs no lock, and each worker's watch thread then
        # ends its process (``pre_pr_pool_stop.watch_caller``).
        if abort or self._deadline.expired:
            shutil.rmtree(self._directory, ignore_errors=True)
            self._executor.terminate_workers()
            return
        settled = all(future.done() for future in self._futures)
        done: Future[None] = Future()
        try:
            threading.Thread(
                target=self._drain, args=(done,), name="pre-pr-drain", daemon=True
            ).start()
        except (RuntimeError, OSError) as error:
            logger.debug("Cannot start the shutdown thread", exc_info=True)
            self._executor.terminate_workers()  # Not the directory: a gate may read it yet.
            note(f"--jobs: cannot start shutdown thread ({type(error).__name__}). Stopped workers.")
            return
        began = time.monotonic()
        try:
            self._deadline.read(done, "worker shutdown")
        except PoolTimeoutError:
            shutil.rmtree(self._directory, ignore_errors=True)
            if not settled:
                self._executor.terminate_workers()
                raise
            logger.debug("Workers with no gate left did not end in time", exc_info=True)
            waited = time.monotonic() - began
            note(f"--jobs: stopped workers that had no gate left after a wait of {waited:.0f} s.")
        except BaseException:
            shutil.rmtree(self._directory, ignore_errors=True)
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
        gate = PooledGate(future, inline, name or f"gate {index}", self._deadline, stderr)
        gate.count_in(self.lost)
        return gate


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
            f"({type(failed).__name__}: {failed}); each worker computes its own, "
            "and its fetches take no fetch lock."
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

    ``None`` when ``jobs`` is 1 or less, and, with a note, on a platform with no
    POSIX alarms or no ``/proc`` child list, in a background thread, or when setup fails.

    ``worker_state`` is called just before the pool is created, so a pool that
    then cannot start has called it too. It returns an importable function and
    its arguments; every worker calls the function once before its first gate.
    The time it takes counts against the pool deadline.

    On a normal exit the workers end after the gates they are running. When the block raises, the
    workers get SIGTERM and work not yet started is cancelled, or ends broken with the pool if the
    executor had queued it for a worker, so the raise does not wait for gates nobody will read.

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
    if not can_track():
        note("--jobs: /proc lists no child processes, so none could be stopped. Running serially.")
        yield None
        return
    show_debug_records()
    with contextlib.ExitStack() as stack:
        began = time.monotonic()
        try:
            context = multiprocessing.get_context("spawn")
            # A worker that was stopped at the deadline can still write here
            # while the directory is removed. A failed removal must not raise
            # in place of the run's summary; the leftover is in the temp root.
            directory = stack.enter_context(
                tempfile.TemporaryDirectory(prefix="pre-pr-", ignore_cleanup_errors=True)
            )
            executor = ProcessPoolExecutor(
                max_workers=jobs,
                mp_context=context,
                initializer=start_worker,
                initargs=(*_computed(worker_state), Path(directory)),
            )
        except (ValueError, OSError, NotImplementedError) as refused:
            logger.debug("No worker pool on this platform", exc_info=True)
            note(
                f"--jobs: no worker pool on this platform ({type(refused).__name__}: {refused}); "
                "running the gates one at a time."
            )
            yield None
            return
        pool = GatePool(executor, registry, repo_root, args, Path(directory))
        pool.count_from(began)
        stack.callback(pool.lost.report)  # The counts print when ``close`` raises too.
        raised = True
        try:
            yield pool
            raised = False
        finally:
            pool.close(abort=raised)
