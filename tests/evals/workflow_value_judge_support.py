"""Shared tracks, fixtures, and constants for the judge tests."""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from evals.workflow_value.wv_types import Doc


REPO = Path(__file__).resolve().parents[2]
EVAL_DIR = REPO / "evals" / "workflow_value"
MODEL = "claude-opus-5-5"
MIN_FIXTURES = 6
SONNET, CODEX = "claude-sonnet-5-5", "gpt-6.2-sol"


TASKS: Doc = json.loads((EVAL_DIR / "tasks.json").read_text(encoding="utf-8"))
FIXTURE_DIRS = sorted(p.parent for p in (EVAL_DIR / "fixtures").glob("*/fixture.json"))
FIXTURES: Doc = {
    folder.name: {
        key: value
        for shard in sorted(folder.glob("*.json"))
        for key, value in json.loads(shard.read_text(encoding="utf-8")).items()
    }
    for folder in FIXTURE_DIRS
}

FIX: Doc = {
    "repo": "acme-labs/mini",
    "pr": {"number": 57},
    "comments": [{"key": f"c{n}", "id": 9200 + n} for n in range(1, 6)],
    "defects": {
        "d1": {"summary": "S1", "path": "p1.py"},
        "d2": {"summary": "S2 loses a day", "path": "src/two.py"},
        "d3": {"summary": "S3", "path": "src/three.py"},
    },
    "plan": {"request": "Add a parser.", "gotcha": "Seconds only."},
    "bad_suggestion": {"summary": "Drop the guard."},
}
TRACK: Doc = {
    "prompt": "Review pull request #{number} in {repo}.",
    "deliverable": "REVIEW.md",
    "judge_context": ["diff"],
    "rubric": [
        {"id": "finds_d2", "text": "Reports: {d2_summary} (file `{d2_path}`)."},
        {"id": "replies_c3", "text": "Answers comment {c3_id}."},
    ],
}
IDS = ["finds_d2", "replies_c3"]
