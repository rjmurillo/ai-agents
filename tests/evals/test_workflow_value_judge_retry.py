"""Tests for the judge retry record and backoff of wv_pipeline.judge_one.

The judge call and the sleep are faked. No live call, no real wait.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import wv_judge
from evals.workflow_value import wv_pipeline as pipe
from evals.workflow_value.forge import proc
from tests.bash_runner import CommandResult
from tests.evals.test_workflow_value_judge_call import (
    JUDGE_CFG,
    JUDGE_RECORD,
    _stdout,
)
from tests.evals.workflow_value_judge_support import TASKS
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from pathlib import Path

    from evals.workflow_value.wv_types import Doc


def _script(monkeypatch: pytest.MonkeyPatch, results: list[tuple[int, str, str]]) -> None:
    """Fake proc.run: each call returns the next (returncode, stdout, stderr)."""
    calls: list[int] = []

    def fake(
        argv: list[str], _cwd: Path, _env: dict[str, str], *, limit: int, stdin_text: str = ""
    ) -> CommandResult:
        del limit, stdin_text
        code, out, err = results[min(len(calls), len(results) - 1)]
        calls.append(code)
        return CommandResult(argv, code, stdout=out, stderr=err)

    monkeypatch.setattr(proc, "run", fake)


MAX_ATTEMPTS = 3


@pytest.mark.usefixtures("provider")
def test_every_failed_call_is_recorded_and_exhaustion_is_marked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tired = min(proc.TIMEOUT_CODES)
    _script(monkeypatch, [(1, "not json", "boom 1"), (tired, "", "slow"), (0, "[]", "bad")])
    got = pipe.judge_one(
        tmp_path, JUDGE_RECORD, TASKS, JUDGE_CFG, backoff=pipe.Backoff(sleep=lambda _s: None)
    )
    causes = [(f["attempt"], f["cause"], f["exit_code"], f["stderr_tail"]) for f in got["failures"]]
    verify_equal(
        causes,
        [(1, "not_json", 1, "boom 1"), (2, "timeout", tired, "slow"), (3, "call_error", 0, "bad")],
    )
    verify(got["exhausted"] is True)
    verify_equal(got["fault"], "judge call failed: []")
    stored: Doc = json.loads((tmp_path / "judge.json").read_text(encoding="utf-8"))
    verify_equal(stored["failures"], got["failures"])
    verify(stored["items"] is None and stored["attempts"] == MAX_ATTEMPTS)


@pytest.mark.usefixtures("provider")
def test_success_after_a_failure_keeps_the_failure_and_is_not_exhausted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _script(monkeypatch, [(2, "garbage", "e"), (0, _stdout(passed=True), "")])
    got = pipe.judge_one(
        tmp_path, JUDGE_RECORD, TASKS, JUDGE_CFG, backoff=pipe.Backoff(sleep=lambda _s: None)
    )
    verify_equal(got["attempts"], 2)
    verify_equal([f["cause"] for f in got["failures"]], ["not_json"])
    verify(got["exhausted"] is False)
    verify(got["items"] is not None)


@pytest.mark.usefixtures("provider")
def test_clean_first_call_has_no_failure_keys(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _script(monkeypatch, [(0, _stdout(passed=True), "")])
    got = pipe.judge_one(
        tmp_path, JUDGE_RECORD, TASKS, JUDGE_CFG, backoff=pipe.Backoff(sleep=lambda _s: None)
    )
    verify("failures" not in got and "exhausted" not in got)


@pytest.mark.usefixtures("provider")
def test_stderr_tail_is_bounded_and_the_provider_key_is_removed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    noisy = "x" * 5000 + " key=tok-secret-1 end"
    _script(monkeypatch, [(1, "nope", noisy)])
    got = pipe.judge_one(
        tmp_path, JUDGE_RECORD, TASKS, JUDGE_CFG, backoff=pipe.Backoff(sleep=lambda _s: None)
    )
    tail = got["failures"][0]["stderr_tail"]
    verify(len(tail) <= pipe.STDERR_TAIL)
    verify("tok-secret-1" not in tail and tail.endswith("key=[redacted] end"))


@pytest.mark.usefixtures("provider")
def test_sleep_runs_between_attempts_only_and_grows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _script(monkeypatch, [(1, "nope", "")])
    cfg = {"judge": {**JUDGE_CFG["judge"], "max_attempts": 4}}
    waits: list[float] = []
    pipe.judge_one(
        tmp_path,
        JUDGE_RECORD,
        TASKS,
        cfg,
        backoff=pipe.Backoff(sleep=waits.append, rand=lambda: 1.0),
    )
    verify_equal(waits, [2.0, 4.0, 8.0])
    waits.clear()
    pipe.judge_one(
        tmp_path,
        JUDGE_RECORD,
        TASKS,
        cfg,
        backoff=pipe.Backoff(sleep=waits.append, rand=lambda: 0.0),
    )
    verify_equal(waits, [1.0, 2.0, 4.0])


@pytest.mark.usefixtures("provider")
def test_no_sleep_after_a_first_success_or_with_one_attempt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    waits: list[float] = []
    _script(monkeypatch, [(0, _stdout(passed=True), "")])
    pipe.judge_one(
        tmp_path, JUDGE_RECORD, TASKS, JUDGE_CFG, backoff=pipe.Backoff(sleep=waits.append)
    )
    _script(monkeypatch, [(1, "nope", "")])
    one = {"judge": {**JUDGE_CFG["judge"], "max_attempts": 1}}
    pipe.judge_one(tmp_path, JUDGE_RECORD, TASKS, one, backoff=pipe.Backoff(sleep=waits.append))
    verify_equal(waits, [])


def test_backoff_is_capped_and_jittered_within_half_to_full() -> None:
    verify_equal(pipe.backoff_seconds(20, lambda: 1.0), pipe.JUDGE_BACKOFF_CAP)
    verify_equal(pipe.backoff_seconds(20, lambda: 0.0), pipe.JUDGE_BACKOFF_CAP / 2)
    verify_equal(pipe.backoff_seconds(0, lambda: 1.0), pipe.JUDGE_BACKOFF_BASE)
    verify(1.0 <= pipe.backoff_seconds(1) <= pipe.JUDGE_BACKOFF_BASE)


@pytest.mark.parametrize(
    ("fault", "timed_out", "want"),
    [
        ("judge output is not JSON", False, "not_json"),
        ("judge call failed: {}", False, "call_error"),
        ("judge served by ['x'], not y", False, "wrong_model"),
        ("judge reply is not the required JSON object", False, "bad_reply"),
        ("judge call timed out", True, "timeout"),
        ("something else", False, "unknown"),
    ],
)
def test_cause_code(fault: str, want: str, *, timed_out: bool) -> None:
    verify_equal(wv_judge.cause_code(fault, timed_out=timed_out), want)
