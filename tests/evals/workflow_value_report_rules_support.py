"""Shared constants and helpers for the report rule tests: protocol, stamp, render."""

from __future__ import annotations

import json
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


# The tests pin their own band and status, so a new registered band or the freeze does not
# change what they prove.
CFG: Doc = {
    **json.loads((EVAL_DIR / "protocol.json").read_text(encoding="utf-8")),
    "band": {"lo": 0.667, "hi": 1.5, "min_accepted": 5, "count_alpha": 0.001},
    "status": "draft",
}
TASKS: Doc = json.loads((EVAL_DIR / "tasks.json").read_text(encoding="utf-8"))
SPLITS: Doc = json.loads((EVAL_DIR / "splits.json").read_text(encoding="utf-8"))
BAND = wv_score.band_of(CFG)
EXPECTED = len(wv_score.expected_slots(CFG, TASKS))
TAIL = "are filled; 0 of them are void at the attempt limit and count as not accepted."
STAMP = wv_report_notes.Stamp(None, "2026-12-15")
ANCHOR = f"(at {CFG['arm_commit'][:10]}, 2026-12-15)"
JUDGE_FAULTS = 9


def _complete() -> list[Doc]:
    return [_run(slot) for slot in wv_score.expected_slots(CFG, TASKS)]


def _render(rows: list[Doc], cfg: Doc | None = None) -> str:
    return wv_report.render(rows, wv_report_notes.with_stamp(cfg or CFG, STAMP), TASKS, {}, SPLITS)


def _section(text: str, heading: str) -> str:
    return text.split(heading, 1)[1].split("\n## ", 1)[0]


def _line(text: str, start: str) -> str:
    return next(line for line in text.splitlines() if line.startswith(start))
