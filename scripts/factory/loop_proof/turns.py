"""Which sandbox may work now. A run that waits for its live check gives its turn away."""

from __future__ import annotations

import shutil
import time
from datetime import UTC, datetime, timedelta
from threading import Condition
from typing import TYPE_CHECKING

from scripts.factory.loop_proof import process

if TYPE_CHECKING:
    from pathlib import Path

GIGABYTE = 10**9
# Free disk space that a new sandbox needs: alone, and beside another one.
ROOM_ALONE = 25
ROOM_BESIDE = 30
LOOK_AGAIN = 5.0


def wait(period: timedelta) -> None:
    """Wait on the real clock. An interrupt ends the wait."""
    until = datetime.now(UTC) + period
    while datetime.now(UTC) < until and not process.stopped():
        time.sleep(min(LOOK_AGAIN, period.total_seconds()))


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
        return self.free > 0 and not self.returning and room

    def start(self) -> None:
        """Take a turn for a new sandbox, when there is one and the disk has enough space."""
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
