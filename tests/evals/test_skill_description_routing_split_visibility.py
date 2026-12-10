"""Visibility split tests for evals/skill-description-routing/split_visibility.py."""

from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from tests.require_support import require_equal as _verify_equal

if TYPE_CHECKING:
    from types import ModuleType

Entries = dict[str, bool]
Cell = dict[str, Entries]
Arms = dict[str, dict[str, Cell]]

REPO = Path(__file__).resolve().parents[2]
EVAL_DIR = REPO / "evals" / "skill-description-routing"


def _load() -> ModuleType:
    before = list(sys.path)
    sys.path.insert(0, str(EVAL_DIR))
    try:
        return importlib.import_module("split_visibility")
    finally:
        sys.path[:] = before


split = _load()


def _row(arm: str, outcome: str, budget: int | None = None) -> dict[str, str | int | None]:
    return {
        "model": "claude-sonnet-5-5",
        "arm": arm,
        "id": "q1",
        "skill": "alpha",
        "outcome": outcome,
        "char_budget": budget,
    }


def _visibility() -> dict[str, Arms]:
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

    by_arm = report["by_arm_visibility"]
    _verify_equal(report["scored_pairs"], 1)
    _verify_equal(by_arm["before"]["description"]["correct_rate"], pytest.approx(1.0))
    _verify_equal(by_arm["after"]["name_only"]["correct_rate"], pytest.approx(0.0))
    pair = report["by_pair_visibility"]["before_only_description"]
    _verify_equal(pair["before"]["correct"], 1)
    _verify_equal(pair["after"]["wrong"], 1)


def test_split_file_rejects_mixed_caps(tmp_path: Path) -> None:
    path = tmp_path / "rows.jsonl"
    rows = [_row("before", "correct"), _row("before", "correct", budget=80000)]
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")

    with pytest.raises(ValueError, match="mixes models or caps"):
        split.split_file(str(path), [], _visibility())
