"""The child processes of one gate worker: the worker records them, the caller stops them.

A gate's child process runs in a session of its own
(``subprocess_runner._run_in_group``), so it does not end with its worker. A
worker that gets SIGTERM stops its children itself (``pre_pr_pool_stop``). A
worker that the kernel kills cannot: SIGKILL, or the out-of-memory killer. Its
gate then runs again in the caller (``pre_pr_pooled_gate.PooledGate``), and a child
that still ran would overlap that run with no time limit on it.

So a worker writes down the children it has while a gate runs, and the caller
stops the recorded ones before it runs the gate itself. One record is a pid and
the start time the kernel reports for it. The caller signals a pid only while
both still match. That check narrows the race with a pid that the kernel gave
to a later process; it does not close it. The check and the signal are two
steps, and a process that ends between them can leave its pid to another.

Both sides read ``/proc``. Where ``/proc`` gives no child list or no start
time (:func:`can_track`), no pool starts and the gates run one at a time
(``pre_pr_pool.open_gate_pool``): nothing there could stop the children.
"""

from __future__ import annotations

import contextlib
import os
import signal
import threading
import time
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterable

# A stopped child gets this long after SIGTERM, then SIGKILL: ``git fetch``
# removes its lock files on SIGTERM, and a lock file left behind fails the run
# that follows. The same grace as ``subprocess_runner._TERM_GRACE``;
# ``tests/validation/test_pre_pr_pool_grace.py`` compares the two.
TERM_GRACE_SECONDS = 5.0
_POLL_SECONDS = 0.05
# Fields of ``/proc/<pid>/stat`` after the command name: the state is the first
# and the start time, in clock ticks since boot, is the twentieth.
_STATE = 0
_START_TIME = 19
_ZOMBIE = "Z"
_PROC = Path("/proc")
#: In the directory of a thread (:func:`task_dir`), the file that lists its children.
CHILDREN = "children"


def task_dir(pid: int) -> Path:
    """Where ``/proc`` lists the threads of ``pid``, one directory for each.

    Returns:
        The path; it exists only while ``pid`` runs on a host with ``/proc``.
    """
    return _PROC / str(pid) / "task"


def start_time(pid: int) -> str | None:
    """The kernel's start time of ``pid``; ``None`` when it does not run.

    Returns:
        The start time field, or ``None`` for no process, a zombie, or no ``/proc``.
    """
    try:
        stat = (_PROC / str(pid) / "stat").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    # The command name can hold spaces and parentheses; the fields follow its last ")".
    fields = stat.rpartition(")")[2].split()
    if len(fields) <= _START_TIME or fields[_STATE] == _ZOMBIE:
        return None
    return fields[_START_TIME]


def can_track() -> bool:
    """Whether ``/proc`` gives the calling thread a child list and a start time.

    ``pre_pr_pool_stop.child_pids`` reads the first and :func:`start_time` the
    second. macOS has neither.

    Returns:
        True when both reads succeed for this process.
    """
    pid = os.getpid()
    try:
        (task_dir(pid) / str(threading.get_native_id()) / CHILDREN).read_bytes()
    except OSError:
        return False
    return start_time(pid) is not None


def record(path: Path, known: set[int], pids: Iterable[int]) -> None:
    """Append each pid of ``pids`` that is not in ``known`` to the record at ``path``.

    A child that ended before this call has no start time and is left out.
    It stays out of ``known``, so a child whose start time could not be read
    on one pass goes into the record on a later pass.
    A record that cannot be written is skipped: the worker's gate goes on.
    """
    lines = []
    for pid in pids:
        if pid in known:
            continue
        if (started := start_time(pid)) is not None:
            known.add(pid)
            lines.append(f"{pid} {started}\n")
    if lines:
        with contextlib.suppress(OSError), path.open("a", encoding="utf-8") as sink:
            sink.writelines(lines)


def _recorded(path: Path) -> list[tuple[int, str]]:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return []
    found = []
    for line in text.splitlines():
        pid, _, started = line.partition(" ")
        # A worker killed inside a write leaves a short last line.
        if pid.isdecimal() and started:
            found.append((int(pid), started))
    return found


def signal_child(pid: int, signum: int) -> None:
    """Signal the session that ``pid`` leads, or ``pid`` alone when it leads none.

    The caller uses it for a recorded child, and a worker for the children it
    still has at its hard exit (``pre_pr_pool_stop``), so both make the same
    choice between the two. A ``pid`` that is not an int above 1 gets no
    signal: ``kill(-1, ...)`` ends every process the user owns (issue #7907).
    """
    if not isinstance(pid, int) or pid <= 1:
        return
    with contextlib.suppress(OSError):
        if os.getpgid(pid) == pid:
            os.killpg(pid, signum)
        else:
            os.kill(pid, signum)


def stop_recorded(path: Path) -> int:
    """Stop the recorded children that still run; return how many there were.

    SIGTERM first, so a child can clean up. SIGKILL after
    ``TERM_GRACE_SECONDS`` for the ones that did not end.

    Returns:
        The count of children that ran when this call began.
    """
    running = [(pid, started) for pid, started in _recorded(path) if start_time(pid) == started]
    for pid, _started in running:
        signal_child(pid, signal.SIGTERM)
    deadline = time.monotonic() + TERM_GRACE_SECONDS
    left = running
    while left and time.monotonic() < deadline:
        time.sleep(_POLL_SECONDS)
        left = [(pid, started) for pid, started in left if start_time(pid) == started]
    for pid, _started in left:
        signal_child(pid, signal.SIGKILL)
    return len(running)
