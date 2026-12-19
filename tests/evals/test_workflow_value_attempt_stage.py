"""Tests for the stage of a failed attempt, the per-run CLI version check, and the start order.

No live model call, no network, no real `claude` or `codex` process.
"""

from __future__ import annotations

import json
import sys
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import (
    wv_arms,
    wv_attempts,
    wv_budget,
    wv_capture,
    wv_fixture,
    wv_freeze,
    wv_judge,
    wv_observe,
    wv_run,
)
from evals.workflow_value.wv_checks import Observation
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from pathlib import Path

    from evals.workflow_value.wv_types import Doc, Json

MODEL = "claude-sonnet-5-5"
CFG: Doc = {
    "harnesses": {"claude": {"cli": "Claude Code 2.1.346", "model": MODEL, "effort": "high"}},
    "max_attempts": 3,
    "max_infra_attempts": 10,
    "timeout_s": 5,
    "isolation_regex": "wv-fixtures",
    "jq": "jq-1.8.1",
}
TASKS: Doc = {
    "tracks": {"t": {"variant": "plan", "deliverable": "PLAN.md", "checks": [], "prompt": "p"}}
}
FIXTURE: Doc = {
    "name": "mini", "repo": "acme/mini", "default_branch": "main", "comments": [],
    "pr": {"number": 7, "title": "feat", "body": "b", "author": "d", "head_ref": "f/two"},
    "ci_command": ["true"], "base_files": {"src/a.py": ["x = 1"]}, "pr_files": {},
    "hidden_tests": {}, "defects": {},
}  # fmt: skip
SLOT = wv_run.Slot("claude", "base", "mini", "t", 1)


@pytest.fixture
def state(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Json:
    """Mock the model process, the stream reader, the asserts, and the observer.

    Returns:
        The mutable state of the mocks.
    """
    home = tmp_path / "devhome"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")
    facts = wv_capture.RunFacts(harness="claude", model_events=1, served_models=[MODEL])
    held: Json = {"facts": facts, "read": None, "observe": None, "out": home / "out"}
    held["out"].mkdir()

    def execute(*args: Json) -> tuple[int | None, bool, float]:
        (args[3] / "stream.jsonl").write_text("", encoding="utf-8")
        return 0, False, 1.5

    def read_facts(*_args: Json) -> wv_capture.RunFacts:
        if held["read"] is not None:
            raise held["read"]
        return held["facts"]

    def observe_jailed(*_args: Json) -> tuple[Observation, str | None]:
        if held["observe"] is not None:
            raise held["observe"]
        return Observation(), None

    monkeypatch.setattr(wv_run, "execute", execute)
    monkeypatch.setattr(wv_run, "read_facts", read_facts)
    monkeypatch.setattr(wv_run, "arm_asserts", lambda *_a: {"ok": True})
    monkeypatch.setattr(wv_run, "jailed_launch", lambda *_a: wv_arms.Launch(["x"], {}, None, None))
    monkeypatch.setattr(wv_observe, "observe_jailed", observe_jailed)
    monkeypatch.setattr(wv_judge, "task_prompt", lambda *_a: "prompt")
    monkeypatch.setattr(wv_fixture, "load", lambda _name: FIXTURE)
    return held


def _attempt(state: Json) -> Doc:
    out = state["out"]
    assets = wv_arms.Assets("c0", out / "export", None, None, sys.executable, out / "vbin")
    return wv_run.run_attempt(SLOT, 1, wv_run.RunConfig(CFG, TASKS, "sha"), assets, out)


@pytest.mark.parametrize("where", ["read", "observe"])
def test_a_raise_after_the_model_ran_is_an_observer_fault_and_not_an_infra_attempt(
    state: Json, where: str
) -> None:
    state[where] = ValueError("bad stream line")
    record = _attempt(state)
    verify(record["void"].startswith("observer fault: the harness raised after the run: Value"))
    verify_equal(wv_budget.is_infra(record["void"]), expected=False)
    if where == "observe":
        verify_equal(record["facts"]["model_events"], 1)
    else:
        verify("facts" not in record)
    saved = json.loads((state["out"] / f"{SLOT.name()}-a1" / "record.json").read_text("utf-8"))
    verify_equal(saved, record)
    verify(wv_budget.slot_finished([record] * 3, CFG))
    verify(not wv_budget.slot_finished([record] * 2, CFG))


@pytest.mark.parametrize(
    ("shown", "void"),
    [
        ("2.1.346", None),
        (None, None),
        ("2.1.347", "arm assert failed: ['cli_version']"),
    ],
)
def test_a_run_whose_stream_reports_another_cli_version_is_void(
    state: Json, shown: str | None, void: str | None
) -> None:
    state["facts"].cli_version = shown
    record = _attempt(state)
    verify_equal(record["void"], void)
    verify_equal(record["asserts"].get("cli_version"), (void is None) if shown else None)


def test_a_failed_version_check_does_not_stamp_the_run_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[str] = []
    monkeypatch.setattr(wv_arms, "check_hidden", lambda _paths: None)
    monkeypatch.setattr(wv_attempts, "check_versions", lambda _cfg, _h: ["claude is 9.9.9"])

    def stamp(*_args: Json, **_kwargs: Json) -> list[str]:
        calls.append("stamp")
        return []

    monkeypatch.setattr(wv_freeze, "stamp", stamp)
    paths = wv_attempts.StartPaths(tmp_path, tmp_path / "out", tmp_path / "c", tmp_path / "p.json")
    verify_equal(wv_attempts.start_errors(paths, CFG, ["claude"]), ["claude is 9.9.9"])
    verify_equal(calls, [])
    monkeypatch.setattr(wv_attempts, "check_versions", lambda _cfg, _h: [])
    verify_equal(wv_attempts.start_errors(paths, CFG, ["claude"]), [])
    verify_equal(calls, ["stamp"])
