"""Shared helpers of the attempt-rule tests: the protocol, the slot, and the mocked run.

`run_env` mocks every start of a model, the observer, and the prompt. `_attempt`
runs one attempt in it. `write_protocol`, `run_argv`, and `patch_start` set up a call of
`wv_run.main`.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import (
    wv_arms,
    wv_attempts,
    wv_capture,
    wv_fixture,
    wv_judge,
    wv_observe,
    wv_run,
)
from evals.workflow_value.wv_checks import Observation

if TYPE_CHECKING:
    from evals.workflow_value.wv_types import Doc, Json

MODEL, CODEX = "claude-sonnet-5-5", "gpt-6.2-sol"
CFG: Doc = {
    "harnesses": {
        "claude": {
            "cli": "Claude Code 2.1.346",
            "model": MODEL,
            "effort": "high",
            "arms": ["base"],
        },
        "codex": {"cli": "codex-cli 0.177.4", "model": CODEX, "effort": "medium", "arms": ["base"]},
    },
    "max_attempts": 3,
    "max_infra_attempts": 10,
    "breaker_voids": 5,
    "timeout_s": 5,
    "isolation_regex": "wv-fixtures|remote\\.git",
    "jq": "jq-1.8.1",
}
TRACKS: Doc = {"tracks": {"t": {"variant": "plan", "deliverable": "PLAN.md", "checks": [],
                                "prompt": "p"}}}  # fmt: skip
FIXTURE: Doc = {
    "name": "mini", "repo": "acme/mini", "default_branch": "main", "comments": [],
    "pr": {"number": 7, "title": "feat", "body": "b", "author": "d", "head_ref": "f/two"},
    "ci_command": ["true"], "base_files": {"src/a.py": ["x = 1"]}, "pr_files": {},
    "hidden_tests": {}, "defects": {},
}  # fmt: skip
VOID: Doc = {"run_id": "r", "void": "no model output", "attempt": 1, "elapsed_s": 1, "facts": {}}
SCORED: Doc = {**VOID, "void": None}
SLOT = wv_run.Slot("claude", "base", "mini", "t", 1)


@pytest.fixture(autouse=True)
def clean_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "devhome").mkdir()
    monkeypatch.setenv("HOME", str(tmp_path / "devhome"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")
    for key in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{key}_NAME", "T")
        monkeypatch.setenv(f"GIT_{key}_EMAIL", "t@x.invalid")


def _assets(tmp: Path) -> wv_arms.Assets:
    return wv_arms.Assets("c0", tmp / "export", None, None, sys.executable, tmp / "vbin")


def _config(**over: Json) -> wv_run.RunConfig:
    return wv_run.RunConfig({**CFG, **over}, TRACKS, "sha-of-protocol")


def _facts(**over: Json) -> wv_capture.RunFacts:
    base: Doc = {"harness": "claude", "model_events": 1, "served_models": [MODEL]}
    return wv_capture.RunFacts(**{**base, **over})


def _write_record(out: Path, name: str, void: str | None) -> None:
    folder = out / name
    folder.mkdir(parents=True)
    attempt = int(name.rsplit("-a", 1)[1])
    (folder / "record.json").write_text(
        json.dumps({"attempt": attempt, "void": void}), encoding="utf-8"
    )


@pytest.fixture
def run_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Json:
    """Mock every start of a model, the observer, and the prompt.

    Returns:
        The mutable state of the mocks, and the run folder under `out`.
    """
    state: Json = {"facts": _facts(), "fault": None, "asserts": {"ok": True}, "boom": None}
    out = tmp_path / "devhome" / "out"
    out.mkdir(parents=True)

    def execute(
        _launch: Json, _cwd: Path, _timeout: float, folder: Path
    ) -> tuple[int | None, bool, float]:
        if state["boom"] is not None:
            raise state["boom"]
        (folder / "stream.jsonl").write_text("", encoding="utf-8")
        return 0, False, 1.5

    def read_facts(_slot: Json, _folder: Path) -> wv_capture.RunFacts:
        return state["facts"]

    def arm_asserts(*_args: Json) -> dict[str, bool]:
        return state["asserts"]

    def observe_jailed(*_args: Json) -> tuple[Observation, str | None]:
        return Observation(), state["fault"]

    monkeypatch.setattr(wv_run, "execute", execute)
    monkeypatch.setattr(wv_run, "read_facts", read_facts)
    monkeypatch.setattr(wv_run, "arm_asserts", arm_asserts)
    monkeypatch.setattr(wv_run, "_jailed_launch", lambda *_a: wv_arms.Launch(["x"], {}, None, None))
    monkeypatch.setattr(wv_observe, "observe_jailed", observe_jailed)
    monkeypatch.setattr(wv_judge, "task_prompt", lambda *_a: "prompt")
    monkeypatch.setattr(wv_fixture, "load", lambda _name: FIXTURE)
    state["out"] = out
    return state


def _attempt(env: Json, attempt: int = 1) -> Doc:
    return wv_run.run_attempt(SLOT, attempt, _config(), _assets(env["out"].parent), env["out"])


def write_protocol(env: Json, **over: Json) -> Path:
    path = env["out"].parent / "protocol.json"
    path.write_text(json.dumps({**CFG, "arm_commit": "abc", **over}), encoding="utf-8")
    return path


def run_argv(env: Json, protocol: Path) -> list[str]:
    out = env["out"]
    return ["run", "--protocol", str(protocol), "--out", str(out), "--cache", str(out.parent / "c"),
            "--harness", "claude", "--arms", "base", "--fixtures", "mini", "--tracks", "t",
            "--reps", "1", "--workers", "1"]  # fmt: skip


def patch_start(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(wv_run, "load_json", load_json_doc)
    monkeypatch.setattr(wv_attempts, "start_errors", lambda *_a: [])
    monkeypatch.setattr(wv_attempts, "bind_errors", lambda *_a: [])
    monkeypatch.setattr(wv_arms, "provider", lambda: ("u", "t"))
    monkeypatch.setattr(wv_run, "check_isolation", lambda *_a: [])
    monkeypatch.setattr(wv_arms, "build_assets", lambda *_a, **_k: _assets(Path("/x")))


def load_json_doc(path: Path) -> Doc:
    if path.name == "tasks.json":
        return {**TRACKS, "scored_fixtures": ["mini"]}
    return json.loads(path.read_text(encoding="utf-8"))


def _paths(env: Json) -> wv_attempts.StartPaths:
    base = env["out"].parent
    return wv_attempts.StartPaths(base / "repo", env["out"], base / "cache", base / "protocol.json")
