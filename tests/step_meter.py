"""Count the bytecode steps a call runs inside chosen source directories.

A count, not a clock, so a loaded runner cannot change it. A test that doubles its input and
bounds the growth in steps fails on a quadratic loop without reading a clock.

A regex match, a list scan or a slice is one C call, so it is a handful of steps whatever the
input holds. A quadratic hidden there is not seen. Keep a clock for that and write the reason
beside it.

The monitoring callback is process wide, so code that runs under a root in another thread
adds to the count. Run the call on the calling thread only.

It also holds the peak-memory meter (``peak_bytes``), which sees the copies a step count does
not, and the growth assert (``assert_growth``) that both meters feed.
"""

from __future__ import annotations

import os
import sys
import tracemalloc
from typing import TYPE_CHECKING, TypeVar

import pytest

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path
    from types import CodeType

# By convention ids 0, 1, 2 and 5 belong to debuggers, coverage, profilers and optimizers.
_FREE_TOOL_IDS = (3, 4)
_TOOL_NAME = "step-meter"
_T = TypeVar("_T")
_NO_FREE_TOOL = "monitoring tool ids 3 and 4 are both taken, so the step meter cannot run"


def steps_in(run: Callable[[], _T], *roots: Path) -> int:
    """Count the bytecode instructions that ``run()`` executes in files under ``roots``.

    Pass the directory of the module under test, for example ``Path(module.__file__).parent``.
    Instructions in any other file, such as the test itself, are not counted.

    Returns:
        The number of instructions executed under ``roots`` while ``run()`` ran.

    Raises:
        RuntimeError: When monitoring tool ids 3 and 4 are both taken, so no meter can start.
    """
    monitoring = sys.monitoring
    free = [tool for tool in _FREE_TOOL_IDS if monitoring.get_tool(tool) is None]
    if not free:
        raise RuntimeError(_NO_FREE_TOOL)
    tool = free[0]
    prefixes = tuple(str(root) + os.sep for root in roots)
    count = 0

    def on_instruction(code: CodeType, _offset: int) -> None:
        nonlocal count
        if code.co_filename.startswith(prefixes):
            count += 1

    monitoring.use_tool_id(tool, _TOOL_NAME)
    try:
        monitoring.register_callback(tool, monitoring.events.INSTRUCTION, on_instruction)
        monitoring.set_events(tool, monitoring.events.INSTRUCTION)
        run()
    finally:
        monitoring.set_events(tool, monitoring.events.NO_EVENTS)
        monitoring.register_callback(tool, monitoring.events.INSTRUCTION, None)
        monitoring.free_tool_id(tool)
    return count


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

    Args:
        small: The reading at the small input.
        large: The reading at the large input.
        limit: The most ``large`` may be, as a multiple of ``small``.
        label: What the readings measure, such as "steps at depth 3, 4".

    Raises:
        Failed: When ``small`` is below 1, so the meter saw nothing. A reading below 1 is
            nothing seen, so scale a rate to a count before you pass it.
    """
    if small < 1:
        pytest.fail(f"{label}: the meter read {small}, so it sees nothing")
    assert large <= limit * small, f"{label}: {small:,.1f} then {large:,.1f}, limit {limit} times"
