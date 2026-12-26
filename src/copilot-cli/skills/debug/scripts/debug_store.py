"""Keep the debug record on disk."""

from __future__ import annotations

import json
import os
import re
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from typing import Any

RECORD_DIR = "scratch/debug"
PATHS = Path(__file__).resolve().parents[3] / "lib" / "paths.py"
SHAPE: dict[str, type | tuple[type, ...]] = {
    "symptom": dict,
    "runs": list,
    "hypotheses": list,
    "cause": (dict, type(None)),
    "fix": (dict, type(None)),
    "base": (str, type(None)),
    "ignored": list,
    "seq": int,
}

Record = dict[str, Any]


class RecordError(Exception):
    """The request or the record cannot be used."""


def default_path(root: Path) -> Path:
    """Ask the plugin's own path helper, so its override holds here too.

    Returns:
        Where the record of this repository goes.

    Raises:
        RecordError: The plugin has no path helper.
    """
    spec = spec_from_file_location("debug_paths", PATHS)
    if spec is None or spec.loader is None:
        message = f"this plugin has no {PATHS}: pass --record PATH"
        raise RecordError(message)
    paths = module_from_spec(spec)
    spec.loader.exec_module(paths)
    return Path(paths.artifact_dir(RECORD_DIR, base=root)) / "record.json"


def hide(folder: Path) -> None:
    """Keep the record out of `git add --all`, because it can hold log text."""
    folder.mkdir(parents=True, exist_ok=True)
    marker = folder / ".gitignore"
    if not marker.exists():
        marker.write_text("*\n", encoding="utf-8")


def _is_record(value: object) -> bool:
    if not isinstance(value, dict):
        return False
    if not all(key in value and isinstance(value[key], kind) for key, kind in SHAPE.items()):
        return False
    base = value["base"]
    return base is None or re.fullmatch(r"[0-9a-f]{40,64}", base) is not None


def load(path: Path) -> Record:
    """Read a record.

    Returns:
        The record, with every top-level key present.

    Raises:
        RecordError: The file is missing, unreadable, or not a record.
    """
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        message = f"no record at {path}: run `start` first"
        raise RecordError(message) from None
    except (OSError, ValueError) as error:
        message = f"cannot read {path}: {error}"
        raise RecordError(message) from error
    if not _is_record(record):
        message = f"{path} is not a debug record"
        raise RecordError(message)
    return dict(record)


def save(path: Path, record: Record) -> None:
    """Write the record in one step, so a stop never leaves half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(f"{path.name}.{os.getpid()}.partial")
    partial.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    partial.replace(path)
