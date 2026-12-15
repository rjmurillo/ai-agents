"""Shared helpers for the wv_score tests: the module under test and two row builders."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

REPO = Path(__file__).resolve().parents[2]
EVAL_DIR = REPO / "evals" / "workflow-value"


def _load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        f"workflow_value_score_{name}", EVAL_DIR / f"{name}.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses look the module up by name
    spec.loader.exec_module(module)
    return module


ws = _load("wv_score")


def row(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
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
    return base


def tc(accepted: int, low: int, high: int | None = None, missing: int = 0) -> Any:
    return ws.TrackCost(
        runs=max(accepted, 1) + missing,
        accepted=accepted,
        tokens_low=low,
        tokens_high=low if high is None else high,
        missing_usage=missing,
        dollars=None,
        rework_items=0,
        skill_started=0,
        seconds=0.0,
    )
