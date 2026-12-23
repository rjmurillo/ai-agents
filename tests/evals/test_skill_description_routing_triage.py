"""Tests for evals/skill-description-routing/triage_eval.py (issue #7800)."""

from __future__ import annotations

import importlib.util
import json
import os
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
                    "skill": "merge-resolver",
                    "query": "My rebase stopped with conflict markers in session logs and a "
                    "config file; fix them based on what each side was trying to do.",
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
    assert rows[1]["recommended"][:1] == ["merge-resolver"]
    assert os.environ.get("HOME") == home_before
