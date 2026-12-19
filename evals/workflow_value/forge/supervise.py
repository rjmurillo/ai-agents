"""Run one command and leave no process of it behind. Standard library only.

    python -I -c "<SUPERVISOR>" <repo> -- <command> [args ...]

The forge server starts each served call through this program. It makes itself a child
subreaper (Linux `prctl`, `PR_SET_CHILD_SUBREAPER`), so a process of the call that loses its
parent, or leaves the process group or the session of the call (`setsid`, a nested `timeout`),
becomes a child of this program and not of `init`. When the command ends, and when this program
gets `SIGTERM`, it kills and reaps every child, until none is left, within `CLEANUP_SECONDS`.
It ignores `SIGTERM` while it cleans up. A kill of one process group cannot do this: a
descendant in another group survives it. The caller waits `runner.TERM_SECONDS`, which is longer
than the cleanup bound, before it sends `SIGKILL`.

The exit code is the code of the command. A command that a signal ended gives 128 plus the
signal. A start that cannot become a subreaper fails closed with exit code 70 and runs nothing.
"""

from __future__ import annotations

import contextlib
import ctypes
import os
import signal
import sys
import time
from pathlib import Path
from typing import TYPE_CHECKING

from .runner import CLEANUP_SECONDS, run_attached

if TYPE_CHECKING:
    from types import FrameType

PR_SET_CHILD_SUBREAPER = 36
UNAVAILABLE = 70
USAGE = 64
MIN_ARGS = 3  # the program name, the dashes, and the command
SIGNAL_EXIT = 128


def become_subreaper() -> bool:
    """Make this process the parent of every descendant that loses its parent.

    Returns:
        True when the kernel accepted the call, False when it is not available here.
    """
    try:
        libc = ctypes.CDLL(None, use_errno=True)
        return bool(libc.prctl(PR_SET_CHILD_SUBREAPER, 1, 0, 0, 0) == 0)
    except (OSError, AttributeError):
        return False


def children(parent: int) -> list[int]:
    """List the processes whose parent is `parent`, zombies included.

    Returns:
        The process ids.
    """
    found = []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            stat = (entry / "stat").read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        # The name sits in parentheses and may hold spaces. The state and the parent follow it.
        fields = stat.rsplit(")", 1)[-1].split()
        if len(fields) > 1 and int(fields[1]) == parent:
            found.append(int(entry.name))
    return found


def kill_children(limit: float = CLEANUP_SECONDS) -> int:
    """Kill and reap every child of this process, and every child that they leave behind.

    A killed process hands its own children to this process, so the loop runs until a scan
    finds none, or until `limit` seconds pass.

    Returns:
        The number of processes that this call killed.
    """
    killed, deadline = 0, time.monotonic() + limit
    while time.monotonic() < deadline and (found := children(os.getpid())):
        for pid in found:
            with contextlib.suppress(ProcessLookupError):
                os.kill(pid, signal.SIGKILL)
        for pid in found:
            with contextlib.suppress(ChildProcessError):
                os.waitpid(pid, 0)
        killed += len(found)
    return killed


def _terminate(_signum: int, _frame: FrameType | None) -> None:
    # A second signal must not start a second cleanup, or end this one.
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    kill_children()
    os._exit(SIGNAL_EXIT + signal.SIGTERM)


def _code(returncode: int) -> int:
    return SIGNAL_EXIT - returncode if returncode < 0 else returncode


def main(argv: list[str]) -> int:
    """Run the command after `--`, then kill what it leaves.

    Returns:
        The exit code of the command, `USAGE` for a call with no command, or `UNAVAILABLE`
        when this process cannot become a subreaper.
    """
    if len(argv) < MIN_ARGS or argv[1] != "--":
        print("usage: supervise -- <command> [args ...]", file=sys.stderr)
        return USAGE
    if not become_subreaper():
        print("supervise: this system has no child subreaper", file=sys.stderr)
        return UNAVAILABLE
    signal.signal(signal.SIGTERM, _terminate)
    try:
        code = _code(run_attached(argv[2:]).returncode)
    except OSError as exc:
        print(f"supervise: {exc}", file=sys.stderr)
        code = UNAVAILABLE
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    kill_children()
    return code


SUPERVISOR = (
    "import sys; sys.path.insert(0, sys.argv[1]); "
    "from evals.workflow_value.forge import supervise; "
    "sys.exit(supervise.main(['supervise', *sys.argv[2:]]))"
)
