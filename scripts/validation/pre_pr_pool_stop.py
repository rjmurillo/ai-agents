"""How one worker process of ``pre_pr_pool`` watches its caller and stops.

A worker ends when it gets SIGTERM, when the process that started the pool is gone, and
when the pool's directory is gone, which is how the caller stops a worker without the
executor. A hook that is killed (a lefthook timeout, a push driver that gave up) cannot
shut the pool down, and a worker with no caller would wait for work that never comes. A
gate's child process runs in a session of its own (``subprocess_runner._run_in_group``),
so the worker stops through the gate: the gate unwinds, stops its child, and then the
worker exits. A gate that waits on threads does not unwind until they end, so the stop
has a time limit. At the limit the worker kills the children it still has and exits.

While a gate runs, the watch thread also records the gate's children, so the caller can
stop them after a worker that the kernel killed (``pre_pr_pool_children``).

The caller's side of that stop is here too: ``pool_directory`` makes the directory, and
``remove_directory`` takes its name away.
"""

from __future__ import annotations

import contextlib
import logging
import multiprocessing
import os
import shutil
import signal
import tempfile
import threading
import time
from pathlib import Path
from typing import TYPE_CHECKING

from scripts.validation import pre_pr_pool_children
from scripts.validation.pre_pr_pool_debug import LOGGER, show_debug_records

if TYPE_CHECKING:
    from collections.abc import Callable, Generator
    from types import FrameType

    from scripts.validation.pre_pr_pool_worker import WorkerArgs

logger = logging.getLogger(LOGGER)

# A stopped worker has no result and no reader, so its exit status is only 1.
_STOPPED_EXIT = 1
# A stopping worker gets this long to unwind its gate, which stops the gate's
# child process inside ``subprocess_runner._TERM_GRACE``, before the hard exit.
# ``tests/validation/test_pre_pr_pool_grace.py`` checks that this limit is the
# longer of the two.
STOP_GRACE_SECONDS = 10.0
# How often the watch thread looks for a stop that SIGTERM began.
_WATCH_SECONDS = 0.2
_GONE = ".gone"  # ``remove_directory`` adds this to the name of the pool's directory.
#: pytest takes the root of its temp directories from this variable.
PYTEST_ROOT_ENV = "PYTEST_DEBUG_TEMPROOT"


class _Stop:
    """Whether SIGTERM began a stop; the handler sets it and the watch thread reads it.

    ``renamed``: the name ``remove_directory`` gives the pool's directory, and the owner's user id.
    """

    requested = False
    renamed: tuple[Path, int] | None = None


_stop = _Stop()


class _Children:
    """The child record of the gate that runs now: its path, and the pids already in it.

    One pair, replaced in one assignment. The watch thread reads it at the start of a pass
    and writes only while it is still the same pair (``record_gate_children``).
    """

    current: tuple[Path, set[int]] | None = None


_children = _Children()


class _WorkerStoppedError(BaseException):
    """SIGTERM arrived while a gate ran; the gate unwinds, then the worker exits.

    A ``BaseException``: a gate that catches ``Exception`` must not swallow it.
    """

    def __init__(self) -> None:
        super().__init__("The gate worker received SIGTERM")


def child_pids() -> list[int]:
    """The pids of this process's children; none where ``/proc`` does not list them.

    Returns:
        Child process IDs reported for all threads of this worker.
    """
    found: list[int] = []
    with contextlib.suppress(OSError):
        for task in pre_pr_pool_children.task_dir(os.getpid()).iterdir():
            # A thread can exit between listing its directory and reading it.
            with contextlib.suppress(OSError, ValueError):
                children = (task / pre_pr_pool_children.CHILDREN).read_text(encoding="utf-8")
                found.extend(int(pid) for pid in children.split())
    return found


def _exit_now() -> None:
    """End this worker at once: kill the gate children it still has, remove the renamed tree.

    After a gate that unwound there are none. A gate that started children from threads
    still has them, and nothing else would stop them: each runs in a session of its own,
    and the worker that held their timeout is gone.
    """
    for child in child_pids():
        pre_pr_pool_children.signal_child(child, signal.SIGKILL)
    if _stop.renamed is not None:
        # This worker's gate could write after the caller removed the renamed
        # tree, and nothing reads that tree. A write after this removal stays.
        _remove_renamed(*_stop.renamed)
    os._exit(_STOPPED_EXIT)


@contextlib.contextmanager
def stop_on_sigterm() -> Generator[None, None, None]:
    """In a worker, turn SIGTERM into :class:`_WorkerStoppedError` while a gate runs.

    The default action would end the worker at once and leave the gate's child process
    running in its own session. ``subprocess_runner._sigterm_raises`` covers that with
    ``SystemExit``, which the pool takes for a gate's own exit and survives; a worker that
    survives SIGTERM blocks the pool's shutdown.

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


@contextlib.contextmanager
def recorded_children(record: Path | None) -> Generator[None, None, None]:
    """While the block runs a gate, let the watch thread record its children in ``record``.

    ``None`` records nothing: a direct caller of ``run_gate`` has no pool directory.
    """
    if record is not None:
        _children.current = (record, set())
    try:
        yield
    finally:
        _children.current = None


def record_gate_children() -> None:
    """One pass of the watch thread: record the new children of the gate that runs now.

    The caller stops the recorded children when this worker dies with no result.

    The gate can change while this pass lists the children. A child that the next gate
    started is then in the list, and it must not go into the record of the gate before it.
    So the pass writes only when the pair it read is still the current one: no gate started
    after the list was taken. A pass that writes nothing loses nothing: the next one lists again.
    """
    if (current := _children.current) is None:
        return
    pids = child_pids()
    if _children.current is current:
        pre_pr_pool_children.record(*current, pids)


def remove_directory(directory: Path) -> None:
    """Remove the pool's directory so that each watch thread reads its end at once.

    A worker can write into the directory while its tree is removed, and the removal then
    leaves the directory in place. The rename is one step, so the name is gone even then.
    The removal of the renamed tree is best effort.
    """
    gone = directory.with_name(directory.name + _GONE)
    try:
        directory.rename(gone)
    except FileNotFoundError:
        gone = directory  # Absent already, so no watch thread reads it.
    except OSError:
        logger.debug("Cannot rename the pool directory; removing it in place", exc_info=True)
        gone = directory
    shutil.rmtree(gone, ignore_errors=True)


def _remove_renamed(renamed: Path, owner: int) -> None:
    """Remove the renamed tree, best effort, unless another user made that name first."""
    with contextlib.suppress(OSError):
        if renamed.lstat().st_uid == owner:
            shutil.rmtree(renamed, ignore_errors=True)


@contextlib.contextmanager
def pool_directory() -> Generator[str]:
    """Make the pool's directory; remove it, under both of its names, at the end.

    A worker that still writes can leave a part of the tree that ``remove_directory``
    renamed, and the temporary directory's own removal knows only the first name. Each
    removal is best effort: a failed one must not raise in place of the run's summary.

    Yields:
        The path of the pool's directory.
    """
    with tempfile.TemporaryDirectory(prefix="pre-pr-", ignore_cleanup_errors=True) as directory:
        owner = Path(directory).stat().st_uid
        try:
            yield directory
        finally:
            _remove_renamed(Path(directory + _GONE), owner)


def watch_caller(directory: Path | None = None) -> None:
    """Block until the caller is gone or a stop began; then end this process.

    When the caller is gone: SIGTERM first, sent to the main thread so that it interrupts
    the call the gate waits in. An idle worker dies at once, and a worker inside a gate
    unwinds so the gate stops its child process. In both cases the hard exit is the backstop
    for a gate that does not unwind in time.
    """
    caller = multiprocessing.parent_process()
    if caller is None:
        return
    while caller.is_alive() and not _stop.requested:
        # Pool teardown removes its private directory. This also starts
        # the hard exit timer if a gate has blocked or ignored SIGTERM.
        if directory is not None and not directory.exists():
            break
        record_gate_children()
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


def own_pytest_root(directory: Path) -> None:
    """Give the pytest runs of this worker's gates a temp root that no other process shares.

    With no root of its own, each pytest run of one user works in ``pytest-of-<user>`` in
    the temp directory and replaces the ``pytest-current`` link there with no lock. Two runs
    at the same time can end one of them with ``FileNotFoundError`` and exit 1. Issue #7288
    records this failure for the nested runs of the mutation tests. Two workers can run two
    gates that start pytest at the same time, and a failed gate blocks the push. A probe on
    2026-12-19 (pytest 9.2.0) started the pytest commands of two gates 8 at a time: 1 of 200
    runs ended that way, and 0 of 400 with the variable set to a directory for each run.

    The root is in the pool's directory, so it goes when the pool goes. pytest does not make
    a root that is absent, so this function makes it. An OS error here ends the worker's start.
    """
    root = directory / f"pytest-{os.getpid()}"
    root.mkdir(exist_ok=True)
    os.environ[PYTEST_ROOT_ENV] = str(root)


def start_worker(
    adopt: Callable[..., None] | None, state: WorkerArgs, directory: Path | None = None
) -> None:
    """Start the caller watch and adopt cached state in the fresh process."""
    os.environ["SKIP_AUTOFIX"] = "1"
    if directory is not None:
        own_pytest_root(directory)
        _stop.renamed = (directory.with_name(directory.name + _GONE), directory.stat().st_uid)
    show_debug_records()
    if multiprocessing.parent_process() is not None:
        signal.signal(signal.SIGTERM, signal.SIG_DFL)
        signal.pthread_sigmask(signal.SIG_UNBLOCK, {signal.SIGTERM})
    threading.Thread(
        target=watch_caller, args=(directory,), name="pre-pr-caller-watch", daemon=True
    ).start()
    if adopt is not None:
        adopt(*state)
