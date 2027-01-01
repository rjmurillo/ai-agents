"""Which sandbox may work now. A run that waits for its live check gives its turn away."""

from __future__ import annotations

import os
import re
import shutil
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Condition

from scripts.factory.loop_proof import process

GIGABYTE = 10**9
# Free disk space that a new sandbox needs: alone, and beside another one.
ROOM_ALONE = 25
ROOM_BESIDE = 30
# A new sandbox needs a calm host, because a limit that the host causes is a failed run.
LOAD_BELOW = 32
MEMORY = 10
MEMINFO = Path("/proc/meminfo")
LOOK_AGAIN = 5.0


def wait(period: timedelta) -> None:
    """Wait on the real clock. An interrupt ends the wait."""
    until = datetime.now(UTC) + period
    while datetime.now(UTC) < until and not process.stopped():
        time.sleep(min(LOOK_AGAIN, period.total_seconds()))


def calm() -> bool:
    """Look at the load of the last minute and at the available memory.

    Returns:
        True when a new sandbox may start. An unreadable memory size stops the start.
    """
    found = re.search(
        r"^MemAvailable:\s+(\d+) kB$", MEMINFO.read_text(encoding="utf-8"), re.MULTILINE
    )
    available = int(found[1]) * 1024 if found else 0
    return os.getloadavg()[0] < LOAD_BELOW and available >= MEMORY * GIGABYTE


class Turns:
    """At most ``limit`` sandboxes work at a time. One that comes back goes first."""

    def __init__(self, limit: int, disk: Path) -> None:
        self.disk = disk
        self.changed = Condition()
        self.free = limit
        self.boxes = 0
        self.returning = 0

    def _may_start(self) -> bool:
        needed = ROOM_BESIDE if self.boxes else ROOM_ALONE
        room = shutil.disk_usage(self.disk).free >= needed * GIGABYTE
        return self.free > 0 and not self.returning and room and calm()

    def start(self) -> None:
        """Take a turn for a new sandbox, when there is one and the host has room for it."""
        with self.changed:
            while not (self._may_start() or process.stopped()):
                self.changed.wait(LOOK_AGAIN)
            self.free -= 1
            self.boxes += 1

    def end(self) -> None:
        """Give back the turn of a sandbox that is gone."""
        with self.changed:
            self.free += 1
            self.boxes -= 1
            self.changed.notify_all()

    def rest(self, period: timedelta) -> None:
        """Give the turn away for ``period``, then take one back before any new sandbox."""
        with self.changed:
            self.free += 1
            self.changed.notify_all()
        wait(period)
        with self.changed:
            self.returning += 1
            while not (self.free > 0 or process.stopped()):
                self.changed.wait(LOOK_AGAIN)
            self.returning -= 1
            self.free -= 1
