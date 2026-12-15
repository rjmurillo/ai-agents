"""Tests for the rubric calibration of wv_pipeline.py and wv_calibrate.py.

No test starts a model.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import wv_fixture, wv_judge
from evals.workflow_value import wv_pipeline as pipeline
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from pathlib import Path

    from evals.workflow_value.wv_types import Doc, Json


TASKS: Doc = {
    "pilot_fixtures": ["p"],
    "scored_fixtures": ["a", "b"],
    "tracks": {
        "t1": {"deliverable": "ONE.md", "rubric": [{"id": "r1", "text": "x"}]},
        "t2": {"deliverable": "TWO.md", "rubric": [{"id": "r2", "text": "y"}]},
    },
}


def fixture(name: str) -> Doc:
    return {"name": name, "reference": {"ONE.md": [f"{name} one"], "TWO.md": [f"{name} two"]}}


@pytest.fixture
def fixtures(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(wv_fixture, "load", fixture)
    monkeypatch.setattr(wv_fixture, "tree", lambda _fixture, _stage: {})
    monkeypatch.setattr(wv_judge, "build_prompt", lambda *_args: "prompt")


@pytest.mark.usefixtures("fixtures")
def test_calibration_cases_pair_each_reference_with_the_next_fixture():
    cases = pipeline.calibration_cases(TASKS, ["p", "a", "b"])
    verify_equal(len(cases), 3 * 2 * 2)
    by_id = {case["run_id"]: case for case in cases}
    verify_equal(by_id["p-t1-ref"]["observation"]["deliverable"], "p one\n")
    verify_equal(by_id["p-t1-swap"]["observation"]["deliverable"], "a one\n")
    verify_equal(by_id["b-t2-swap"]["observation"]["deliverable"], "p two\n")
    verify_equal(
        by_id["a-t2-ref"],
        {
            "run_id": "a-t2-ref",
            "fixture": "a",
            "track": "t2",
            "kind": "ref",
            "observation": {"deliverable": "a two\n"},
        },
    )


def run_calibrate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, verdict: Json
) -> tuple[list[str], list[str]]:
    seen: list[str] = []

    def fake(folder: Path, record: Doc, _tasks: Json, _cfg: Json) -> Doc:
        seen.append(record["run_id"])
        result = verdict(record)
        (folder / "judge.json").write_text(json.dumps(result), encoding="utf-8")
        return dict(result)

    monkeypatch.setattr(pipeline, "judge_one", fake)
    return pipeline.calibrate(tmp_path, TASKS, {}, 2), seen


@pytest.mark.usefixtures("fixtures")
def test_calibrate_passes_when_references_pass_and_swaps_fail(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    def verdict(record: Doc) -> Doc:
        rubric_id = "r1" if record["track"] == "t1" else "r2"
        return {"items": {rubric_id: record["kind"] == "ref"}, "fault": ""}

    wrong, seen = run_calibrate(tmp_path, monkeypatch, verdict)
    verify_equal(wrong, [])
    verify_equal(len(seen), 12)


@pytest.mark.usefixtures("fixtures")
def test_calibrate_names_a_failed_reference_a_passed_swap_and_a_judge_fault(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    def verdict(record: Doc) -> Doc:
        if record["run_id"] == "a-t1-ref":
            return {"items": {"r1": False}, "fault": ""}
        if record["run_id"] == "b-t2-swap":
            return {"items": {"r2": True}, "fault": ""}
        if record["run_id"] == "p-t1-ref":
            return {"items": None, "fault": "judge call timed out"}
        rubric_id = "r1" if record["track"] == "t1" else "r2"
        return {"items": {rubric_id: record["kind"] == "ref"}, "fault": ""}

    wrong, _ = run_calibrate(tmp_path, monkeypatch, verdict)
    verify_equal(
        sorted(wrong),
        [
            "a-t1-ref: reference fails ['r1']",
            "b-t2-swap: a wrong deliverable passes every item",
            "p-t1-ref: judge fault: judge call timed out",
        ],
    )


@pytest.mark.usefixtures("fixtures")
def test_calibrate_reuses_a_stored_verdict(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    def verdict(record: Doc) -> Doc:
        rubric_id = "r1" if record["track"] == "t1" else "r2"
        return {"items": {rubric_id: record["kind"] == "ref"}, "fault": ""}

    run_calibrate(tmp_path, monkeypatch, verdict)
    wrong, seen = run_calibrate(tmp_path, monkeypatch, verdict)
    verify_equal(wrong, [])
    verify_equal(seen, [])
