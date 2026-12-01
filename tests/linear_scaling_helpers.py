"""Check that a workload grows in proportion to its input, with no wall-time budget.

A fixed seconds limit fails on a loaded runner and under `pytest --testmon`,
which runs the same code 2 to 4 times slower. A ratio between two input sizes
cancels that slowdown, because both runs pay it.

The clock is CPU time of the process, not wall time. A runner with more busy
processes than cores deschedules the test for long, uneven stretches. Wall time
counts those stretches and CPU time does not.

`prepare(scale)` builds the input for one scale and returns a function that runs
the workload once. The input builds outside the timed region. The workload must
grow in proportion to `scale` when the code under test is linear.
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable

SMALL_SCALE = 1
LARGE_SCALE = 4

# Linear code takes about 4 times longer on the large input. Quadratic code takes
# about 16 times longer. The cap is the geometric mean of the two, 4 ** 1.5 = 8,
# so each failure mode keeps a factor of 2 of margin from the cap.
GROWTH_CAP = (LARGE_SCALE / SMALL_SCALE) ** 1.5

# A small run shorter than this is mostly timer noise, so the cap counts it as
# this long. The floor only loosens the check: a blowup on such a run passes
# while the large run stays under the floor times the cap, 0.08 s.
NOISE_FLOOR_SECONDS = 0.01


def _seconds(workload: Callable[[], None]) -> float:
    started = time.process_time()
    workload()
    return time.process_time() - started


def assert_linear_growth(
    prepare: Callable[[int], Callable[[], None]], *, repeats: int = 3, label: str = ""
) -> None:
    """Fail when the large input takes more than `GROWTH_CAP` times the small one.

    Each size runs `repeats` times, interleaved, and the best time counts, so one
    disturbed run does not decide the result.

    Raises:
        AssertionError: The large input took more than `GROWTH_CAP` times the small one.
    """
    small_workload = prepare(SMALL_SCALE)
    large_workload = prepare(LARGE_SCALE)
    small = large = float("inf")
    for _ in range(repeats):
        small = min(small, _seconds(small_workload))
        large = min(large, _seconds(large_workload))
    allowed = max(small, NOISE_FLOOR_SECONDS) * GROWTH_CAP
    if large > allowed:
        growth = large / max(small, 1e-9)
        message = (
            f"{label or 'workload'} grew {growth:.1f}x for {LARGE_SCALE // SMALL_SCALE}x the input"
            f" ({small:.4f}s to {large:.4f}s); linear stays under {GROWTH_CAP:.0f}x"
        )
        raise AssertionError(message)
