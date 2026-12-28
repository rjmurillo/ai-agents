"""Add up the time of a run that the model gateway lost.

A run that reaches its time limit gets a grade, unless the gateway used up the time.
Subagents call in parallel, so two calls can lose the same second. It counts once.
"""

from __future__ import annotations

import math
import time
from itertools import chain

#: After a failure Claude Code waits before it calls again. It waited 37 s at most in
#: a probe with eight failures (version 2.1.358). A longer pause is the worker's own.
MAX_PAUSE_SECONDS = 120.0


def _union(spans: list[tuple[float, float]]) -> float:
    total, reached = 0.0, -math.inf
    for start, end in sorted(spans):
        total += max(0.0, end - max(start, reached))
        reached = max(reached, end)
    return total


class LostTime:
    """When each call started, was last heard from, and failed.

    The caller holds a lock around each method. Nothing changes after ``stop``.
    """

    def __init__(self) -> None:
        self._starts: dict[int, float] = {}
        self._heard: dict[int, float] = {}
        self._failed: list[tuple[float, float]] = []
        self._stop = math.inf

    def start(self, call: int) -> None:
        """Note a call that goes to the gateway now."""
        self._starts[call] = self._heard[call] = time.monotonic()

    def hear(self, call: int) -> None:
        """Note that the gateway sent a part of the reply now."""
        if self._running():
            self._heard[call] = time.monotonic()

    def silence(self, call: int) -> float:
        """
        Returns:
            How long the gateway sent nothing for this call, until now or the stop.
        """
        return self._now() - self._heard[call]

    def end(self, call: int, *, failed: bool) -> None:
        """Note the end of a call. All the time of a failed one is lost."""
        if self._running():
            del self._heard[call]
            if failed:
                self._failed.append((self._starts[call], time.monotonic()))

    def stop(self) -> None:
        """Note that the worker ended now. Time after this is not part of the run."""
        self._stop = self._now()

    def _now(self) -> float:
        return min(time.monotonic(), self._stop)

    def _running(self) -> bool:
        return self._stop == math.inf

    def _pause(self, end: float) -> float:
        later = (start for start in self._starts.values() if start >= end)
        return min(chain(later, [end + MAX_PAUSE_SECONDS]))

    def seconds(self) -> float:
        """
        Returns:
            The time of failed calls, of the pause after each one, and of the silence
            in each call that is still open.
        """
        stop = self._now()
        spans = [(start, self._pause(end)) for start, end in self._failed]
        spans += [(heard, stop) for heard in self._heard.values()]
        return _union([(start, min(end, stop)) for start, end in spans])
