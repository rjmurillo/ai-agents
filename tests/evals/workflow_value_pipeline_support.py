"""Shared records and folder helpers for the pipeline fix tests."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from evals.workflow_value import wv_judge as judge

if TYPE_CHECKING:
    from pathlib import Path

    from evals.workflow_value.wv_types import Doc, Json


MODEL = "claude-sonnet-5-5"
CODEX = "gpt-5.5"


TRACKS: Doc = {"tracks": {"t": {"rubric": [{"id": "i1"}]}}}
GOOD: Doc = {"items": {"i1": True}, "fault": "", "attempts": 1, "notes": ""}
FAULT: Doc = {"items": None, "fault": "judge call timed out", "attempts": 3, "notes": ""}
NO_DELIVERABLE: Doc = {"items": None, "fault": judge.NO_DELIVERABLE, "attempts": 0, "notes": ""}


def _put(runs: Path, name: str, record: Doc | None, stored: Doc | None = None) -> Path:
    folder = runs / name
    folder.mkdir(parents=True)
    if record is not None:
        (folder / "record.json").write_text(json.dumps(record), encoding="utf-8")
    if stored is not None:
        (folder / "judge.json").write_text(json.dumps(stored), encoding="utf-8")
    return folder


def _scored(run_id: str, **over: Json) -> Doc:
    base: Doc = {
        "run_id": run_id,
        "harness": "claude",
        "arm": "base",
        "fixture": "f",
        "track": "t",
        "rep": 1,
        "attempt": 1,
        "void": None,
        "requested_model": MODEL,
        "checks": {"c": True},
        "facts": {"session": f"s-{run_id}", "served_models": [MODEL], "error": None},
        "observation": {"deliverable": "text"},
    }
    return {**base, **over}
