"""Shared constants and row builders for the split report tests."""

from __future__ import annotations

import itertools
import json
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from evals.workflow_value.wv_types import Doc
EVAL_DIR = Path(__file__).resolve().parents[2] / "evals" / "workflow_value"
SPLITS: Doc = json.loads((EVAL_DIR / "splits.json").read_text(encoding="utf-8"))
CFG: Doc = {
    "title": "Report",
    "arm_commit": "a1b2c3d4e5f60718293a4b5c6d7e8f9012345678",
    "reps": 1,
    "max_attempts": 3,
    "max_infra_attempts": 10,
    "band": {"lo": 0.8, "hi": 1.25, "min_accepted": 1, "count_alpha": 0.001},
    "harnesses": {
        "claude": {"model": "m1", "arms": ["base", "toolkit", "aa"]},
        "codex": {"model": "m2", "arms": ["base", "toolkit", "aa"]},
    },
}


# Tokens per run: (harness, arm, track). review-pr and triage-pr-comments carry the
# judgment tag. babysit-pr carries the procedure tag.
TOKENS = {
    ("claude", "base", "review-pr"): 400,
    ("claude", "base", "triage-pr-comments"): 400,
    ("claude", "base", "babysit-pr"): 100,
    ("claude", "toolkit", "review-pr"): 100,
    ("claude", "toolkit", "triage-pr-comments"): 100,
    ("claude", "toolkit", "babysit-pr"): 300,
    ("claude", "aa", "review-pr"): 400,
    ("claude", "aa", "triage-pr-comments"): 420,
    ("claude", "aa", "babysit-pr"): 100,
    ("codex", "base", "review-pr"): 200,
    ("codex", "base", "babysit-pr"): 200,
    ("codex", "toolkit", "review-pr"): 210,
    ("codex", "toolkit", "babysit-pr"): 50,
    ("codex", "aa", "review-pr"): 200,
    ("codex", "aa", "babysit-pr"): 200,
}


def _row(key: tuple[str, str, str], tokens: int) -> Doc:
    harness, arm, track = key
    return {
        "harness": harness,
        "requested_model": CFG["harnesses"][harness]["model"],
        "arm": arm,
        "track": track,
        "fixture": "csvmerge",
        "rep": 1,
        "attempt": 1,
        "run_id": "-".join(key),
        "tokens": tokens,
        "accepted": True,
        "void": None,
        "checks": {"deliverable_exists": True},
        "judge": {},
        "rework_items": 0,
        "started_skills": [],
        "elapsed_s": 1.0,
        "cost_usd": None,
        **({"provider_tokens": tokens} if harness == "codex" else {}),
    }


def _rows() -> list[Doc]:
    rows = list(itertools.starmap(_row, TOKENS.items()))
    failed = _row(("claude", "base", "review-pr"), 0)
    failed.update(
        fixture="ratelimit",
        accepted=False,
        checks={"deliverable_exists": False},
        judge={"finds_d2": False},
    )
    return [*rows, failed]
