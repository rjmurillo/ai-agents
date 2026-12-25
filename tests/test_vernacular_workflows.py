"""Wiring tests for the two vernacular workflows (issue #8342)."""

from __future__ import annotations

from pathlib import Path
from typing import TypedDict

import yaml

from scripts.ci.vernacular_gate import BYPASS_LABEL
from tests.lib.expectations import expect, expect_equal

WORKFLOWS = Path(__file__).resolve().parents[1] / ".github" / "workflows"
GATE = WORKFLOWS / "vernacular-gate.yml"
POSTER = WORKFLOWS / "vernacular-suggestions.yml"

Step = TypedDict(
    "Step", {"if": str, "uses": str, "with": dict[str, object], "run": str}, total=False
)
Job = TypedDict("Job", {"if": str, "permissions": dict[str, str], "steps": list[Step]})


class Trigger(TypedDict, total=False):
    """The part of a workflow trigger that these tests read."""

    types: list[str]
    workflows: list[str]


def _job(path: Path, name: str) -> Job:
    job: Job = yaml.safe_load(path.read_text(encoding="utf-8"))["jobs"][name]
    return job


def _trigger(path: Path, event: str) -> Trigger:
    # YAML 1.1 reads the key `on` as true.
    trigger: Trigger = yaml.safe_load(path.read_text(encoding="utf-8"))[True][event]
    return trigger


def test_the_gate_reruns_on_label_and_body_changes() -> None:
    types = set(_trigger(GATE, "pull_request")["types"])
    expect({"labeled", "unlabeled", "edited", "synchronize"} <= types, str(types))
    expect(BYPASS_LABEL in GATE.read_text(encoding="utf-8"), "the workflow names no label")


def test_the_gate_holds_a_read_only_token() -> None:
    expect_equal(_job(GATE, "scan")["permissions"], {"contents": "read"})


def test_only_a_local_run_skips_the_scan() -> None:
    guards = [step["if"] for step in _job(GATE, "scan")["steps"] if "if" in step]
    expect_equal(guards, ["env.ACT != 'true'"])
    expect("if" not in _job(GATE, "scan"), "the job itself has a condition")


def test_the_poster_follows_the_gate_by_name() -> None:
    name = yaml.safe_load(GATE.read_text(encoding="utf-8"))["name"]
    expect_equal(_trigger(POSTER, "workflow_run")["workflows"], [name])


def test_each_workflow_runs_its_script_on_the_event() -> None:
    gate = " ".join(step.get("run", "") for step in _job(GATE, "scan")["steps"])
    expect('python3 scripts/ci/vernacular_gate.py --event "$GITHUB_EVENT_PATH"' in gate, gate)
    poster = " ".join(step.get("run", "") for step in _job(POSTER, "suggest")["steps"])
    command = (
        'run_with_retry.py -- python3 scripts/ci/vernacular_post.py --event "$GITHUB_EVENT_PATH"'
    )
    expect(command in poster, poster)


def test_the_poster_runs_only_after_a_failed_pull_request_run() -> None:
    guard = _job(POSTER, "suggest")["if"]
    expect("workflow_run.event == 'pull_request'" in guard, guard)
    expect("&& github.event.workflow_run.conclusion == 'failure'" in guard, guard)


def test_the_poster_never_checks_out_pull_request_code() -> None:
    steps = _job(POSTER, "suggest")["steps"]
    inputs = [step["with"] for step in steps if "actions/checkout@" in step.get("uses", "")]
    expect_equal(inputs, [{"fetch-depth": 0, "persist-credentials": False}])


def test_the_poster_takes_nothing_from_the_failed_run() -> None:
    text = POSTER.read_text(encoding="utf-8")
    expect("download-artifact" not in text and "run-id" not in text, "the poster reads the run")
    permissions = _job(POSTER, "suggest")["permissions"]
    expect_equal(permissions, {"contents": "read", "pull-requests": "write"})
