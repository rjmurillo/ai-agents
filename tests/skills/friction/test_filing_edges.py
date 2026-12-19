"""file_issue edge cases: what is read back, what a failed create reports, and label checks."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from tests.lib.expectations import expect, expect_equal
from tests.skills.friction.fake_runner import FakeRunner, file_with
from tests.skills.friction.skill_modules import gh_runner, read_state

if TYPE_CHECKING:
    from pathlib import Path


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


def _timeout_envelope(existing: gh_runner.JsonValue) -> str:
    data: dict[str, gh_runner.JsonValue] | None = {"existing_issue": existing}
    if existing is None:
        data = None
    error = {"Message": "gh issue create timed out after 60s", "Code": 3, "Type": "Timeout"}
    return json.dumps({"Success": False, "Data": data, "Error": error})


def test_a_timed_out_create_that_names_an_issue_reports_it_as_created(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    runner = FakeRunner()
    named = {"number": 77, "url": "https://github.com/o/r/issues/77"}
    runner.fail["new_issue.py"] = gh_runner.RunResult(3, _timeout_envelope(named), "")
    expect_equal(file_with(tmp_path, runner), 1)
    payload = json.loads(capsys.readouterr().out)
    expect_equal(payload["created"], 77)
    expect("#77" in payload["error"], str(payload))
    expect_equal(runner.scripts(), ["new_issue.py"])


@pytest.mark.parametrize(
    "existing", [None, {"number": True}, {"number": 0}, {"number": "77"}, {"url": "u"}, 77]
)
def test_a_timed_out_create_with_no_usable_match_is_unknown_and_exits_three(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], existing: gh_runner.JsonValue
) -> None:
    runner = FakeRunner()
    runner.fail["new_issue.py"] = gh_runner.RunResult(3, _timeout_envelope(existing), "")
    expect_equal(file_with(tmp_path, runner), 3)
    captured = capsys.readouterr()
    expect_equal(captured.out, "")
    expect("create outcome is unknown" in captured.err, captured.err)


def test_a_usage_failure_from_the_create_is_not_called_unknown(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    runner = FakeRunner()
    runner.fail["new_issue.py"] = gh_runner.RunResult(2, "", "bad title")
    expect_equal(file_with(tmp_path, runner), 2)
    expect("unknown" not in capsys.readouterr().err, "a usage error was called unknown")


def test_an_envelope_that_is_not_json_names_no_issue(tmp_path: Path) -> None:
    runner = FakeRunner()
    runner.fail["new_issue.py"] = gh_runner.RunResult(3, "not json", "boom")
    expect_equal(file_with(tmp_path, runner), 3)


@pytest.mark.parametrize("dry_run", [[], ["--dry-run"]])
@pytest.mark.parametrize(
    ("source", "label"),
    [
        ("agent", "source:human"),
        ("human", "source:agent"),
        ("agent", "SOURCE:Human"),
        ("agent", " source:human "),
        ("agent", "bug,source:human"),
    ],
)
def test_a_source_label_that_conflicts_with_source_is_refused_before_any_call(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    source: str,
    label: str,
    dry_run: list[str],
) -> None:
    runner = FakeRunner()
    code = file_with(tmp_path, runner, "--source", source, "--label", label, *dry_run)
    expect_equal(code, 2)
    expect_equal(runner.calls, [])
    captured = capsys.readouterr()
    expect_equal(captured.out, "")
    expect("conflicts with --source" in captured.err, captured.err)


@pytest.mark.parametrize(
    ("source", "labels"),
    [
        ("agent", ["source:agent"]),
        ("human", ["source:human", "bug"]),
        ("agent", ["SOURCE:AGENT", "enhancement,docs"]),
        ("agent", ["source:agentic", "mysource:human"]),
        ("agent", ["bug"]),
    ],
)
def test_ordinary_and_matching_labels_still_file(
    tmp_path: Path, source: str, labels: list[str]
) -> None:
    runner = FakeRunner()
    extra = [arg for label in labels for arg in ("--label", label)]
    expect_equal(file_with(tmp_path, runner, "--source", source, *extra), 0)
    expect("new_issue.py" in runner.scripts(), "the issue was not created")


def test_an_auth_failure_on_create_exits_four(tmp_path: Path) -> None:
    # ADR-035: auth stays 4, apart from 3, so the caller fixes its login and does not retry.
    runner = FakeRunner()
    runner.fail["new_issue.py"] = gh_runner.RunResult(4, "", "gh auth: not logged in")
    expect_equal(file_with(tmp_path, runner), 4)
    expect_equal(runner.scripts(), ["new_issue.py"])


def test_an_auth_failure_in_read_state_exits_four() -> None:
    runner = FakeRunner()
    runner.fail["get_issue_context.py"] = gh_runner.RunResult(4, "", "gh auth: not logged in")
    expect_equal(read_state.main(["--issue", "7"], runner=runner), 4)
