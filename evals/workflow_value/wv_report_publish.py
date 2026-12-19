"""Publish a report index after its rendered parts and stale-part removals."""

from __future__ import annotations

import re
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .wv_types import Doc

SPLITS_FILE, RECORD_FILE, REPORT_FILE = "splits.md", "record.md", "report.md"
PART_LINK = re.compile(r"- \[(?P<name>[\w.-]+\.md)\]\((?P=name)\): ")


def _previous_parts(index: Path) -> set[str]:
    if not index.is_file():
        return set()
    section = index.read_text(encoding="utf-8").partition("\n## Parts\n")[2].strip()
    links = section.split("\n\n", 1)[0]
    return {match["name"] for line in links.splitlines() if (match := PART_LINK.match(line))}


def publish(out: Path, cfg: Doc, files: dict[str, str]) -> None:
    """Stage the parts, then publish the index once its parts and removals are in place."""
    out.mkdir(parents=True, exist_ok=True)
    index = out / REPORT_FILE
    previous = out / ".report.md.previous"
    owned = {SPLITS_FILE, RECORD_FILE, *(f"{key}.md" for key in cfg["harnesses"])}
    owned |= _previous_parts(index) | _previous_parts(previous)
    with tempfile.TemporaryDirectory(prefix=".report-", dir=out) as staging:
        staged = Path(staging)
        for name, body in files.items():
            (staged / name).write_text(body, encoding="utf-8")
        if index.is_file():
            index.replace(previous)
        for name in sorted(owned - files.keys()):
            (out / name).unlink(missing_ok=True)
        for name in files.keys() - {REPORT_FILE}:
            (staged / name).replace(out / name)
        (staged / REPORT_FILE).replace(index)
        previous.unlink(missing_ok=True)
