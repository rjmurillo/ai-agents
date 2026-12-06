"""Count the bytecode steps a call runs inside chosen source directories.

A count, not a clock, so a loaded runner cannot change it. A test that doubles its input and
bounds the growth in steps fails on a quadratic loop without reading a clock.

A regex match, a list scan or a slice is one C call, so it is a handful of steps whatever the
input holds. A quadratic hidden there is not seen. Keep a clock for that and write the reason
beside it.

The monitoring callback is process wide, so code that runs under a root in another thread
adds to the count. Run the call on the calling thread only.
"""

from __future__ import annotations

import os
import sys
from typing import TYPE_CHECKING, TypeVar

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
