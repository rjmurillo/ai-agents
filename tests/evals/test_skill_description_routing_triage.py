"""Tests for evals/skill-description-routing/triage_eval.py (issue #7800)."""

from __future__ import annotations

import json
import os
import sys
from importlib.machinery import SourceFileLoader
from pathlib import Path
from types import ModuleType
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import pytest

from tests.lib.expectations import expect, expect_equal

# The repo indexes far more skills than this; fewer means the index read the wrong tree.
MIN_REAL_SKILLS = 10
EVAL_PATH = (
    Path(__file__).resolve().parents[2] / "evals" / "skill-description-routing" / "triage_eval.py"
)


def _load() -> ModuleType:
    name = "skill_description_routing_triage"
    module = ModuleType(name)
    module.__file__ = str(EVAL_PATH)
    SourceFileLoader(name, str(EVAL_PATH)).exec_module(module)
    return module


triage_eval = _load()


def test_summarize_counts_actions_and_expected_skill_positions() -> None:
    rows = [
        {
            "id": "a",
            "skill": "x",
            "action": "USE_EXISTING",
            "recommended": ["x", "y"],
            "trigger_path": False,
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
        {
            "id": "c",
            "skill": "x",
            "action": "CREATE_NEW",
            "recommended": [],
            "trigger_path": False,
            "skills_indexed": 3,
        },
    ]

    summary = triage_eval.summarize(rows)

    expect_equal(
        summary,
        {
            "queries": 3,
            "actions": {"CLARIFY": 1, "CREATE_NEW": 1, "USE_EXISTING": 1},
            "expected_first": 1,
            "expected_any": 2,
            "trigger_clarify": 1,
            "trigger_clarify_expected_first": 0,
            "skills_indexed": 3,
        },
    )


def test_summarize_handles_no_rows() -> None:
    expect_equal(triage_eval.summarize([])["skills_indexed"], 0)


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

    expect_equal(triage_eval.main(["--queries", str(queries), "--rows", str(rows_path)]), 0)

    summary = json.loads(capsys.readouterr().out)
    expect_equal(summary["queries"], 2)
    expect(summary["skills_indexed"] > MIN_REAL_SKILLS, str(summary))
    rows = [json.loads(line) for line in rows_path.read_text(encoding="utf-8").splitlines()]
    expect_equal([r["id"] for r in rows], ["neg", "pos"])
    expect_equal(rows[0]["action"], "CREATE_NEW")
    expect_equal(rows[1]["recommended"][:1], ["domain-design"])
    expect_equal(os.environ.get("HOME"), home_before)
    expect(rows[1]["trigger_path"], str(rows[1]))


def test_load_modules_returns_private_copies_and_restores_sys_modules() -> None:
    sentinel = ModuleType("triage_skill_request")
    original = sys.modules.get("triage_skill_request")
    sys.modules["triage_skill_request"] = sentinel
    try:
        _, triage = triage_eval.load_modules(triage_eval.REPO_ROOT)
        expect(triage is not sentinel, "load_modules returned the cached module")
        expect(hasattr(triage, "trigger_covering_skills"), "no trigger_covering_skills")
        expect(sys.modules["triage_skill_request"] is sentinel, "sys.modules was not restored")
    finally:
        if original is None:
            sys.modules.pop("triage_skill_request", None)
        else:
            sys.modules["triage_skill_request"] = original
