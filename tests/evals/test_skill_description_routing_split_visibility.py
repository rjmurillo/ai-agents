"""Visibility split tests for evals/skill-description-routing/split_visibility.py."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

REPO = Path(__file__).resolve().parents[2]
EVAL_DIR = REPO / "evals" / "skill-description-routing"


def _load() -> ModuleType:
    before = list(sys.path)
    sys.path.insert(0, str(REPO / "scripts" / "eval"))
    try:
        spec = importlib.util.spec_from_file_location(
            "skill_description_routing_split_visibility", EVAL_DIR / "split_visibility.py"
        )
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path[:] = before


split = _load()


def _row(arm: str, outcome: str, budget: int | None = None) -> dict[str, Any]:
    return {
        "model": "claude-sonnet-5-5",
        "arm": arm,
        "id": "q1",
        "skill": "alpha",
        "outcome": outcome,
        "char_budget": budget,
    }


def _visibility() -> dict[str, Any]:
    return {
        "arms": {
            arm: {"default": {"entries": {"alpha": arm == "before"}}} for arm in ("before", "after")
        }
    }


def test_split_file_groups_rows_by_arm_and_pair_visibility(tmp_path: Path) -> None:
    path = tmp_path / "rows.jsonl"
    rows = [_row("before", "correct"), _row("after", "wrong")]
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")

    report = split.split_file(
        str(path), [{"id": "q1", "skill": "alpha", "kind": "verbatim", "query": "x"}], _visibility()
    )

    assert report["scored_pairs"] == 1
    assert report["by_arm_visibility"]["before"]["description"]["correct_rate"] == 1.0
    assert report["by_arm_visibility"]["after"]["name_only"]["correct_rate"] == 0.0
    pair = report["by_pair_visibility"]["before_only_description"]
    assert pair["before"]["correct"] == 1
    assert pair["after"]["wrong"] == 1


def test_split_file_rejects_mixed_caps(tmp_path: Path) -> None:
    path = tmp_path / "rows.jsonl"
    rows = [_row("before", "correct"), _row("before", "correct", budget=80000)]
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")

    with pytest.raises(ValueError, match="mixes models or caps"):
        split.split_file(str(path), [], _visibility())
