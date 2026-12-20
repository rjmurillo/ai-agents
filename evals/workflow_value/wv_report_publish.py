"""Publish a report index after its rendered parts and stale-part removals."""

from __future__ import annotations

import fcntl
import json
import os
import re
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING

from .forge.atomic import atomic_write

if TYPE_CHECKING:
    from collections.abc import Iterable

SPLITS_FILE, RECORD_FILE, REPORT_FILE = "splits.md", "record.md", "report.md"
PART_NAME = re.compile(r"[\w-]+\.md")
INVENTORY_PREFIX = "<!-- wv-report-parts "
INVENTORY_SUFFIX = " -->"
LEGACY_PARTS = frozenset({SPLITS_FILE, RECORD_FILE, "claude.md", "codex.md"})


def _part_names(names: Iterable[str]) -> set[str]:
    parts = set(names) - {REPORT_FILE}
    if any(not PART_NAME.fullmatch(name) for name in parts):
        msg = "report part names must be Markdown basenames"
        raise ValueError(msg)
    return parts


def _previous_parts(index: Path) -> set[str]:
    if not index.is_file():
        return set()
    with index.open(encoding="utf-8") as stream:
        stream.readline()
        line = stream.readline().rstrip("\n")
    if line.startswith(INVENTORY_PREFIX) and line.endswith(INVENTORY_SUFFIX):
        return _part_names(json.loads(line[len(INVENTORY_PREFIX) : -len(INVENTORY_SUFFIX)]))
    return set(LEGACY_PARTS)


def publish(out: Path, files: dict[str, str], csv: tuple[Path, str] | None = None) -> None:
    """Serialize writers and publish the index once its parts and removals are in place."""
    out.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(out, os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX)
        _publish(out, files, csv)
    finally:
        os.close(descriptor)


def _publish(out: Path, files: dict[str, str], csv: tuple[Path, str] | None) -> None:
    index = out / REPORT_FILE
    pending = out / ".report-parts.pending"
    parts = _part_names(files)
    owned = _previous_parts(index)
    if pending.is_file():
        owned |= _part_names(json.loads(pending.read_text(encoding="utf-8")))
    inventory = json.dumps(sorted(parts))
    with tempfile.TemporaryDirectory(prefix=".report-", dir=out) as staging:
        staged = Path(staging)
        for name in parts:
            (staged / name).write_text(files[name], encoding="utf-8")
        title, _, rest = files[REPORT_FILE].partition("\n")
        body = f"{title}\n{INVENTORY_PREFIX}{inventory}{INVENTORY_SUFFIX}\n{rest}"
        (staged / REPORT_FILE).write_text(body, encoding="utf-8")
        atomic_write(pending, json.dumps(sorted(owned | parts)))
        index.unlink(missing_ok=True)
        if csv is not None:
            path, text = csv
            path.parent.mkdir(parents=True, exist_ok=True)
            atomic_write(path, text)
        for name in sorted(owned - parts):
            (out / name).unlink(missing_ok=True)
        for name in parts:
            (staged / name).replace(out / name)
        (staged / REPORT_FILE).replace(index)
        pending.unlink()
