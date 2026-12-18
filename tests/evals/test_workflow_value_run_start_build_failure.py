"""Tests for a failed build of the arm assets at the start of a run.

When `wv_arms.build_assets` raises a caught error, `_start` prints it as an `error:` line
and returns None. `wv_run.main` then exits with code 2 and starts no attempt. The tests
stub the start checks and the provider, and they fail when the run reaches the pools.
"""

from __future__ import annotations

import argparse
import json
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import wv_arms, wv_attempts, wv_run, wv_run_start
from evals.workflow_value.wv_run_plan import Slot
from evals.workflow_value.wv_types import HarnessError
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from pathlib import Path

    from evals.workflow_value.wv_types import Json

TASKS = json.loads((wv_run.HERE / "tasks.json").read_text(encoding="utf-8"))
FIXTURE = TASKS["scored_fixtures"][0]
TRACK = min(TASKS["tracks"])
FAILURES = [
    OSError("no space left on device"),
    HarnessError("lean digest differs from the protocol"),
    ValueError("bad digest"),
]
IDS = ["os-error", "harness-error", "value-error"]


class _Calls:
    """Count the calls that a failed start must not make."""

    def __init__(self, error: BaseException) -> None:
        self.error = error
        self.build: list[Json] = []
        self.drive: list[Json] = []


@pytest.fixture
def failing_build(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> _Calls:
    """Pass the start checks and the provider check, then fail the asset build."""
    calls = _Calls(request.param)

    def build(*args: Json, **kwargs: Json) -> None:
        calls.build.append((args, kwargs))
        raise request.param

    def drive(*args: Json, **_kwargs: Json) -> int:
        calls.drive.append(args)
        return 0

    monkeypatch.setattr(wv_attempts, "start_errors", lambda *_a, **_k: [])
    monkeypatch.setattr(wv_arms, "provider", lambda: ("https://provider.invalid", "token"))
    monkeypatch.setattr(wv_arms, "build_assets", build)
    monkeypatch.setattr(wv_run, "_drive", drive)
    return calls


def _argv(out: Path, arms: str = "base") -> list[str]:
    return [
        "run", "--out", str(out), "--harness", "claude", "--arms", arms,
        "--fixtures", FIXTURE, "--tracks", TRACK, "--reps", "1",
    ]  # fmt: skip


def _args(out: Path, tmp_path: Path) -> argparse.Namespace:
    return argparse.Namespace(
        reps=None, out=out, cache=tmp_path / "cache", protocol=tmp_path / "protocol.json"
    )


@pytest.mark.parametrize("failing_build", FAILURES, ids=IDS, indirect=True)
def test_a_failed_asset_build_exits_2_and_makes_no_model_run(
    failing_build: _Calls, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = wv_run.main(_argv(tmp_path / "out"))
    verify_equal(code, 2)
    verify_equal(len(failing_build.build), 1)
    verify_equal(failing_build.drive, [])
    captured = capsys.readouterr()
    verify_equal(captured.err, f"error: {failing_build.error}\n")
    verify_equal(captured.out, "")


@pytest.mark.parametrize("failing_build", FAILURES, ids=IDS, indirect=True)
def test_start_returns_none_and_prints_the_exception_text(
    failing_build: _Calls, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    slots = [Slot("claude", "base", FIXTURE, TRACK, 1)]
    cfg = {"arm_commit": "c0"}
    verify(wv_run_start._start(_args(tmp_path / "out", tmp_path), cfg, slots) is None)
    verify_equal(len(failing_build.build), 1)
    verify_equal(capsys.readouterr().err, f"error: {failing_build.error}\n")


def test_a_build_error_that_is_not_caught_still_propagates(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def build(*_a: Json, **_k: Json) -> None:
        msg = "not a caught type"
        raise RuntimeError(msg)

    monkeypatch.setattr(wv_attempts, "start_errors", lambda *_a, **_k: [])
    monkeypatch.setattr(wv_arms, "provider", lambda: ("u", "t"))
    monkeypatch.setattr(wv_arms, "build_assets", build)
    slots = [Slot("claude", "base", FIXTURE, TRACK, 1)]
    with pytest.raises(RuntimeError, match="not a caught type"):
        wv_run_start._start(_args(tmp_path / "out", tmp_path), {"arm_commit": "c0"}, slots)
