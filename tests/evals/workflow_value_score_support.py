"""Shared helpers for the wv_score tests: two row builders."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from evals.workflow_value import wv_score as ws

if TYPE_CHECKING:
    from evals.workflow_value.wv_types import Doc, Json

REPO = Path(__file__).resolve().parents[2]
EVAL_DIR = REPO / "evals" / "workflow_value"


def row(**overrides: Json) -> Doc:
    base: Doc = {
        "harness": "claude",
        "arm": "base",
        "fixture": "f1",
        "track": "t1",
        "rep": 1,
        "attempt": 1,
        "void": False,
        "tokens": 100,
        "cost_usd": 0.5,
        "accepted": True,
        "rework_items": 0,
        "started_skills": [],
        "elapsed_s": 1.0,
    }
    base.update(overrides)
    if base["harness"] == "codex":  # a Codex row is priced by its provider count (rule 4.2)
        base.setdefault("provider_tokens", base["tokens"])
    return base


def tc(
    accepted: int,
    low: int,
    high: int | None = None,
    missing: int = 0,
    *,
    runs: int | None = None,
) -> ws.TrackCost:
    """Build a track cost. `runs` states the cell size when a test needs one.

    Returns:
        The track cost. Without `runs` the cell has `max(accepted, 1) + missing` runs.
    """
    return ws.TrackCost(
        runs=runs if runs is not None else max(accepted, 1) + missing,
        accepted=accepted,
        tokens_low=low,
        tokens_high=high if high is not None else low,
        missing_usage=missing,
        dollars=None,
        rework_items=0,
        skill_started=0,
        seconds=0.0,
    )


BAND = ws.Band(0.8, 1.25)
TRACKS = ["t1", "t2"]
