"""Tests for a failed build of the arm assets at the start of a run.

When `wv_arms.build_assets` raises a caught error, the start prints it as an `error:` line.
`wv_run.main` then exits with code 2 and starts no attempt. The tests stub the start checks
and the provider, and they count each call to the build and to the pools.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import wv_arms, wv_attempts, wv_run
from evals.workflow_value.wv_types import HarnessError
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
    """Pass the start checks and the provider check, then fail the asset build.

    Returns:
        The record of the calls to the build and to the pools.
    """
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


def test_a_build_error_that_is_not_caught_still_propagates(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def build(*_a: Json, **_k: Json) -> None:
        msg = "not a caught type"
        raise RuntimeError(msg)

    monkeypatch.setattr(wv_attempts, "start_errors", lambda *_a, **_k: [])
    monkeypatch.setattr(wv_arms, "provider", lambda: ("u", "t"))
    monkeypatch.setattr(wv_arms, "build_assets", build)
    with pytest.raises(RuntimeError, match="not a caught type"):
        wv_run.main(_argv(tmp_path / "out"))
