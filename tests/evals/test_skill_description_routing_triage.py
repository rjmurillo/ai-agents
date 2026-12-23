"""Tests for evals/skill-description-routing/triage_eval.py (issue #7800)."""

from __future__ import annotations

import importlib.util
import json
import os
import sys
from pathlib import Path
from types import ModuleType

import pytest

EVAL_PATH = (
    Path(__file__).resolve().parents[2] / "evals" / "skill-description-routing" / "triage_eval.py"
)


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("skill_description_routing_triage", EVAL_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


triage_eval = _load()


def test_summarize_counts_actions_and_expected_skill_positions() -> None:
    rows = [
        {
            "id": "a",
            "skill": "x",
            "action": "USE_EXISTING",
            "recommended": ["x", "y"],
            "skills_indexed": 3,
        },
        {
            "id": "b",
            "skill": "x",
            "action": "CLARIFY",
            "recommended": ["y", "x"],
            "trigger_path": True,
            "skills_indexed": 3,
        },
        {"id": "c", "skill": "x", "action": "CREATE_NEW", "recommended": [], "skills_indexed": 3},
    ]

    summary = triage_eval.summarize(rows)

    assert summary == {
        "queries": 3,
        "actions": {"CLARIFY": 1, "CREATE_NEW": 1, "USE_EXISTING": 1},
        "expected_first": 1,
        "expected_any": 2,
        "trigger_clarify": 1,
        "trigger_clarify_expected_first": 0,
        "skills_indexed": 3,
    }


def test_summarize_handles_no_rows() -> None:
    assert triage_eval.summarize([])["skills_indexed"] == 0


def test_main_runs_on_this_checkout_and_writes_rows(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    home_before = os.environ.get("HOME")
    queries = tmp_path / "queries.json"
    queries.write_text(
        json.dumps(
            [
                {
                    "id": "neg",
                    "skill": None,
                    "query": "tune postgres autovacuum for a write heavy table",
                },
                {
                    "id": "pos",
                    "skill": "domain-design",
                    "query": (
                        "Design the schema for subscriptions around the business behaviors, "
                        "not plain CRUD; should cancellation be an explicit operation with history?"
                    ),
                },
            ]
        ),
        encoding="utf-8",
    )
    rows_path = tmp_path / "rows.jsonl"

    assert triage_eval.main(["--queries", str(queries), "--rows", str(rows_path)]) == 0

    summary = json.loads(capsys.readouterr().out)
    assert summary["queries"] == 2
    assert summary["skills_indexed"] > 10
    rows = [json.loads(line) for line in rows_path.read_text(encoding="utf-8").splitlines()]
    assert [r["id"] for r in rows] == ["neg", "pos"]
    assert rows[0]["action"] == "CREATE_NEW"
    assert rows[1]["recommended"][:1] == ["domain-design"]
    assert os.environ.get("HOME") == home_before
    assert rows[1]["trigger_path"] is True


def test_load_modules_returns_private_copies_and_restores_sys_modules() -> None:
    sentinel = object()
    original = sys.modules.get("triage_skill_request")
    sys.modules["triage_skill_request"] = sentinel  # type: ignore[assignment]
    try:
        _, triage = triage_eval.load_modules(triage_eval.REPO_ROOT)
        assert triage is not sentinel
        assert hasattr(triage, "trigger_covering_skills")
        assert sys.modules["triage_skill_request"] is sentinel
    finally:
        if original is None:
            sys.modules.pop("triage_skill_request", None)
        else:
            sys.modules["triage_skill_request"] = original
