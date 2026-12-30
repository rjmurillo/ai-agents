"""Measure how often ``merge_verdict`` calls a fix good, when failures come in clusters.

Run from the repository root:

    uv run --frozen python -m scripts.friction_judge.drop_simulation

It prints one JSON object on stdout. The test assumes that one failure tells nothing about
the next run. Real failures come in clusters, so the real error rate is above the level of
the test. Each trial draws a series of runs, puts a merge in it, and asks the test.

``RATE`` and ``REPEAT`` come from the 195 runs of the pytest workflow on ``main`` in the 7 days
before 2026-12-30T14:50Z: 37 failed, and 0.35 of the runs right after a failure failed too.

EXIT CODES (ADR-035):
    0 - Success.
"""

from __future__ import annotations

import json
import sys
from typing import TYPE_CHECKING, NamedTuple

from scripts.friction_judge.merge_verdict import AFTER_RUNS, Group, shows_drop
from scripts.utils.resampling import sample_stream

if TYPE_CHECKING:
    from random import Random

RATE = 0.19
REPEAT = 0.35
RUNS_BEFORE = 195
TRIALS = 4000
SEED = 20261230
CLUSTER_RUNS, CLUSTER_FAILURES = 10, 5


class Case(NamedTuple):
    """One situation: what the fix does, and when the merge comes."""

    name: str
    failures_left: float
    after_cluster: bool


CASES = (
    Case("useless fix, merge at a random time", 1.0, after_cluster=False),
    Case("useless fix, merge right after a cluster", 1.0, after_cluster=True),
    Case("fix removes 50% of the failures, random time", 0.5, after_cluster=False),
    Case("fix removes 75% of the failures, random time", 0.25, after_cluster=False),
)


class Failures:
    """An endless series of runs in which a failure makes the next failure more likely."""

    def __init__(self, stream: Random) -> None:
        self._stream = stream
        self._failed = stream.random() < RATE

    def take(self, count: int, failures_left: float = 1.0) -> list[bool]:
        """Draw the next runs. The fix removes each failure on its own.

        Returns:
            One entry for each run, True for a failure.
        """
        return [self._next() and self._stream.random() < failures_left for _ in range(count)]

    def _next(self) -> bool:
        # The rate after a success that keeps the share of failures at RATE.
        fresh = RATE * (1 - REPEAT) / (1 - RATE)
        self._failed = self._stream.random() < (REPEAT if self._failed else fresh)
        return self._failed


def passes(case: Case, stream: Random) -> bool:
    """Draw one merge of ``case`` and ask the test.

    Returns:
        True when the test shows a drop.
    """
    series = Failures(stream)
    before = series.take(RUNS_BEFORE)
    while case.after_cluster and sum(before[-CLUSTER_RUNS:]) < CLUSTER_FAILURES:
        before = [*before[1:], *series.take(1)]
    after = series.take(AFTER_RUNS, case.failures_left)
    return shows_drop(Group(sum(before), RUNS_BEFORE), Group(sum(after), AFTER_RUNS))


def main() -> int:
    """Print the share of trials in which the test shows a drop, for each case.

    Returns:
        The exit code.
    """
    stream = sample_stream(SEED)
    shares = {
        case.name: round(sum(passes(case, stream) for _ in range(TRIALS)) / TRIALS, 3)
        for case in CASES
    }
    json.dump({"trials": TRIALS, "drop_shown": shares}, sys.stdout, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
