#!/usr/bin/env python3
"""Child results and JSON value helpers for `model_watch.py` (issue #8325).

Exit codes (AGENTS.md): this module has no entry point; `model_watch.py` owns them.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from typing import TYPE_CHECKING, NamedTuple

if TYPE_CHECKING:
    from model_watch_registry import JsonValue

TAIL_CHARS = 400
NOT_RECORDED = "not recorded"


def _finite(number: float) -> float | None:
    try:
        value = float(number)
    except OverflowError:
        return None
    return value if math.isfinite(value) else None


def metric_at(data: JsonValue, path: str) -> float | None:
    """Read the number at a dotted JSON path.

    Returns:
        The number, or None when a step is missing, or the leaf is not a finite number.
        An integer too large for a float counts as not finite.
    """
    node = data
    for key in path.split("."):
        if not isinstance(node, dict) or key not in node:
            return None
        node = node[key]
    match node:
        case bool():
            return None
        case int() | float():
            return _finite(node)
        case _:
            return None


class RunResult(NamedTuple):
    """Exit code and captured output of one command."""

    returncode: int
    stdout: str
    stderr: str


#: `run_cmd(argv, timeout_s)` runs one fixed argv with no shell. Tests inject a stub.
RunCmd = Callable[[Sequence[str], int], RunResult]


def tail_text(text: str) -> str:
    """Collapse whitespace and keep the last `TAIL_CHARS` characters.

    Returns:
        The tail, safe to put in a one-line report cell.
    """
    return " ".join(text.split())[-TAIL_CHARS:]
