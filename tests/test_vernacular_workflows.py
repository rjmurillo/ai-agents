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

Step = TypedDict("Step", {"uses": str, "with": dict[str, object]}, total=False)


class Job(TypedDict):
    """The part of a workflow job that these tests read."""

    permissions: dict[str, str]
    steps: list[Step]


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


def test_the_poster_follows_the_gate_by_name() -> None:
    name = yaml.safe_load(GATE.read_text(encoding="utf-8"))["name"]
    expect_equal(_trigger(POSTER, "workflow_run")["workflows"], [name])


def test_the_poster_never_checks_out_pull_request_code() -> None:
    steps = _job(POSTER, "suggest")["steps"]
    inputs = [step["with"] for step in steps if "actions/checkout@" in step.get("uses", "")]
    expect_equal(inputs, [{"fetch-depth": 0, "persist-credentials": False}])


def test_the_poster_takes_nothing_from_the_failed_run() -> None:
    text = POSTER.read_text(encoding="utf-8")
    expect("download-artifact" not in text and "run-id" not in text, "the poster reads the run")
    permissions = _job(POSTER, "suggest")["permissions"]
    expect_equal(permissions, {"contents": "read", "pull-requests": "write"})
