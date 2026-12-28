"""The record that a heavy-stage slot holder writes into its lock file (issue #7843).

``host_headroom`` owns the slots. This module writes who holds one, and reads it
back for the process that waits.
"""

from __future__ import annotations

import contextlib
import json
import math
import os
import time
from collections.abc import Sequence
from pathlib import Path

_RECORD_BYTES = 8192


def write_holder(fd: int, stage: str) -> None:
    """Record this process in the lock file it holds. A failure costs only the record."""
    with contextlib.suppress(OSError):
        os.ftruncate(fd, 0)
        record = {"stage": stage, "pid": os.getpid(), "since": time.time(), "cwd": os.getcwd()}
        os.pwrite(fd, json.dumps(record).encode("utf-8"), 0)


def clear_holder(fd: int) -> None:
    """Remove the record before the lock is released."""
    with contextlib.suppress(OSError):
        os.ftruncate(fd, 0)


def _pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except PermissionError:
        return True
    except (OSError, OverflowError):
        return False
    return True


def _describe_holder(path: Path) -> str:
    """Name the holder that ``path`` records, or say that it is unknown.

    A checkout older than issue #7843 takes the lock and writes no record, so
    the file can be empty or can still name a process that is gone.
    """
    unknown = "holder unknown"
    try:
        with path.open("rb") as handle:
            record = json.loads(handle.read(_RECORD_BYTES))
    except (OSError, ValueError, RecursionError):
        return unknown
    if not isinstance(record, dict):
        return unknown
    stage, pid, since, cwd = (record.get(key) for key in ("stage", "pid", "since", "cwd"))
    if not (isinstance(stage, str) and isinstance(cwd, str)):
        return unknown
    if type(pid) is not int or pid <= 0 or not _pid_alive(pid):
        return unknown
    if type(since) is not float or not math.isfinite(since):
        return unknown
    held = max(0.0, time.time() - since)
    text = f"{stage}, pid {pid}, held {held:.0f}s, in {cwd}"
    return "".join(char if char.isprintable() else "?" for char in text)


def describe_holders(slot_files: Sequence[Path]) -> str:
    """Who holds each heavy-stage slot, for a message about a busy host."""
    return "; ".join(
        f"slot {index}: {_describe_holder(path)}" for index, path in enumerate(slot_files)
    )
