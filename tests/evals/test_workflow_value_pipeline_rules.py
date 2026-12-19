"""Tests for the round 2 pipeline rules: Codex model events, retried errors, unjudged rows."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from evals.workflow_value import wv_calibrate, wv_capture
from evals.workflow_value import wv_pipeline as pipe
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from pathlib import Path

    from evals.workflow_value.wv_types import Doc

TRACKS: Doc = {"tracks": {"t": {"rubric": [{"id": "r1", "text": "x"}]}}}


def _stream(*events: Doc) -> str:
    return "".join(json.dumps(event) + "\n" for event in events)


def _item(kind: str) -> Doc:
    return {"type": "item.completed", "item": {"type": kind, "command": "ls"}}


def test_a_codex_stream_with_only_a_command_item_counts_a_model_event() -> None:
    facts = wv_capture.parse_codex(_stream(_item("command_execution")))
    verify(facts.model_events >= 1)


def test_a_codex_stream_with_reasoning_only_counts_a_model_event() -> None:
    verify_equal(wv_capture.parse_codex(_stream(_item("reasoning"))).model_events, 1)


def test_a_codex_stream_with_only_an_error_item_counts_no_model_event() -> None:
    verify_equal(wv_capture.parse_codex(_stream(_item("error"))).model_events, 0)


def test_a_codex_stream_with_an_error_item_and_a_command_item_counts_one_model_event() -> None:
    facts = wv_capture.parse_codex(_stream(_item("error"), _item("command_execution")))
    verify_equal(facts.model_events, 1)


def test_an_empty_codex_stream_counts_no_model_event() -> None:
    verify_equal(wv_capture.parse_codex("").model_events, 0)


def test_a_later_completed_turn_clears_an_earlier_codex_error() -> None:
    failed = {"type": "error", "message": "stream dropped"}
    done = {"type": "turn.completed", "usage": {}}
    verify_equal(wv_capture.parse_codex(_stream(failed, done)).error, None)


def test_a_failed_turn_after_a_completed_turn_keeps_the_codex_error() -> None:
    failed = {"type": "turn.failed", "error": {"message": "quota"}}
    done = {"type": "turn.completed", "usage": {}}
    verify_equal(wv_capture.parse_codex(_stream(done, failed)).error, "quota")


def _record(*, void: str | None) -> Doc:
    record: Doc = {
        "run_id": "r1",
        "harness": "claude",
        "arm": "base",
        "fixture": "f",
        "track": "t",
        "rep": 1,
        "attempt": 1,
        "void": void,
        "facts": {},
        "checks": {},
        "observation": {},
    }
    return record


def _put(runs: Path, record: Doc) -> None:
    folder = runs / record["run_id"]
    folder.mkdir(parents=True)
    (folder / "record.json").write_text(json.dumps(record), encoding="utf-8")


def _rows(runs: Path, out: Path) -> int:
    return pipe.rows_command(runs, TRACKS, out)


def test_rows_marks_a_scored_attempt_with_no_judge_file_and_exits_one(tmp_path: Path) -> None:
    runs = tmp_path / "runs"
    _put(runs, _record(void=None))
    out = tmp_path / "rows.json"
    verify_equal(_rows(runs, out), 1)
    row = json.loads(out.read_text(encoding="utf-8"))
    verify_equal(row["judge_fault"], pipe.NOT_JUDGED)
    verify(not row["accepted"])


def test_rows_exits_zero_for_a_void_attempt_with_no_judge_file(tmp_path: Path) -> None:
    runs = tmp_path / "runs"
    _put(runs, _record(void="no model output"))
    out = tmp_path / "rows.json"
    verify_equal(_rows(runs, out), 0)
    verify_equal(json.loads(out.read_text(encoding="utf-8"))["judge_fault"], None)


def test_spread_with_no_min_accepted_is_an_input_error(tmp_path: Path) -> None:
    rows = tmp_path / "rows.jsonl"
    rows.write_text("", encoding="utf-8")
    proto = tmp_path / "protocol.json"
    proto.write_text(json.dumps({"band": {"lo": 0.667, "hi": 1.5}}), encoding="utf-8")
    argv = [
        "spread",
        "--rows",
        str(rows),
        "--size",
        "2",
        "--acceptance",
        "judged",
        "--protocol",
        str(proto),
    ]
    verify_equal(pipe.main([*argv, "--band", "0.667", "1.5"]), 2)


def test_the_pipeline_calibrate_wrapper_uses_the_calibrate_module() -> None:
    verify(pipe.calibration_cases is wv_calibrate.calibration_cases)
