"""Tests that a missing lean builder stops a run at the start with exit code 2.

Each test builds a small repository tree under `tmp_path` and calls the real
start path of `wv_run.main`, with the version and hidden-home checks patched.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

from evals.workflow_value import wv_arms, wv_attempts, wv_freeze, wv_run, wv_run_start
from tests.evals.workflow_value_freeze_support import _protocol, _repo
from tests.evals.workflow_value_run_rules_support import (
    TRACKS,
    _assets,
    clean_env,
    run_argv,
    run_env,
)
from tests.evals.workflow_value_run_rules_support import write_protocol as _run_protocol
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    import pytest

    from evals.workflow_value.wv_types import Doc, Json

_ = (clean_env, run_env)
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
    return run_argv(run_env, _run_protocol(run_env))


def test_a_missing_lean_builder_gives_a_problem_line_and_exit_2_not_a_traceback(
    run_env: Json,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    repo = _repo(run_env["out"].parent)
    (repo / BUILDER).rename(repo / "gone.py")
    built: list[str] = []
    argv = _start(run_env, monkeypatch, repo, built)
    verify_equal(wv_run.main(argv), 2)
    verify_equal(capsys.readouterr().err.splitlines(), [f"error: {BUILDER}: missing"])
    verify_equal(built, [])
    verify(not (run_env["out"] / wv_freeze.EXPERIMENT).exists())


def test_a_missing_bash_runner_file_is_no_start_problem(tmp_path: Path) -> None:
    """The runner is a harness file, so the freeze needs no file under `tests`."""
    repo = _repo(tmp_path)
    verify(not (repo / "tests" / "bash_runner.py").exists())
    verify_equal(wv_freeze.stamp(tmp_path / "runs", _protocol(repo), repo), [])


def test_start_refuses_a_protocol_replaced_after_planning(
    run_env: Json, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = _repo(run_env["out"].parent)
    built: list[str] = []
    argv = _start(run_env, monkeypatch, repo, built)
    protocol = Path(argv[argv.index("--protocol") + 1])

    def change(*_args: Json) -> list[str]:
        cfg = _load_json(protocol)
        cfg["timeout_s"] = 60
        protocol.write_text(json.dumps(cfg), encoding="utf-8")
        return []

    monkeypatch.setattr(wv_attempts, "check_versions", change)
    verify_equal(wv_run.main(argv), 2)
    verify("protocol changed after the slot plan was built" in capsys.readouterr().err)
    verify_equal(built, [])
    verify(not (run_env["out"] / wv_freeze.EXPERIMENT).exists())


def test_a_frozen_protocol_reports_a_missing_builder_once(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    wv_freeze.write(_protocol(repo), repo)
    (repo / BUILDER).unlink()
    verify_equal(wv_freeze.stamp(tmp_path / "runs", _protocol(repo), repo), [f"{BUILDER}: missing"])
    verify(not (tmp_path / "runs").exists())
