"""Tests for the digest that wv_calibrate.py stores with each calibration result.

A stored result is reused only when its digest matches the rubric, the judge
model and effort, the judge prompt, and the deliverable of the case. No test
starts a model.
"""

from __future__ import annotations

import hashlib
import json
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import wv_calibrate, wv_fixture, wv_judge
from evals.workflow_value.wv_records import stored_judge
from tests.evals.workflow_value_judge_support import FIX, TRACK
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from pathlib import Path

    from evals.workflow_value.wv_types import Doc, Json

TASKS: Doc = {"pilot_fixtures": [], "scored_fixtures": ["a"], "tracks": {"t": TRACK}}
CFG: Doc = {"judge": {"model": "m1", "effort": "high", "max_attempts": 3}}
PASS: Doc = {"items": {"finds_d2": True, "replies_c3": True}, "fault": "", "attempts": 1}


class Run:
    """One calibrate call with a fake judge that records the cases it was asked to judge."""

    def __init__(self, runs: Path) -> None:
        self._runs = runs
        self.seen: list[str] = []

    def __call__(self, tasks: Doc = TASKS, cfg: Doc = CFG) -> list[str]:
        def judge(_folder: Path, case: Doc, _tasks: Doc, _cfg: Doc) -> Doc:
            self.seen.append(case["run_id"])
            return {**PASS, "items": {"finds_d2": case["kind"] == "ref", "replies_c3": True}}

        self.seen.clear()
        return wv_calibrate.calibrate(self._runs, tasks, cfg, 1, judge)


@pytest.fixture
def run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Run:
    reference = {"REVIEW.md": ["The reference text."]}
    monkeypatch.setattr(wv_fixture, "load", lambda _name: {**FIX, "reference": reference})
    monkeypatch.setattr(wv_fixture, "tree", lambda _fixture, _stage: {})
    return Run(tmp_path)


def test_the_first_pass_judges_every_case_and_stores_a_digest(run: Run, tmp_path: Path) -> None:
    run()
    verify_equal(sorted(run.seen), ["a-t-ref", "a-t-swap"])
    for name in run.seen:
        case = {
            "track": "t",
            "fixture": "a",
            "observation": {"deliverable": "The reference text.\n"},
        }
        stored = stored_judge(tmp_path / name)
        verify(stored is not None)
        verify_equal((stored or {}).get("digest"), wv_calibrate.judged_digest(case, TASKS, CFG))


def test_the_same_inputs_reuse_every_stored_result(run: Run) -> None:
    first = run()
    run()
    verify_equal(run.seen, [])
    verify_equal(run(), first)


def test_a_changed_rubric_judges_again(run: Run) -> None:
    run()
    first, second = TRACK["rubric"]
    track = {**TRACK, "rubric": [{**first, "text": "Reports something else."}, second]}
    tasks = {**TASKS, "tracks": {"t": track}}
    run(tasks)
    verify_equal(sorted(run.seen), ["a-t-ref", "a-t-swap"])


def test_a_changed_judge_model_or_effort_judges_again(run: Run) -> None:
    run()
    run(cfg={"judge": {**CFG["judge"], "model": "m2"}})
    verify_equal(sorted(run.seen), ["a-t-ref", "a-t-swap"])
    run(cfg={"judge": {**CFG["judge"], "model": "m2"}})
    verify_equal(run.seen, [])
    run(cfg={"judge": {**CFG["judge"], "model": "m2", "effort": "low"}})
    verify_equal(sorted(run.seen), ["a-t-ref", "a-t-swap"])


def test_a_changed_deliverable_judges_again(run: Run, monkeypatch: pytest.MonkeyPatch) -> None:
    run()
    other = {"REVIEW.md": ["A different reference."]}
    monkeypatch.setattr(wv_fixture, "load", lambda _name: {**FIX, "reference": other})
    run()
    verify_equal(sorted(run.seen), ["a-t-ref", "a-t-swap"])


def test_a_changed_judge_prompt_judges_again(run: Run, monkeypatch: pytest.MonkeyPatch) -> None:
    run()
    monkeypatch.setattr(wv_judge, "SYSTEM", "You grade one deliverable in a new way.")
    run()
    verify_equal(sorted(run.seen), ["a-t-ref", "a-t-swap"])
    monkeypatch.setattr(wv_judge, "build_prompt", lambda *_args: "another prompt")
    run()
    verify_equal(sorted(run.seen), ["a-t-ref", "a-t-swap"])


def test_a_stored_result_with_no_digest_judges_again(run: Run, tmp_path: Path) -> None:
    for name in ("a-t-ref", "a-t-swap"):
        (tmp_path / name).mkdir()
        (tmp_path / name / "judge.json").write_text(json.dumps(PASS), encoding="utf-8")
    run()
    verify_equal(sorted(run.seen), ["a-t-ref", "a-t-swap"])
    run()
    verify_equal(run.seen, [])


def test_a_stored_fault_with_a_matching_digest_judges_again(run: Run, tmp_path: Path) -> None:
    run()
    stored = json.loads((tmp_path / "a-t-ref" / "judge.json").read_text(encoding="utf-8"))
    fault: Json = {**stored, "items": None, "fault": "judge call timed out"}
    (tmp_path / "a-t-ref" / "judge.json").write_text(json.dumps(fault), encoding="utf-8")
    run()
    verify_equal(run.seen, ["a-t-ref"])


@pytest.mark.usefixtures("run")
def test_the_digest_is_a_stable_sha256_that_depends_on_the_deliverable() -> None:
    case: Doc = {"track": "t", "fixture": "a", "observation": {"deliverable": "one\n"}}
    other: Doc = {**case, "observation": {"deliverable": "two\n"}}
    digest = wv_calibrate.judged_digest(case, TASKS, CFG)
    verify_equal(digest, wv_calibrate.judged_digest(case, TASKS, CFG))
    verify_equal(len(digest), len(hashlib.sha256(b"").hexdigest()))
    verify(set(digest) <= set("0123456789abcdef"))
    verify(digest != wv_calibrate.judged_digest(other, TASKS, CFG))
