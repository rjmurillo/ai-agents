"""Tests for wv_pipeline.judge_one: how it calls the judge, retries, and writes judge.json.

The judge call is faked. No live call, no network.
"""

from __future__ import annotations

import itertools
import json
import os
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import wv_pipeline as pipe
from evals.workflow_value.forge import proc
from tests.bash_runner import CommandResult
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from pathlib import Path

    from evals.workflow_value.wv_types import Doc, Json

from tests.evals.workflow_value_judge_support import TASKS


@pytest.fixture
def provider(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "https://p.test/api/")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "tok-secret-1")


JUDGE_IDS = [i["id"] for i in TASKS["tracks"]["review-pr"]["rubric"]]
JUDGE_CFG = {"judge": {"model": "claude-opus-5-5", "effort": "high", "max_attempts": 3}}
JUDGE_RECORD = {
    "track": "review-pr",
    "fixture": "duration",
    "observation": {"deliverable": "V: X"},
}


def _verdicts(*, passed: bool) -> dict[str, bool]:
    return dict(zip(JUDGE_IDS, itertools.repeat(passed), strict=False))


def _stdout(*, passed: bool) -> str:
    reply = json.dumps({"items": _verdicts(passed=passed), "notes": "n1"})
    return json.dumps({"is_error": 0, "modelUsage": {"claude-opus-5-5": 1}, "result": reply})


def _patch(monkeypatch: pytest.MonkeyPatch, outputs: list[Json]) -> list[Doc]:
    calls: list[Doc] = []

    def fake(
        argv: list[str], cwd: Path, env: dict[str, str], *, limit: int, stdin_text: str = ""
    ) -> CommandResult:
        calls.append({"argv": argv, "cwd": cwd, "env": env, "limit": limit, "input": stdin_text})
        out = outputs[min(len(calls), len(outputs)) - 1]
        if isinstance(out, int):
            return CommandResult(argv, out, stdout="", stderr="")
        return CommandResult(argv, 0, stdout=out, stderr="")

    monkeypatch.setattr(proc, "run", fake)
    return calls


@pytest.mark.usefixtures("provider")
def test_good_reply_writes_judge_json(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _patch(monkeypatch, [_stdout(passed=True)])
    got = pipe.judge_one(tmp_path, JUDGE_RECORD, TASKS, JUDGE_CFG)
    want = {
        "items": _verdicts(passed=True),
        "fault": "",
        "attempts": 1,
        "notes": "n1",
    }
    verify(got == want == json.loads((tmp_path / "judge.json").read_text(encoding="utf-8")))
    verify_equal(len(calls), 1)
    verify("V: X" in calls[0]["input"])
    verify_equal(calls[0]["argv"][calls[0]["argv"].index("--model") + 1], "claude-opus-5-5")
    verify(calls[0]["env"]["HOME"] != os.environ["HOME"])


@pytest.mark.usefixtures("provider")
def test_fault_retries_up_to_max(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    tired = min(proc.TIMEOUT_CODES)
    calls = _patch(monkeypatch, ["not json", tired, _stdout(passed=False)])
    got = pipe.judge_one(tmp_path, JUDGE_RECORD, TASKS, JUDGE_CFG, sleep=lambda _s: None)
    verify_equal((len(calls), got["attempts"], got["fault"]), (3, 3, ""))
    verify_equal(got["items"], _verdicts(passed=False))
    calls = _patch(monkeypatch, [tired])
    got = pipe.judge_one(tmp_path, JUDGE_RECORD, TASKS, JUDGE_CFG, sleep=lambda _s: None)
    verify_equal(len(calls), 3)
    verify_equal(
        {k: got[k] for k in ("items", "fault", "attempts", "notes")},
        {"items": None, "fault": "judge call timed out", "attempts": 3, "notes": ""},
    )


@pytest.mark.usefixtures("provider")
@pytest.mark.parametrize("deliverable", ["", "  \n", None])
def test_empty_deliverable_no_call(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, deliverable: Json
) -> None:
    calls = _patch(monkeypatch, ["x"])
    record = {**JUDGE_RECORD, "observation": {"deliverable": deliverable}}
    got = pipe.judge_one(tmp_path, record, TASKS, JUDGE_CFG)
    verify_equal(calls, [])
    verify((tmp_path / "judge.json").is_file())
    verify_equal(got, {"items": None, "fault": "no deliverable", "attempts": 0, "notes": ""})
