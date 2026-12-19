"""Shared constants and helpers for the report boundary tests: protocol, stamp, render."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import TYPE_CHECKING

from evals.workflow_value import (
    wv_report,
    wv_report_notes,
    wv_score,
)
from tests.evals.workflow_value_support import report_row as _run

if TYPE_CHECKING:
    from evals.workflow_value.wv_types import Doc
EVAL_DIR = Path(__file__).resolve().parents[2] / "evals" / "workflow_value"


# The tests set the status themselves, so the freeze of the real protocol does not change them.
_LIVE: Doc = json.loads((EVAL_DIR / "protocol.json").read_text(encoding="utf-8"))
DRAFT: Doc = {**{k: v for k, v in _LIVE.items() if k != "frozen"}, "status": "draft"}
FROZEN: Doc = {**DRAFT, "status": "frozen"}
TASKS: Doc = json.loads((EVAL_DIR / "tasks.json").read_text(encoding="utf-8"))
SPLITS: Doc = json.loads((EVAL_DIR / "splits.json").read_text(encoding="utf-8"))
FREEZE = "0123456789abcdef0123456789abcdef01234567"
DATE = "2026-12-15"
STAMP = wv_report_notes.Stamp(FREEZE, DATE)
SHA_AND_DATE = re.compile(r"\(at [0-9a-f]{10}, \d{4}-\d{2}-\d{2}\)")
NOT_COMPLETE = "The run is not complete. The stopping rule gives no verdict before completion."


def _complete() -> list[Doc]:
    return [_run(slot) for slot in wv_score.expected_slots(DRAFT, TASKS)]


def _render(rows: list[Doc], cfg: Doc = DRAFT) -> str:
    stamped = wv_report_notes.with_stamp(cfg, STAMP)
    return wv_report.render(rows, stamped, TASKS, {"summary": "SUMMARY NOTE"}, SPLITS)


def _line(text: str, start: str) -> str:
    return next(line for line in text.splitlines() if line.startswith(start))
