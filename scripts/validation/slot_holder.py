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
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Sequence

_RECORD_BYTES = 8192
_SHOWN_CHARS = 200


def write_holder(fd: int, stage: str) -> None:
    """Record this process in the lock file it holds. A failure costs only the record."""
    with contextlib.suppress(OSError):
        os.ftruncate(fd, 0)
        record = {"stage": stage, "pid": os.getpid(), "since": time.time(), "cwd": str(Path.cwd())}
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

    Returns:
        One printable line about the holder, or ``holder unknown``.
    """
    unknown = "holder unknown"
    try:
        with path.open("rb") as handle:
            record = json.loads(handle.read(_RECORD_BYTES))
    except (OSError, ValueError, RecursionError):
        return unknown
    match record:
        case {"pid": bool()}:  # bool is an int subclass, so the int pattern below takes it
            pass
        case {
            "stage": str(stage),
            "pid": int(pid),
            "since": float(since),
            "cwd": str(cwd),
        } if pid > 0 and _pid_alive(pid) and math.isfinite(since):
            held = max(0.0, time.time() - since)
            name, folder = stage[:_SHOWN_CHARS], cwd[-_SHOWN_CHARS:]
            text = f"{name}, pid {pid}, held {held:.0f}s, in {folder}"
            return "".join(char if char.isprintable() else "?" for char in text)
    return unknown


def describe_holders(slot_files: Sequence[Path]) -> str:
    """Who holds each heavy-stage slot, for a message about a busy host.

    Returns:
        One ``slot N: holder`` entry per file, joined with ``; ``.
    """
    return "; ".join(
        f"slot {index}: {_describe_holder(path)}" for index, path in enumerate(slot_files)
    )
