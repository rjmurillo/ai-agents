"""file_issue edge cases: what is read back, what a failed create reports, and label checks."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from tests.lib.expectations import expect, expect_equal
from tests.skills.friction.fake_runner import FakeRunner, file_with
from tests.skills.friction.skill_modules import gh_runner

if TYPE_CHECKING:
    from pathlib import Path

    import pytest


def test_no_relationship_requested_means_no_read_back(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    runner = FakeRunner()
    runner.fail["get_issue_relationships.py"] = gh_runner.RunResult(3, "", "graphql down")
    expect_equal(file_with(tmp_path, runner), 0)
    expect("get_issue_relationships.py" not in runner.scripts(), "an unneeded read-back ran")
    expect_equal(json.loads(capsys.readouterr().out)["created"], 42)


def test_a_requested_blocker_keeps_the_read_back_mandatory(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    runner = FakeRunner()
    runner.fail["get_issue_relationships.py"] = gh_runner.RunResult(3, "", "graphql down")
    expect_equal(file_with(tmp_path, runner, "--blocked-by", "5"), 1)
    expect_equal(json.loads(capsys.readouterr().out)["created"], 42)


def test_a_requested_parent_keeps_the_read_back_mandatory(tmp_path: Path) -> None:
    runner = FakeRunner()
    runner.fail["get_issue_relationships.py"] = gh_runner.RunResult(3, "", "graphql down")
    expect_equal(file_with(tmp_path, runner, "--parent", "9"), 1)
    expect("get_issue_relationships.py" in runner.scripts(), "the read-back was skipped")
