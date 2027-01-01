"""Queue status from GitHub native state: labels and dependencies, never comments."""

from __future__ import annotations

from types import SimpleNamespace
from typing import cast

import pytest

from scripts.factory import improvement_loop as cli
from scripts.factory import loop_github as github
from scripts.factory import loop_queue
from scripts.factory.loop_core import EXIT_OK, Comment, Issue, Json, JsonObject
from tests.factory import judge_fixtures
from tests.factory.factory_helpers import (
    ATTEMPTED_LABEL,
    CONFIG,
    REAL_CONFIG,
    check_equal,
    check_flag,
    issue,
    printed,
)

LABELS = REAL_CONFIG["state_labels"]
READY_BODY = "Failed runs: 20\nRetries: 1"
SESSIONS_BODY = (
    "Friction class: `agent-tool`. Source: `transcripts`.\n\n## Measured cost\n\n"
    "- 8 failed_tool_calls (w)\n\n## Evidence\n\n- sessions: 7 (w)\n- failed_tool_calls: 8 (w)\n"
)
UNMEASURED_BODY = (
    "Friction class: `agent-tool`. Source: `audit`.\n\n## Measured cost\n\n"
    "- cost: unmeasured\n- Reason: no scanner reads this signal\n"
    "- Closing measurement: add the scanner\n\n## Evidence\n\n"
    "- failed_runs: unmeasured\n- total_runs: unmeasured\n- failure_rate: unmeasured\n"
)
AUDIT_BODY = (
    "Friction class: `eval-practice`. Source: `audit`.\n\n## Guidance\nWrite the eval first.\n\n"
    "## Gap\n- A new skill is outside the gate.\n"
)
MISSING_RUNS = "## Evidence: failed_runs (or sessions, scored_sessions)"
MISSING_COST = "## Measured cost: a line with a known unit"


def _labeled(
    number: int,
    body: str,
    *names: str,
    author_association: str = "OWNER",
    issue_dependencies_summary: Json = None,
) -> Issue:
    labels = cast("Json", [{"name": name} for name in names])
    return issue(
        number,
        body,
        labels=labels,
        author_association=author_association,
        issue_dependencies_summary=issue_dependencies_summary,
    )


def _status_of(one: Issue) -> str:
    queue = loop_queue.build_queue([one], CONFIG)
    found = [status for status in loop_queue.STATUSES if cast("list[Json]", queue[status])]
    check_equal(len(found), 1, "one status")
    return found[0]


def _item(one: Issue, status: str) -> JsonObject:
    queue = loop_queue.build_queue([one], CONFIG)
    return cast("list[JsonObject]", queue[status])[0]


def _summary(blocked_by: int, closed: int = 0) -> Json:
    return {
        "blocked_by": blocked_by,
        "blocking": 0,
        "total_blocked_by": blocked_by + closed,
        "total_blocking": 0,
    }


# Blocked: an open blocker, read from the dependency summary.


def test_an_open_blocker_makes_the_issue_blocked() -> None:
    one = issue(1, READY_BODY, issue_dependencies_summary=_summary(1))
    check_equal(_status_of(one), "blocked", "status")


def test_no_open_blocker_leaves_the_issue_on_the_normal_path() -> None:
    one = issue(1, READY_BODY, issue_dependencies_summary=_summary(0))
    check_equal(_status_of(one), "ready", "status")


def test_a_closed_blocker_no_longer_blocks() -> None:
    one = issue(1, READY_BODY, issue_dependencies_summary=_summary(0, closed=1))
    check_equal(_status_of(one), "ready", "status")


@pytest.mark.parametrize("summary", [None, {}, {"blocked_by": "1"}, {"blocked_by": None}])
def test_a_missing_or_malformed_summary_is_not_blocked(summary: Json) -> None:
    one = issue(1, READY_BODY, issue_dependencies_summary=summary)
    check_equal(_status_of(one), "ready", "status")


# Attempted: the label, never a comment.


def test_the_attempted_label_makes_the_issue_attempted() -> None:
    check_equal(_status_of(_labeled(1, READY_BODY, ATTEMPTED_LABEL)), "attempted", "status")


def test_a_label_given_as_a_plain_string_counts() -> None:
    one = issue(1, READY_BODY, labels=[ATTEMPTED_LABEL])
    check_equal(_status_of(one), "attempted", "status")


def test_another_label_does_not_make_the_issue_attempted() -> None:
    check_equal(_status_of(_labeled(1, READY_BODY, "friction", "enhancement")), "ready", "status")


def test_the_attempted_label_wins_over_a_blocker() -> None:
    one = _labeled(1, READY_BODY, ATTEMPTED_LABEL, issue_dependencies_summary=_summary(1))
    check_equal(_status_of(one), "attempted", "status")


def test_an_attempt_marker_comment_does_not_make_the_issue_attempted() -> None:
    # The queue takes no comments, so a marker comment cannot reach it.
    queue = loop_queue.build_queue([issue(1, READY_BODY, comments=2)], CONFIG)
    check_equal(queue["attempted"], [], "attempted")
    check_equal(cast("JsonObject", queue["counts"])["ready"], 1, "ready")


def test_the_queue_command_never_fetches_comments(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    issues = [issue(1, READY_BODY, comments=3), _labeled(2, READY_BODY, ATTEMPTED_LABEL)]

    def refuse(*_args: Json) -> list[Comment]:
        raise AssertionError

    monkeypatch.setattr(github, "resolve_repo_params", lambda: SimpleNamespace(owner="o", repo="r"))
    monkeypatch.setattr(github, "fetch_issues", lambda _o, _r, _label, _state: issues)
    monkeypatch.setattr(github, "fetch_comments", refuse)
    monkeypatch.setattr(github, "bot_set_labels", lambda _o, _r, _n: set())
    check_equal(cli.main(["queue"]), EXIT_OK, "exit code")
    out = printed(capsys)
    check_equal([e["issue"] for e in cast("list[JsonObject]", out["ready"])], [1], "ready")
    check_equal([e["issue"] for e in cast("list[JsonObject]", out["attempted"])], [2], "attempted")


# The rate gate through the queue.


def test_the_8186_body_is_ready_by_rate() -> None:
    item = _item(issue(8186, judge_fixtures.RED_WORKFLOW), "ready")
    check_equal(
        [item["gate_path"], item["failed_runs"], item["total_runs"], item["failure_rate"]],
        ["rate", 7, 7, 1.0],
        "gate",
    )


def test_seven_sessions_with_no_total_stay_below_threshold() -> None:
    item = _item(issue(8189, SESSIONS_BODY), "below_threshold")
    check_equal([item["gate_path"], item["total_runs"], item["failure_rate"]], [None] * 3, "gate")


def test_a_count_of_ten_takes_the_count_path() -> None:
    item = _item(issue(1, "Failed runs: 10\nRetries: 1"), "ready")
    check_equal([item["gate_path"], item["total_runs"]], ["count", None], "gate")


def test_the_fenced_format_accepts_total_runs() -> None:
    body = '```friction-finding\n{"failed_runs": 4, "total_runs": 5, "cost": {"retries": 1}}\n```\n'
    check_equal(_item(issue(1, body), "ready")["gate_path"], "rate", "gate path")


# Needs format: the named fields.


def test_a_body_with_no_evidence_and_no_cost_names_both_fields() -> None:
    item = _item(issue(8200, AUDIT_BODY), "needs_format")
    check_equal(item["missing_fields"], [MISSING_RUNS, MISSING_COST], "missing fields")


def test_a_body_with_runs_but_no_cost_names_only_the_cost() -> None:
    item = _item(issue(1, "Failed runs: 50"), "needs_format")
    check_equal(item["missing_fields"], [MISSING_COST], "missing fields")


def test_a_bad_value_adds_the_parse_problem_to_the_missing_fields() -> None:
    body = '```friction-finding\n{"failed_runs": "many", "cost": {"retries": 1}}\n```\n'
    fields = cast("list[str]", _item(issue(1, body), "needs_format")["missing_fields"])
    check_equal(fields[0], MISSING_RUNS, "first field")
    check_flag(len(fields) > 1, "parse problems follow", expected=True)


def test_only_a_needs_format_item_carries_missing_fields() -> None:
    check_flag(
        "missing_fields" in _item(issue(1, READY_BODY), "ready"), "ready item", expected=False
    )


# Unmeasured: the label or the body lines, before needs_format.


def test_the_unmeasured_body_is_unmeasured_not_needs_format() -> None:
    check_equal(_status_of(issue(1, UNMEASURED_BODY)), "unmeasured", "status")


def test_the_unmeasured_body_with_crlf_line_endings_is_unmeasured() -> None:
    crlf = UNMEASURED_BODY.replace("\r\n", "\n").replace("\n", "\r\n")
    check_equal(_status_of(issue(1, crlf)), "unmeasured", "status")


MEASURED_WITH_EXAMPLE = (
    "Friction class: `agent-tool`. Source: `transcripts`.\n\n## Measured cost\n\n"
    "- 8 failed_tool_calls (w)\n\n## Evidence\n\n- failed_runs: 20 (w)\n\n"
    "## Example\n\n```markdown\n- cost: unmeasured\n```\n"
)


def test_an_unmeasured_example_in_a_fence_in_another_section_stays_measured() -> None:
    check_equal(_status_of(issue(1, MEASURED_WITH_EXAMPLE)), "ready", "status")


def test_an_unmeasured_line_in_a_fence_inside_the_cost_section_stays_measured() -> None:
    body = (
        "## Measured cost\n\n- 8 failed_tool_calls (w)\n\n```\n- cost: unmeasured\n```\n\n"
        "## Evidence\n\n- failed_runs: 20 (w)\n"
    )
    check_equal(_status_of(issue(1, body)), "ready", "status")


def test_an_unmeasured_line_outside_the_cost_section_is_not_unmeasured() -> None:
    body = "- cost: unmeasured\n\n## Evidence\n\n- failed_runs: 20 (w)\n"
    check_flag(_status_of(issue(1, body)) == "unmeasured", "unmeasured", expected=False)


def test_the_real_unmeasured_line_after_a_fenced_example_still_reads_unmeasured() -> None:
    body = UNMEASURED_BODY.replace("## Evidence", "```\n- cost: 3\n```\n\n## Evidence", 1)
    check_equal(_status_of(issue(1, body)), "unmeasured", "status")


def test_the_unmeasured_label_alone_is_unmeasured() -> None:
    check_equal(_status_of(_labeled(1, AUDIT_BODY, LABELS["unmeasured"])), "unmeasured", "status")


def test_an_unmeasured_run_count_without_the_unmeasured_cost_needs_format() -> None:
    body = (
        "## Measured cost\n\n- 3 failed_tool_calls (w)\n\n"
        "## Evidence\n\n- failed_runs: unmeasured\n"
    )
    check_equal(_status_of(issue(1, body)), "needs_format", "status")


def test_a_blocker_wins_over_unmeasured() -> None:
    one = issue(1, UNMEASURED_BODY, issue_dependencies_summary=_summary(1))
    check_equal(_status_of(one), "blocked", "status")


# Precedence and trust.


def test_an_untrusted_author_stays_untrusted_whatever_the_labels() -> None:
    one = _labeled(1, READY_BODY, ATTEMPTED_LABEL, author_association="NONE")
    check_equal(_status_of(one), "untrusted", "status")


def test_the_counts_cover_every_status() -> None:
    counts = cast("JsonObject", loop_queue.build_queue([], CONFIG)["counts"])
    check_equal(
        list(counts),
        [
            "untrusted",
            "shipped",
            "attempted",
            "blocked",
            "unmeasured",
            "needs_format",
            "below_threshold",
            "outside_cause",
            "ready",
            "total",
        ],
        "count keys",
    )


def test_the_state_labels_are_configured() -> None:
    check_equal(
        dict(LABELS),
        {
            "attempted": "friction:attempted",
            "unmeasured": "friction:unmeasured",
            "needs_format": "friction:needs-format",
            "below_threshold": "friction:below-threshold",
            "outside_cause": "friction:outside-cause",
        },
        "labels",
    )


# Prose total runs.


def test_a_prose_total_lets_four_of_five_qualify_by_rate() -> None:
    body = "Failed runs: 4, Total runs: 5\nRetries: 1"
    check_equal(_status_of(issue(1, body)), "ready", "status")
    item = _item(issue(1, body), "ready")
    check_equal([item["total_runs"], item["gate_path"]], [5, "rate"], "rate path")


def test_a_prose_completed_runs_alias_is_read_as_the_total() -> None:
    check_equal(_status_of(issue(1, "Failed runs: 4\nCompleted runs: 5\nRetries: 1")), "ready", "s")


def test_prose_with_four_failed_runs_and_no_total_stays_below_threshold() -> None:
    check_equal(_status_of(issue(1, "Failed runs: 4\nRetries: 1")), "below_threshold", "status")


def test_a_prose_total_below_the_rate_floor_stays_below_threshold() -> None:
    body = "Failed runs: 3, Total runs: 4\nRetries: 1"
    check_equal(_status_of(issue(1, body)), "below_threshold", "status")
