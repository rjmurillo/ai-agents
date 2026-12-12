"""Peak-memory meter and the growth assert that step and memory bounds share.

``peak_bytes`` sees the copies a step count does not. ``assert_growth`` holds the one assert that
a bound and its negative control both run, so the control fails on the same line as the bound.
"""

from __future__ import annotations

import tracemalloc
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable


def peak_bytes(run: Callable[[], None]) -> int:
    """Measure the most memory that ``run()`` holds at one time.

    It starts tracemalloc only when nothing traces yet, and stops it on every path, so an outer
    trace keeps running. Under ``-X tracemalloc`` the reset clears the outer trace's peak.

    Returns:
        The peak, in bytes, of memory that Python allocated while ``run()`` ran.
    """
    started_here = not tracemalloc.is_tracing()
    try:
        if started_here:
            tracemalloc.start()
        tracemalloc.reset_peak()
        base = tracemalloc.get_traced_memory()[0]
        run()
        peak = tracemalloc.get_traced_memory()[1] - base
    finally:
        if started_here and tracemalloc.is_tracing():
            tracemalloc.stop()
    return peak


def assert_growth(small: float, large: float, limit: float, label: str) -> None:
    """Fail when ``large`` is more than ``limit`` times ``small``.

    A ``small`` below 1 raises ``RuntimeError``, not ``AssertionError``: the meter saw nothing,
    which no bound can judge. A rate is fine when it sits above 1; scale a smaller one to a count
    first.

    Args:
        small: The reading at the small input.
        large: The reading at the large input.
        limit: The most ``large`` may be, as a multiple of ``small``.
        label: What the readings measure, such as "steps at depth 3, 4".

    Raises:
        RuntimeError: When ``small`` is below 1.
    """
    if small < 1:
        message = f"{label}: the meter read {small}, so it sees nothing"
        raise RuntimeError(message)
    assert large <= limit * small, f"{label}: {small:,.1f} then {large:,.1f}, limit {limit} times"
