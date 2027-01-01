"""Queue parsing, hardening, classification, ranking, and author trust."""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

import pytest

from scripts.factory import loop_queue
from tests.factory.factory_helpers import (
    ATTEMPTED_LABEL,
    CONFIG,
    JUDGE,
    check_close,
    check_contains,
    check_equal,
    check_true,
    fenced,
    issue,
)

READY_BODY = "Failed runs: 20\nRetries: 1"


if TYPE_CHECKING:
    from scripts.factory.loop_core import Json, JsonObject


def _body(raw_json: str) -> str:
    return f"```friction-finding\n{raw_json}\n```\n"


def _numbers(queue: JsonObject, group: str) -> list[Json]:
    return [entry["issue"] for entry in cast("list[JsonObject]", queue[group])]


def _counts(queue: JsonObject) -> JsonObject:
    return cast("JsonObject", queue["counts"])


def _problems(queue: JsonObject, group: str) -> str:
    return "\n".join(cast("list[str]", cast("list[JsonObject]", queue[group])[0]["problems"]))


def test_fenced_block() -> None:
    finding = loop_queue.parse_finding(fenced(), JUDGE)
    check_equal(finding.source, "fenced", "source")
    check_equal(finding.friction_class, "flaky-ci", "friction_class")
    check_equal(finding.failed_runs, 12, "failed_runs")
    check_equal(
        finding.cost,
        {"tokens": 100000.0, "wall_minutes": 5.0, "retries": 3.0, "blocked_hours": 0.5},
        "cost",
    )
    check_equal(finding.evidence, ["run 1", "run 2"], "evidence")
    check_equal(finding.suspected_root_cause, "cache miss", "suspected_root_cause")
    check_equal(finding.problems, [], "problems")


def test_fenced_wins_over_prose() -> None:
    body = fenced(failed_runs=11) + "\nFailed runs: 99\n"
    check_equal(loop_queue.parse_finding(body, JUDGE).failed_runs, 11, "failed_runs")


def test_broken_fenced_json_falls_back_to_prose() -> None:
    body = "```friction-finding\n{not json\n```\nFailed runs: 14\nRetries: 2"
    finding = loop_queue.parse_finding(body, JUDGE)
    check_equal(finding.source, "prose", "source")
    check_equal(finding.failed_runs, 14, "failed_runs")


def test_prose_fallback() -> None:
    body = (
        "Friction class: slow-tests\n"
        "Failed runs: 1,250\n"
        "Tokens: 2,500,000\n"
        "Retries: 4\n"
        "Wall time minutes: 12.5\n"
        "Blocked hours: 1.5\n"
    )
    finding = loop_queue.parse_finding(body, JUDGE)
    check_equal(finding.source, "prose", "source")
    check_equal(finding.friction_class, "slow-tests", "friction_class")
    check_equal(finding.failed_runs, 1250, "failed_runs")
    check_equal(
        finding.cost,
        {"tokens": 2500000.0, "retries": 4.0, "wall_minutes": 12.5, "blocked_hours": 1.5},
        "cost",
    )


def test_prose_is_case_insensitive_and_tolerates_bold() -> None:
    finding = loop_queue.parse_finding("**FAILED RUNS**: 10\n**wall:** 3", JUDGE)
    check_equal(finding.failed_runs, 10, "failed_runs")
    check_equal(finding.cost, {"wall_minutes": 3.0}, "cost")


@pytest.mark.parametrize("body", [None, ""])
def test_empty_body(body: str | None) -> None:
    finding = loop_queue.parse_finding(body, JUDGE)
    check_equal(finding.failed_runs, None, "failed_runs")
    check_equal(finding.cost, {}, "cost")
    check_equal(finding.source, "none", "source")


@pytest.mark.parametrize(
    "raw",
    [
        '{"failed_runs": 12, "cost": {"tokens": NaN}}',
        '{"failed_runs": 12, "cost": {"tokens": Infinity}}',
        '{"failed_runs": 12, "cost": {"tokens": -Infinity}}',
        '{"failed_runs": 12, "cost": {"tokens": 1e999}}',
    ],
)
def test_non_finite_json_is_rejected(raw: str) -> None:
    queue = loop_queue.build_queue([issue(1, _body(raw))], CONFIG)
    check_equal(_numbers(queue, "needs_format"), [1], "needs_format")
    check_equal(queue["ready"], [], "ready")


@pytest.mark.parametrize(
    ("raw", "fragment"),
    [
        ('{"failed_runs": 12, "cost": {"tokens": -5, "retries": 1}}', "cost.tokens"),
        ('{"failed_runs": 12, "cost": {"retries": "two"}}', "cost.retries"),
        ('{"failed_runs": 12, "cost": {"retries": true}}', "cost.retries"),
        ('{"failed_runs": -3, "cost": {"retries": 1}}', "failed_runs"),
        ('{"failed_runs": 2.5, "cost": {"retries": 1}}', "failed_runs"),
        ('{"failed_runs": true, "cost": {"retries": 1}}', "failed_runs"),
        ('{"failed_runs": 12, "cost": [1]}', "cost"),
    ],
)
def test_bad_values_leave_the_issue_needing_format(raw: str, fragment: str) -> None:
    finding = loop_queue.parse_finding(_body(raw), JUDGE)
    check_contains("\n".join(finding.problems), fragment)
    queue = loop_queue.build_queue([issue(1, _body(raw))], CONFIG)
    check_equal(_counts(queue)["needs_format"], 1, "unparsed count")
    check_equal(_counts(queue)["ready"], 0, "ready count")


def test_integer_too_large_for_a_float() -> None:
    raw = '{"failed_runs": 12, "cost": {"tokens": 1' + "0" * 400 + "}}"
    queue = loop_queue.build_queue([issue(1, _body(raw))], CONFIG)
    check_equal(_counts(queue)["needs_format"], 1, "unparsed count")
    check_contains(_problems(queue, "needs_format"), "cost.tokens")


def test_prose_number_that_overflows() -> None:
    body = "Failed runs: 12\nTokens: " + "9" * 400
    queue = loop_queue.build_queue([issue(1, body)], CONFIG)
    check_equal(_counts(queue)["needs_format"], 1, "unparsed count")


def test_prose_failed_runs_beyond_int_string_limit() -> None:
    body = "Failed runs: " + "9" * 5000 + "\nRetries: 1"
    queue = loop_queue.build_queue([issue(1, body)], CONFIG)
    check_equal(_counts(queue)["needs_format"], 1, "unparsed count")


def test_prose_malformed_decimal() -> None:
    queue = loop_queue.build_queue([issue(1, "Failed runs: 12\nWall: 1.2.3")], CONFIG)
    check_equal(_counts(queue)["needs_format"], 1, "unparsed count")


def test_value_above_the_sanity_bound() -> None:
    raw = '{"failed_runs": 12, "cost": {"blocked_hours": 1e308}}'
    queue = loop_queue.build_queue([issue(1, _body(raw))], CONFIG)
    check_equal(_counts(queue)["needs_format"], 1, "unparsed count")
    check_contains(_problems(queue, "needs_format"), "cost.blocked_hours", "maximum")


def test_one_bad_issue_does_not_hide_the_others() -> None:
    issues = [
        issue(1, _body('{"failed_runs": 12, "cost": {"tokens": NaN}}')),
        issue(2, "Failed runs: 20\nRetries: 3"),
        issue(3, None),
    ]
    queue = loop_queue.build_queue(issues, CONFIG)
    check_equal(_numbers(queue, "ready"), [2], "ready")
    check_equal(sorted(cast("list[int]", _numbers(queue, "needs_format"))), [1, 3], "needs_format")


def test_cost_formula() -> None:
    cost = {"tokens": 100000.0, "wall_minutes": 5.0, "retries": 3.0, "blocked_hours": 0.5}
    # 100000 / 50000 + 5 + 3 * 2 + 0.5 * 60 = 2 + 5 + 6 + 30
    check_close(loop_queue.compute_cost_agent_minutes(cost, CONFIG["cost_ranking"]), 43.0, "cost")


def test_missing_cost_parts_are_zero() -> None:
    ranking = CONFIG["cost_ranking"]
    check_close(loop_queue.compute_cost_agent_minutes({"retries": 2.0}, ranking), 4.0, "retries")
    check_close(loop_queue.compute_cost_agent_minutes({}, ranking), 0.0, "empty")


def test_needs_format_without_failed_runs() -> None:
    finding = loop_queue.parse_finding("Tokens: 500000", JUDGE)
    check_equal(loop_queue.classify_finding(finding, CONFIG), "needs_format", "status")


def test_needs_format_without_cost_part() -> None:
    finding = loop_queue.parse_finding("Failed runs: 50", JUDGE)
    check_equal(loop_queue.classify_finding(finding, CONFIG), "needs_format", "status")


def test_below_threshold_at_nine_ready_at_ten() -> None:
    nine = loop_queue.parse_finding("Failed runs: 9\nRetries: 1", JUDGE)
    ten = loop_queue.parse_finding("Failed runs: 10\nRetries: 1", JUDGE)
    check_equal(loop_queue.classify_finding(nine, CONFIG), "below_threshold", "nine")
    check_equal(loop_queue.classify_finding(ten, CONFIG), "ready", "ten")


def test_ranking_cost_then_runs_then_age() -> None:
    issues = [
        issue(1, "Failed runs: 10\nRetries: 5", "2026-03-01T00:00:00Z"),  # cost 10
        issue(2, "Failed runs: 30\nRetries: 5", "2026-03-02T00:00:00Z"),  # cost 10, more runs
        issue(3, "Failed runs: 10\nRetries: 5", "2026-02-01T00:00:00Z"),  # cost 10, older
        issue(4, "Failed runs: 10\nRetries: 50", "2026-04-01T00:00:00Z"),  # cost 100
    ]
    queue = loop_queue.build_queue(issues, CONFIG)
    check_equal(_numbers(queue, "ready"), [4, 2, 3, 1], "ready order")
    first = cast("list[JsonObject]", queue["ready"])[0]
    check_equal(first["cost_agent_minutes"], 100.0, "top cost")


def test_groups_counts_and_pr_skip() -> None:
    issues = [
        issue(1, READY_BODY),
        issue(2, "Failed runs: 3\nRetries: 1"),
        issue(3, "free text only"),
        issue(4, READY_BODY),
        issue(5, READY_BODY, pull_request={"url": "x"}),
    ]
    issues[3]["labels"] = [{"name": ATTEMPTED_LABEL}]
    queue = loop_queue.build_queue(issues, CONFIG)
    check_equal(queue["label"], "friction", "label")
    check_equal(
        queue["counts"],
        {
            "untrusted": 0,
            "shipped": 0,
            "attempted": 1,
            "blocked": 0,
            "unmeasured": 0,
            "needs_format": 1,
            "below_threshold": 1,
            "outside_cause": 0,
            "ready": 1,
            "total": 4,
        },
        "counts",
    )
    check_equal(_numbers(queue, "attempted"), [4], "attempted")
    item = cast("list[JsonObject]", queue["ready"])[0]
    wanted = {"issue", "title", "url", "created_at", "failed_runs", "cost"}
    check_true("the ready item carries its fields", holds=wanted <= set(item))


@pytest.mark.parametrize("association", ["NONE", "CONTRIBUTOR", "FIRST_TIME_CONTRIBUTOR", None])
def test_untrusted_author_is_listed_and_never_ranked(association: str | None) -> None:
    issues = [issue(1, READY_BODY), issue(6, READY_BODY, author_association=association)]
    queue = loop_queue.build_queue(issues, CONFIG)
    check_equal(_numbers(queue, "ready"), [1], "ready")
    check_equal(_numbers(queue, "untrusted"), [6], "untrusted")
    check_equal(_counts(queue)["untrusted"], 1, "untrusted count")
    check_equal(_counts(queue)["total"], 2, "total")
    listed = cast("list[JsonObject]", queue["untrusted"])[0]
    check_equal(listed["author_association"], association, "association")
    leaked = {"failed_runs", "cost"} & set(listed)
    check_equal(leaked, set(), "parsed fields leaked")
