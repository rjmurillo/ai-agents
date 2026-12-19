"""Tests for the A/A spread report of wv_pipeline.py and the judge notes of wv_judge.py.

No test starts a model.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import wv_judge as judge
from evals.workflow_value import wv_pipeline as pipeline
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from pathlib import Path

    from evals.workflow_value.wv_types import Doc, Json


def row(**overrides: Json) -> Doc:
    base: Doc = {
        "harness": "claude",
        "arm": "base",
        "fixture": "f1",
        "track": "t1",
        "rep": 1,
        "attempt": 1,
        "void": None,
        "tokens": 100,
        "accepted": True,
    }
    return {**base, **overrides}


def test_spread_report_uses_one_arm_keeps_void_runs_and_splits_harnesses():
    rows = [
        row(rep=1),
        row(rep=2),
        row(rep=3, void="foreign model", tokens=9000, accepted=False),
        row(arm="toolkit", tokens=5000),
        row(harness="codex", track="t2", tokens=70),
    ]
    report = pipeline.spread_report(
        rows, "base", pipeline.Resample(size=2, draws=30, seed=5), "judged"
    )
    verify_equal(sorted(report), ["claude", "codex"])
    cell = report["claude"]["t1"]
    verify_equal(cell["pool"], 3)
    verify_equal(cell["accepted"], 2)
    verify("ratios" not in cell)
    verify(max(cell["quantiles"].values()) > 1.0)  # the void run costs 9000 against 100
    verify_equal(sorted(cell["quantiles"]), sorted(str(q) for q in pipeline.SPREAD_QUANTILES))
    verify_equal(report["codex"]["t2"]["pool"], 1)


def test_spread_report_scores_only_the_last_attempt_of_a_slot():
    rows = [row(attempt=1, void="harness fault", tokens=1), row(attempt=2, tokens=300)]
    cell = pipeline.spread_report(
        rows, "base", pipeline.Resample(size=1, draws=5, seed=1), "judged"
    )["claude"]["t1"]
    verify_equal(cell["pool"], 1)


def test_spread_report_with_no_run_of_the_arm_is_empty():
    sample = pipeline.Resample(size=2, draws=5, seed=1)
    verify_equal(pipeline.spread_report([row(arm="toolkit")], "base", sample, "judged"), {})


def call_output(reply: str) -> str:
    return json.dumps({"result": reply})


@pytest.mark.parametrize(
    ("stdout", "expected"),
    [
        (call_output('{"items": {"a": false}, "notes": "a: no cause given"}'), "a: no cause given"),
        (call_output('Here: {"items": {"a": true}, "notes": ""} done'), ""),
        (call_output('{"items": {"a": true}}'), ""),
        (call_output('{"items": {"a": true}, "notes": 7}'), ""),
        (call_output("no object here"), ""),
        (call_output("{broken"), ""),
        ("not json", ""),
        ("[1, 2]", ""),
    ],
)
def test_reply_notes(stdout: str, expected: str):
    verify_equal(judge.reply_notes(stdout), expected)


def test_reply_notes_is_cut_to_600_characters():
    stdout = call_output(json.dumps({"items": {}, "notes": "n" * 900}))
    verify_equal(judge.reply_notes(stdout), "n" * 600)


def test_main_spread_prints_the_report(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    rows = tmp_path / "runs.jsonl"
    rows.write_text("".join(json.dumps(row(rep=i)) + "\n" for i in (1, 2)), encoding="utf-8")
    code = pipeline.main(
        ["spread", "--rows", str(rows), "--size", "2", "--draws", "10", "--acceptance", "judged"]
    )
    verify_equal(code, 0)
    verify_equal(json.loads(capsys.readouterr().out)["claude"]["t1"]["pool"], 2)


def test_main_spread_counts_by_the_acceptance_it_is_given(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    rows = tmp_path / "runs.jsonl"
    body = row(rep=1, accepted=False, checks={"c": True})
    rows.write_text(json.dumps(body) + "\n", encoding="utf-8")
    argv = ["spread", "--rows", str(rows), "--size", "1", "--draws", "5"]
    verify_equal(pipeline.main([*argv, "--acceptance", "gated"]), 0)
    verify_equal(json.loads(capsys.readouterr().out)["claude"]["t1"]["accepted"], 1)
    verify_equal(pipeline.main([*argv, "--acceptance", "judged"]), 0)
    verify_equal(json.loads(capsys.readouterr().out)["claude"]["t1"]["accepted"], 0)


def test_main_spread_needs_an_acceptance(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    rows = tmp_path / "runs.jsonl"
    rows.write_text(json.dumps(row()) + "\n", encoding="utf-8")
    with pytest.raises(SystemExit) as stop:
        pipeline.main(["spread", "--rows", str(rows), "--size", "1"])
    verify_equal(stop.value.code, 2)
    verify("--acceptance" in capsys.readouterr().err)
    with pytest.raises(SystemExit):
        pipeline.main(["spread", "--rows", str(rows), "--size", "1", "--acceptance", "both"])
