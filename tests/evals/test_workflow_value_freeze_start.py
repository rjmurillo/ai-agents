"""Tests that a missing runner or lean builder stops a run at the start with exit code 2.

Each test builds a small repository tree under `tmp_path` and calls the real
start path of `wv_run.main`, with the version and hidden-home checks patched.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import wv_arms, wv_attempts, wv_freeze, wv_run, wv_run_start
from tests.evals.workflow_value_freeze_support import _protocol, _repo
from tests.evals.workflow_value_run_rules_support import (
    TRACKS,
    _argv,
    _assets,
    clean_env,
    run_env,
)
from tests.evals.workflow_value_run_rules_support import _protocol as _run_protocol
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from pathlib import Path

    from evals.workflow_value.wv_types import Doc, Json

_ = (clean_env, run_env)
RUNNER = "tests/bash_runner.py"
BUILDER = "scripts/build_lean_plugin.py"


def _load_json(path: Path) -> Doc:
    if path.name == "tasks.json":
        return {**TRACKS, "scored_fixtures": ["mini"]}
    return json.loads(path.read_text(encoding="utf-8"))


def _start(
    run_env: Json, monkeypatch: pytest.MonkeyPatch, repo: Path, built: list[str]
) -> list[str]:
    monkeypatch.setattr(wv_run_start, "REPO", repo)
    monkeypatch.setattr(wv_run, "load_json", _load_json)
    monkeypatch.setattr(wv_arms, "check_hidden", lambda _paths: None)
    monkeypatch.setattr(wv_attempts, "check_versions", lambda _cfg, _harnesses: [])
    monkeypatch.setattr(wv_arms, "provider", lambda: ("u", "t"))

    def build_assets(*_args: Json, **_kwargs: Json) -> wv_arms.Assets:
        built.append("built")
        return _assets(run_env["out"].parent)

    monkeypatch.setattr(wv_arms, "build_assets", build_assets)
    return _argv(run_env, _run_protocol(run_env))


@pytest.mark.parametrize("name", [RUNNER, BUILDER])
def test_a_missing_shared_file_gives_a_problem_line_and_exit_2_not_a_traceback(
    name: str,
    run_env: Json,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    repo = _repo(run_env["out"].parent)
    (repo / name).rename(repo / "gone.py")
    built: list[str] = []
    argv = _start(run_env, monkeypatch, repo, built)
    verify_equal(wv_run.main(argv), 2)
    verify_equal(capsys.readouterr().err.splitlines(), [f"error: {name}: missing"])
    verify_equal(built, [])
    verify(not (run_env["out"] / wv_freeze.EXPERIMENT).exists())


def test_both_files_missing_give_two_problem_lines(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    for name in (RUNNER, BUILDER):
        (repo / name).unlink()
    verify_equal(
        wv_freeze.stamp(tmp_path / "runs", _protocol(repo), repo),
        [f"{RUNNER}: missing", f"{BUILDER}: missing"],
    )


def test_a_frozen_protocol_reports_a_missing_builder_once(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    wv_freeze.write(_protocol(repo), repo)
    (repo / BUILDER).unlink()
    verify_equal(wv_freeze.stamp(tmp_path / "runs", _protocol(repo), repo), [f"{BUILDER}: missing"])
    verify(not (tmp_path / "runs").exists())
