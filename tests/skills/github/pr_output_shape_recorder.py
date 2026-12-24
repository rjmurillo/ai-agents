"""Pytest plugin that records the JSON each github `pr/` script prints.

`test_pr_output_shapes.py` loads it with `-p` in a child pytest run. Do not load
it in a normal run: it replaces `builtins.print` for the whole process.

Each record is one JSON line: script file name, test node ID, and the parsed
document. The caller names the output directory in `PR_OUTPUT_SHAPE_DIR`.
"""

from __future__ import annotations

import builtins
import inspect
import json
import os
import sys
from pathlib import Path
from typing import TypeAlias

JsonValue: TypeAlias = "dict[str, JsonValue] | list[JsonValue] | str | float | bool | None"
JsonObject: TypeAlias = dict[str, JsonValue]

OUTPUT_DIR_VARIABLE = "PR_OUTPUT_SHAPE_DIR"
_SCRIPT_DIRECTORY = "skills/github/scripts/pr"
_real_print = builtins.print


# The nearest `pr/` script on the call stack, or an empty name.
def _calling_pr_script() -> str:
    frame = inspect.currentframe()
    while frame is not None:
        path = Path(frame.f_code.co_filename)
        if path.parent.as_posix().endswith(_SCRIPT_DIRECTORY):
            return path.name
        frame = frame.f_back
    return ""


# The JSON object in a printed value, or an empty object for any other value.
def _json_object(value) -> JsonObject:
    try:
        document = json.loads(value)
    except (TypeError, ValueError):
        return {}
    return document if isinstance(document, dict) else {}


def _recording_print(*values, **options) -> None:
    on_stdout = (options.get("file") or sys.stdout) is sys.stdout
    document = _json_object(values[0]) if on_stdout and len(values) == 1 else {}
    script = _calling_pr_script() if document else ""
    if script:
        node = os.environ.get("PYTEST_CURRENT_TEST", "").rsplit(" (", 1)[0]
        record = {"script": script, "node": node, "document": document}
        target = Path(os.environ[OUTPUT_DIR_VARIABLE]) / f"{os.getpid()}.jsonl"
        with target.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record) + "\n")
    _real_print(*values, **options)


def pytest_configure() -> None:
    builtins.print = _recording_print


def pytest_unconfigure() -> None:
    builtins.print = _real_print
