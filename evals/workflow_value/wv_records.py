"""Read and write the files of a run folder: `record.json` and `judge.json`.

Every write goes through a temp file and `os.replace`, so a crash keeps the
old file whole.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from . import wv_freeze
from .forge.atomic import atomic_write
from .wv_judge import NO_DELIVERABLE
from .wv_types import HarnessError

if TYPE_CHECKING:
    from pathlib import Path

    from .wv_types import Doc, Json


def write_json(path: Path, data: Json) -> None:
    """Write `data` as JSON through a temp file and `os.replace`, so a crash keeps the old file."""
    atomic_write(path, json.dumps(data, indent=1))


def load_records(runs: Path) -> list[tuple[Path, Doc]]:
    """Return (folder, record) for every attempt under `runs`, by folder name.

    A folder with no `record.json` is skipped.

    Returns:
        One pair per `record.json` that holds a JSON object.

    Raises:
        HarnessError: A `record.json` is not valid JSON. The message names the file.
    """
    found = []
    for path in sorted(runs.glob("*/record.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            msg = f"{path}: record.json is not valid JSON: {exc}"
            raise HarnessError(msg) from exc
        if isinstance(data, dict):
            found.append((path.parent, data))
    return found


def row_protocol_problems(label: str, rows: list[Doc], expected: str, cfg: Doc) -> list[str]:
    """Check one protocol identity across the rows, including older report formats.

    Returns:
        A diagnostic for missing or mismatched hashes, or an empty list.
    """
    required = wv_freeze.ROW_PROTOCOL_BINDING in (cfg.get("frozen") or {})
    if not required and not any(row.get("protocol_sha256") for row in rows):
        return []
    wrong = [str(row["run_id"]) for row in rows if row.get("protocol_sha256") != expected]
    names = ", ".join(wrong[:5])
    detail = f"{label}: {len(wrong)} rows lack the selected protocol hash. First run IDs: {names}"
    return [detail] if wrong else []


def stored_judge(folder: Path) -> Doc | None:
    """Read the `judge.json` of a folder.

    Returns:
        The stored result, or None when there is no file or it is not a JSON object.
    """
    try:
        data = json.loads((folder / "judge.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def has_fault(result: Doc) -> bool:
    """Tell whether a judge result is a fault that a new judge call can still clear.

    A result with no deliverable is final: no call can change it.

    Returns:
        True when `items` is null and the fault is not the no-deliverable fault.
    """
    return result.get("items") is None and result.get("fault") != NO_DELIVERABLE
