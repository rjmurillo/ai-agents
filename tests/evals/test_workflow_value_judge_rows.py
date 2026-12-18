"""Tests for the rows that wv_pipeline.py builds from run folders and judge results.

No live call, no network.
"""

from __future__ import annotations

import copy
import json
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import wv_pipeline as pipe
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from pathlib import Path

    from evals.workflow_value.wv_types import Doc, Json

from tests.evals.workflow_value_judge_support import SONNET

# wv_pipeline: judge faults and row building over run folders.
FACTS = {"session": "s", "served_models": [SONNET], "started_skills": ["pr"], "tokens": 166,
         "agent_calls": ["a", "b"], "skill_calls": [{"skill": "pr", "ok": True, "result": "x"}],
         "turns": 3, "tool_calls": 5, "cost_usd": 0.1}  # fmt: skip
RECORD: Doc = {
    "run_id": "r", "harness": "claude", "arm": "toolkit", "fixture": "duration",
    "track": "plan-feature", "rep": 1, "attempt": 1, "void": None, "timed_out": False,
    "isolation_hit": False, "requested_model": SONNET, "elapsed_s": 2.0, "checks": {"c": True},
    "facts": FACTS,
    "observation": {"deliverable": "text", "writes": ["w"], "unsupported_calls": []},
}  # fmt: skip
ROW_TASKS = {"tracks": {"plan-feature": {"rubric": [{"id": "i1"}, {"id": "i2"}]}}}
GOOD = {"items": {"i1": True, "i2": True}, "fault": "", "attempts": 1}


def _rec(**over: Json) -> Doc:
    return {**copy.deepcopy(RECORD), **over}


def _put(runs: Path, name: str, record: Doc, judge: Json = None) -> Path:
    folder = runs / name
    folder.mkdir(parents=True)
    (folder / "record.json").write_text(json.dumps(record), encoding="utf-8")
    if judge is not None:
        (folder / "judge.json").write_text(json.dumps(judge), encoding="utf-8")
    return folder


def _row(tmp_path: Path, record: Doc, judge: Json = GOOD) -> Json:
    return pipe.build_row(_put(tmp_path, "run", record, judge), record, ROW_TASKS)


def test_clean_run_with_every_item_passing_is_accepted(tmp_path: Path) -> None:
    row = _row(tmp_path, _rec())
    verify_equal((row["accepted"], row["rework_items"], row["judge_fault"]), (True, 0, None))
    verify_equal(row["judge"], {"i1": True, "i2": True})
    verify_equal(row["skill_calls"], [{"skill": "pr", "ok": True}])
    verify_equal((row["agent_calls"], row["forge_writes"], row["unsupported_calls"]), (2, 1, 0))
    verify_equal([row[k] for k in ("tokens", "turns", "tool_calls", "elapsed_s")], [166, 3, 5, 2.0])


@pytest.mark.parametrize("over", [{"void": "x"}, {"timed_out": True}, {"isolation_hit": True}])
def test_never_accepted(tmp_path: Path, over: Doc) -> None:
    row = _row(tmp_path, _rec(**over))
    verify_equal((row["accepted"], row["rework_items"]), (False, 0))  # every item still passed


def test_missing_judge_failed_item_failed_check_and_fault(tmp_path: Path) -> None:
    row = _row(tmp_path / "a", _rec(), judge=None)
    verify_equal((row["accepted"], row["rework_items"], row["judge"]), (False, 2, None))
    item = {"items": {"i1": True, "i2": False}, "fault": "", "attempts": 1}
    verify_equal(_row(tmp_path / "b", _rec(), item)["rework_items"], 1)
    bad = _row(tmp_path / "c", _rec(checks={"a": False, "b": True}))
    verify_equal((bad["accepted"], bad["rework_items"]), (False, 1))
    verify_equal(_row(tmp_path / "d", _rec(checks={}))["accepted"], expected=False)
    fault = {"items": None, "fault": "judge output is not JSON", "attempts": 3}
    verify_equal(_row(tmp_path / "e", _rec(), fault)["judge_fault"], fault["fault"])


def test_write_rows_writes_one_json_line_per_record(tmp_path: Path) -> None:
    runs = tmp_path / "runs"
    _put(runs, "a", _rec(run_id="a"), GOOD)
    _put(runs, "b", _rec(run_id="b"))
    _put(runs, "c", {"run_id": "c", "void": "setup failed: x", "attempt": 1})
    out = tmp_path / "deep" / "runs.jsonl"
    verify_equal(pipe.write_rows(runs, ROW_TASKS, out), 2)
    rows = [json.loads(x) for x in out.read_text(encoding="utf-8").splitlines()]
    verify_equal([(r["run_id"], r["accepted"]) for r in rows], [("a", True), ("b", False)])


def test_gated_ignores_a_failed_rubric_item_and_a_missing_judge(tmp_path: Path) -> None:
    item = {"items": {"i1": True, "i2": False}, "fault": "", "attempts": 1}
    failed = _row(tmp_path / "a", _rec(), item)
    verify_equal((failed["accepted"], failed["gated"]), (False, True))
    unjudged = _row(tmp_path / "b", _rec(), judge=None)
    verify_equal((unjudged["accepted"], unjudged["gated"]), (False, True))


@pytest.mark.parametrize(
    "over",
    [{"void": "x"}, {"timed_out": True}, {"isolation_hit": True}, {"checks": {"c": False}}],
)
def test_gated_needs_a_clean_run_and_every_check(tmp_path: Path, over: Doc) -> None:
    verify(not _row(tmp_path, _rec(**over))["gated"])


def test_a_setup_failure_is_not_gated(tmp_path: Path) -> None:
    record = {k: v for k, v in _rec(void="setup failed").items() if k != "facts"}
    verify(not _row(tmp_path, record, judge=None)["gated"])
