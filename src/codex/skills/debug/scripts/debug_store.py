"""Keep the debug record on disk."""

from __future__ import annotations

import json
import os
import re
import runpy
from pathlib import Path
from typing import Any

from debug_process import RefusedError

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


def default_path(root: Path) -> Path:
    """Ask the plugin's own path helper, so its override holds here too.

    Returns:
        Where the record of this repository goes.

    Raises:
        RefusedError: The skill was copied without its plugin.
    """
    if not PATHS.is_file():
        message = f"no {PATHS}, so there is no default folder: pass --record PATH"
        raise RefusedError(message)
    artifact_dir = runpy.run_path(str(PATHS))["artifact_dir"]
    return Path(artifact_dir(RECORD_DIR, base=root)) / "record.json"


def hide(folder: Path) -> None:
    """Keep the record out of `git add --all`, because it can hold log text."""
    folder.mkdir(parents=True, exist_ok=True)
    marker = folder / ".gitignore"
    if not marker.exists():
        marker.write_text("*\n", encoding="utf-8")


def load(path: Path) -> Record:
    """Read a record.

    Returns:
        The record, with every top-level key present.

    Raises:
        RefusedError: The file is missing, unreadable, or not a record.
    """
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        message = f"no record at {path}: run `start` first"
        raise RefusedError(message) from None
    except (OSError, ValueError) as error:
        message = f"cannot read {path}: {error}"
        raise RefusedError(message) from error
    whole = isinstance(record, dict) and all(
        isinstance(record.get(key, ...), kind) for key, kind in SHAPE.items()
    )
    if not whole or not re.fullmatch(r"([0-9a-f]{40,64})?", record["base"] or ""):
        message = f"{path} is not a debug record"
        raise RefusedError(message)
    return dict(record)


def save(path: Path, record: Record) -> None:
    """Write the record in one step, so a stop never leaves half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(f"{path.name}.{os.getpid()}.partial")
    partial.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    partial.replace(path)
