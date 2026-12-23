"""Helpers shared by the ``test_pre_pr_pool*.py`` files.

The gate table for those files is ``pre_pr_pool_gates``. This module holds what
the test side needs: the inline stand-in for a gate, and the waits and process
checks that several files use.
"""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import TYPE_CHECKING

from scripts.validation.evidence import CheckOutcome
from scripts.validation.pre_pr_pool_children import can_track

if TYPE_CHECKING:
    from collections.abc import Callable

#: False where ``open_gate_pool`` starts no worker: no POSIX, or no ``/proc`` child list (macOS).
POOL_STARTS = os.name == "posix" and can_track()

#: What the inline stand-in returns, so a test can tell which side ran a gate.
INLINE_VALUE = CheckOutcome.passed("ran in the caller", revision="HEAD", scope="one gate")


def inline() -> CheckOutcome:
    """Stand in for the gate that runs in the calling process.

    Returns:
        :data:`INLINE_VALUE`, by identity.
    """
    return INLINE_VALUE


def wait_until(done: Callable[[], bool], seconds: float) -> bool:
    """Poll ``done`` for at most ``seconds``.

    Returns:
        True when ``done`` returned true in time.
    """
    deadline = time.monotonic() + seconds
    while not done():
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.1)
    return True


def is_alive(pid: int) -> bool:
    """Whether ``pid`` names a process, a zombie included.

    Returns:
        False only when the kernel has no such process.
    """
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def has_ended(pid: int) -> bool:
    """Whether ``pid`` stopped running: gone, or a zombie that nothing reaped yet.

    An orphan gets a new parent. That parent can be slow to reap it, so a
    zombie counts as ended here.

    Returns:
        True when the process no longer runs.
    """
    try:
        stat = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
    except OSError:
        return not is_alive(pid)
    return stat.rpartition(")")[2].split()[0] == "Z"
