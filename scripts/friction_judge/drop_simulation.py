"""Measure how often ``merge_verdict`` calls a fix good, when failures come in clusters.

Run from the repository root:

    uv run --frozen python -m scripts.friction_judge.drop_simulation

It prints one JSON object on stdout. The test assumes that one failure tells nothing about
the next run. In the real history, bad periods last for days, so the real error rate is above
the level of the test. Each trial puts blocks of that history in a row at random, puts a
merge in it, and asks the test. The blocks remove the trend and keep the bad periods.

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

# The pytest workflow on main from 2026-11-06 to 2026-12-30T14:50Z, oldest first, without the
# cancelled runs. An x is a failed run.
HISTORY = (
    "....xx.x........xx.......xx..x..x...............xxxxxx......xxxxxxxx....xxx.....x..x......"
    "....x.x..xxx....xxxxxxx...xx..xxxxxxxxx..xxxxxxxxxxxxxx...xxxxxx..xxxxxxxx.xxxxx.xxxxxxx.."
    "xx.....x.........xxxxxxxxxxxxxxxx......x...x..x....xx......x.............................."
    ".............xxx....x.xx..xx..xx....xxxxx........x.x.xxx......x......xx..xx..x.xxxxxxxxxxx"
    "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx.xx.xxxxxxxx.x.xxxxxxxxxxxxxxx.x.xxxxxxxxxxxxxxxx."
    "xxxxxxxx.xxx.xxxxxx.xxxxxxxxxxxxxx..xxxx.xx..xxxxxxxxxxxxxxxxxxxx.....xxx.........xxx.x..."
    "...........xxx..xx.xxx..xxxxxxx...xxxxxxxxxx....x....x.............x..............xxx..xxx"
    "xx.xx........xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx..x..x......"
    ".......................xxx...x.x.....x...............xx.xxxxxxxxxx.....x...........xx....x"
    ".......xx..x..x.x.............................x..xx..............................xx.xx..x."
    "............................x..xx....x..............x.x..x.....x..x.xx..xx...x..xx...xxxxx"
    "...."
)
CALM, RECENT = HISTORY[-195:], HISTORY[-319:]  # The last 7 and the last 14 days.
MEAN_BLOCK = 20
RUNS_BEFORE = 195
TRIALS = 4000
SEED = 20261230
CLUSTER_RUNS, CLUSTER_FAILURES = 10, 5


class Case(NamedTuple):
    """One situation: the history, what the fix does, and when the merge comes."""

    name: str
    history: str
    failures_left: float = 1.0
    after_cluster: bool = False


CASES = (
    Case("useless fix, calm 7 days", CALM),
    Case("useless fix, calm 7 days, right after a cluster", CALM, after_cluster=True),
    Case("useless fix, last 14 days", RECENT),
    Case("useless fix, last 14 days, right after a cluster", RECENT, after_cluster=True),
    Case("useless fix, all 54 days", HISTORY),
    Case("useless fix, all 54 days, right after a cluster", HISTORY, after_cluster=True),
    Case("fix removes 50% of the failures, calm 7 days", CALM, 0.5),
    Case("fix removes 75% of the failures, calm 7 days", CALM, 0.25),
)


class Trial(NamedTuple):
    """The runs of one trial, True for a failure."""

    before: list[bool]
    after: list[bool]


class Failures:
    """An endless series of runs, made of blocks of a real history."""

    def __init__(self, stream: Random, history: str) -> None:
        self._stream = stream
        self._history = history
        self._next = stream.randrange(len(history))

    def take(self, count: int, failures_left: float = 1.0) -> list[bool]:
        """Draw the next runs. The fix removes each failure on its own.

        Returns:
            One entry for each run, True for a failure.
        """
        return [self._draw() and self._stream.random() < failures_left for _ in range(count)]

    def _draw(self) -> bool:
        failed = self._history[self._next] == "x"
        new_block = self._stream.random() < 1 / MEAN_BLOCK
        size = len(self._history)
        self._next = self._stream.randrange(size) if new_block else (self._next + 1) % size
        return failed


def draw(case: Case, stream: Random) -> Trial:
    """Draw one merge of ``case``.

    Returns:
        The runs before and after the merge.
    """
    series = Failures(stream, case.history)
    before = series.take(RUNS_BEFORE)
    while case.after_cluster and sum(before[-CLUSTER_RUNS:]) < CLUSTER_FAILURES:
        before = [*before[1:], *series.take(1)]
    return Trial(before, series.take(AFTER_RUNS, case.failures_left))


def passes(case: Case, stream: Random) -> bool:
    """Draw one merge of ``case`` and ask the test.

    Returns:
        True when the test shows a drop.
    """
    trial = draw(case, stream)
    return shows_drop(Group(sum(trial.before), RUNS_BEFORE), Group(sum(trial.after), AFTER_RUNS))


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
