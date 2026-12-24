"""Pytest plugin that records the JSON each github `pr/` script prints.

`test_pr_output_shapes.py` loads it with `-p` in a child pytest run. Do not load
it in a normal run: it replaces `builtins.print` for the whole process.

Each record is one JSON line: script file name, test node ID, and the parsed
document. The caller names the output directory in `PR_OUTPUT_SHAPE_DIR`.
"""

from __future__ import annotations

import builtins
import json
import os
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from types import FrameType

OUTPUT_DIR_VARIABLE = "PR_OUTPUT_SHAPE_DIR"
_SCRIPT_DIRECTORY = "skills/github/scripts/pr"
_real_print = builtins.print


def _calling_pr_script() -> str | None:
    """Return the nearest `pr/` script on the call stack, or None."""
    frame: FrameType | None = sys._getframe(1)
    while frame is not None:
        path = Path(frame.f_code.co_filename)
        if path.parent.as_posix().endswith(_SCRIPT_DIRECTORY):
            return path.name
        frame = frame.f_back
    return None


def _parse_object(args: tuple[Any, ...], kwargs: dict[str, Any]) -> dict[str, Any] | None:
    """Return the JSON object this print call sends to stdout, or None."""
    if len(args) != 1 or not isinstance(args[0], str):
        return None
    if kwargs.get("file") not in (None, sys.stdout):
        return None
    try:
        document = json.loads(args[0])
    except ValueError:
        return None
    return document if isinstance(document, dict) else None


def _recording_print(*args: Any, **kwargs: Any) -> None:
    document = _parse_object(args, kwargs)
    script = _calling_pr_script() if document is not None else None
    if script is not None:
        node = os.environ.get("PYTEST_CURRENT_TEST", "").rsplit(" (", 1)[0]
        record = {"script": script, "node": node, "document": document}
        target = Path(os.environ[OUTPUT_DIR_VARIABLE]) / f"{os.getpid()}.jsonl"
        with target.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record) + "\n")
    _real_print(*args, **kwargs)


def pytest_configure() -> None:
    builtins.print = _recording_print


def pytest_unconfigure() -> None:
    builtins.print = _real_print
