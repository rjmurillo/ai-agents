"""Wiring tests for the two vernacular workflows (issue #8342)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from scripts.ci.vernacular_gate import BYPASS_LABEL
from tests.lib.expectations import expect, expect_equal

WORKFLOWS = Path(__file__).resolve().parents[2] / ".github" / "workflows"
GATE = WORKFLOWS / "vernacular-gate.yml"
POSTER = WORKFLOWS / "vernacular-suggestions.yml"


def _load(path: Path) -> dict[Any, Any]:
    loaded: dict[Any, Any] = yaml.safe_load(path.read_text(encoding="utf-8"))
    return loaded


def _on(path: Path) -> dict[str, Any]:
    events: dict[str, Any] = _load(path)[True]  # YAML 1.1 reads the key `on` as true
    return events


def test_the_gate_reruns_on_label_and_body_changes() -> None:
    types = set(_on(GATE)["pull_request"]["types"])
    expect({"labeled", "unlabeled", "edited", "synchronize"} <= types, str(types))
    expect(BYPASS_LABEL in GATE.read_text(encoding="utf-8"), "the workflow names no label")


def test_the_gate_holds_a_read_only_token() -> None:
    expect_equal(_load(GATE)["jobs"]["scan"]["permissions"], {"contents": "read"})


def test_the_poster_follows_the_gate_by_name() -> None:
    expect_equal(_on(POSTER)["workflow_run"]["workflows"], [_load(GATE)["name"]])


def test_the_poster_never_checks_out_pull_request_code() -> None:
    steps = _load(POSTER)["jobs"]["suggest"]["steps"]
    checkouts = [step for step in steps if "actions/checkout@" in step.get("uses", "")]
    inputs = [step["with"] for step in checkouts]
    expect_equal(inputs, [{"fetch-depth": 0, "persist-credentials": False}])


def test_the_poster_takes_nothing_from_the_failed_run() -> None:
    text = POSTER.read_text(encoding="utf-8")
    expect("download-artifact" not in text and "run-id" not in text, "the poster reads the run")
    permissions = _load(POSTER)["jobs"]["suggest"]["permissions"]
    expect_equal(permissions, {"contents": "read", "pull-requests": "write"})
