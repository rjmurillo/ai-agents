"""read_state against a fake github script runner."""

from __future__ import annotations

import json

import pytest

from tests.lib.expectations import expect, expect_equal
from tests.skills.friction.fake_runner import (
    FakeRunner,
)
from tests.skills.friction.skill_modules import gh_runner, read_state


def test_state_blocked_by_open_issue() -> None:
    state = read_state.issue_state(["friction"], [5])
    expect_equal(state.state, "blocked")
    expect_equal(state.blocked_by, [5])


def test_state_attempted_label() -> None:
    expect_equal(read_state.issue_state(["friction", "friction:attempted"], []).state, "attempted")


def test_state_open_without_labels() -> None:
    expect_equal(read_state.issue_state([], []).state, "open")


@pytest.mark.parametrize(
    ("labels", "expected"),
    [
        (["friction:unmeasured", "friction:needs-format", "friction:attempted"], "unmeasured"),
        (
            ["friction:needs-format", "friction:attempted", "friction:below-threshold"],
            "needs-format",
        ),
        (["friction:attempted", "friction:below-threshold"], "attempted"),
        (["friction:below-threshold"], "below-threshold"),
        (["friction:below-threshold", "friction:outside-cause"], "below-threshold"),
        (["friction:outside-cause"], "outside-cause"),
        (["friction"], "open"),
    ],
)
def test_state_label_precedence(labels: list[str], expected: str) -> None:
    expect_equal(read_state.issue_state(labels, []).state, expected)


def test_blocked_outranks_every_label() -> None:
    expect_equal(read_state.issue_state(["friction:unmeasured"], [1]).state, "blocked")


def test_open_blockers_ignores_closed_issues() -> None:
    nodes = [gh_runner.Relation(1, "CLOSED"), gh_runner.Relation(2, "OPEN")]
    expect_equal(read_state.open_blockers(nodes), [2])
    expect_equal(read_state.open_blockers([]), [])


def test_cli_reads_labels_and_relationships_never_comments(
    capsys: pytest.CaptureFixture[str],
) -> None:
    runner = FakeRunner(
        relationships={"blocked_by": [{"number": 5, "state": "OPEN"}]},
        labels=["friction", "friction:attempted"],
    )
    code = read_state.main(["--issue", "7"], runner=runner)
    payload = json.loads(capsys.readouterr().out)
    expect_equal(code, 0)
    expect_equal(
        payload,
        {"state": "blocked", "blocked_by": [5], "labels": ["friction", "friction:attempted"]},
    )
    expect_equal(sorted(runner.scripts()), ["get_issue_context.py", "get_issue_relationships.py"])
    expect("get_issue_comments.py" not in runner.scripts(), "state must not come from comments")


@pytest.mark.parametrize(
    ("labels", "blockers"),
    [
        ([], []),
        (["friction:attempted"], []),
        (["friction:unmeasured"], [{"number": 5, "state": "OPEN"}]),
    ],
)
def test_a_closed_issue_reports_closed_before_any_other_state(
    capsys: pytest.CaptureFixture[str], labels: list[str], blockers: list[dict]
) -> None:
    runner = FakeRunner(relationships={"blocked_by": blockers}, labels=labels)
    runner.issue_state = "CLOSED"
    expect_equal(read_state.main(["--issue", "7"], runner=runner), 0)
    payload = json.loads(capsys.readouterr().out)
    expect_equal(
        (payload["state"], payload["blocked_by"], payload["labels"]), ("closed", [], labels)
    )


def test_an_open_issue_keeps_the_existing_order(capsys: pytest.CaptureFixture[str]) -> None:
    runner = FakeRunner(relationships={"blocked_by": []}, labels=["friction:unmeasured"])
    expect_equal(read_state.main(["--issue", "7"], runner=runner), 0)
    expect_equal(json.loads(capsys.readouterr().out)["state"], "unmeasured")


def test_a_context_without_a_state_is_an_external_failure() -> None:
    runner = FakeRunner()
    runner.fail["get_issue_context.py"] = gh_runner.RunResult(
        0, json.dumps({"Success": True, "Data": {"number": 7, "labels": []}, "Error": None}), ""
    )
    expect_equal(read_state.main(["--issue", "7"], runner=runner), 3)


def test_closed_outranks_blocked_in_issue_state() -> None:
    state = read_state.issue_state(["friction"], [5], closed=True)
    expect_equal((state.state, state.blocked_by), ("closed", []))


def test_cli_attempted_label_with_no_blockers(capsys: pytest.CaptureFixture[str]) -> None:
    runner = FakeRunner(relationships={"blocked_by": []}, labels=["friction:attempted"])
    expect_equal(read_state.main(["--issue", "7"], runner=runner), 0)
    expect_equal(json.loads(capsys.readouterr().out)["state"], "attempted")


@pytest.mark.parametrize("argv", [["--issue", "0"], ["--issue", "-3"], ["--issue", "x"], []])
def test_cli_rejects_bad_issue_number_as_a_usage_error(argv: list[str]) -> None:
    # ADR-035: a bad argument is 2, the same code file_issue.py returns for it.
    runner = FakeRunner()
    expect_equal(read_state.main(argv, runner=runner), 2)
    expect_equal(runner.calls, [])


def test_cli_external_failure_exit_three() -> None:
    runner = FakeRunner()
    runner.fail["get_issue_context.py"] = gh_runner.RunResult(3, "", "api down")
    expect_equal(read_state.main(["--issue", "7"], runner=runner), 3)


def test_launcher_failure_maps_to_exit_two() -> None:
    runner = FakeRunner()
    runner.fail["get_issue_context.py"] = gh_runner.RunResult(2, "", "ptk_run: no plugin root")
    expect_equal(read_state.main(["--issue", "7"], runner=runner), 2)


@pytest.mark.parametrize(
    ("returncode", "stderr", "expected"),
    [
        (2, "usage: new_issue.py: error", 2),
        (2, "ptk_run: no plugin root", 2),
        (4, "not authenticated", 4),
        (1, "logic error", 3),
        (3, "api down", 3),
        (5, "other", 3),
        (127, "not found", 3),
        (-9, "killed", 3),
    ],
)
def test_script_failure_code_keeps_config_and_auth_and_maps_the_rest_to_three(
    returncode: int, stderr: str, expected: int
) -> None:
    runner = FakeRunner()
    runner.fail["get_issue_context.py"] = gh_runner.RunResult(returncode, "", stderr)
    expect_equal(read_state.main(["--issue", "7"], runner=runner), expected)
