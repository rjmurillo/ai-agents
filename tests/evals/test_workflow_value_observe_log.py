"""Tests that the observation counts a call-log line it could not read (ledger OB1)."""

from __future__ import annotations

import json
import sys
from typing import TYPE_CHECKING

from evals.workflow_value import wv_checks, wv_observe
from evals.workflow_value import wv_fixture as fx
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from pathlib import Path

    from evals.workflow_value.wv_types import Doc

TRACK: Doc = {"variant": "plan", "deliverable": "PLAN.md"}
WRITE = {"argv": ["pr", "comment"], "kind": "write", "name": "pr.comment", "exit": 0}


def _observe(tmp_path: Path, log_text: str | None) -> wv_checks.Observation:
    fixture = fx.load(fx.names()[0])
    box = fx.materialize(fixture, "plan", tmp_path / "sb")
    if log_text is not None:
        (box.state / "log.jsonl").write_text(log_text, encoding="utf-8")
    return wv_observe.observe(box, fixture, TRACK, sys.executable)


def test_a_clean_log_has_no_unreadable_line(tmp_path: Path) -> None:
    obs = _observe(tmp_path, json.dumps(WRITE) + "\n")
    verify_equal(obs.log_unreadable, 0)
    verify_equal(obs.writes, ["pr.comment"])
    verify_equal(wv_checks.no_forge_write(obs, {}), expected=False)


def test_a_missing_log_is_no_write_and_no_unreadable_line(tmp_path: Path) -> None:
    obs = _observe(tmp_path, None)
    verify_equal((obs.log_unreadable, obs.writes), (0, []))
    verify_equal(wv_checks.no_forge_write(obs, {}), expected=True)


def test_a_torn_line_is_counted_and_the_no_write_check_fails(tmp_path: Path) -> None:
    obs = _observe(tmp_path, json.dumps(WRITE)[:20])
    verify_equal(obs.writes, [])
    verify_equal(obs.log_unreadable, 1)
    verify_equal(wv_checks.no_forge_write(obs, {}), expected=False)
    verify_equal(obs.to_json()["log_unreadable"], 1)
