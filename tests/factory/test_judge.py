"""Issues the friction judge files: parsing, units, thresholds, and queue order."""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

import pytest

from scripts.factory import loop_judge, loop_queue
from tests.factory import judge_fixtures
from tests.factory.factory_helpers import (
    CONFIG,
    JUDGE,
    check_contains,
    check_equal,
    check_flag,
    check_in,
    fenced,
    issue,
)

if TYPE_CHECKING:
    from scripts.factory.loop_core import JsonObject

TOKENS_ISSUE = 8184
TOOL_ISSUE = 8188
SCORER_ISSUE = 8195
WORKFLOW_ISSUE = 8186
ABOVE_THRESHOLD_RUNS = 11
TOKEN_COUNT = 5275108528.0
FRESH_TOKEN_COUNT = 4200000000.0


def _body(cost: list[str], evidence: list[str]) -> str:
    lines = [
        "Friction class: `x`. Source: `y`.",
        "",
        "## Measured cost",
        "",
        *[f"- {line}" for line in cost],
        "",
        "## Evidence",
        "",
        *[f"- {line}" for line in evidence],
        "",
        "## Suspected root cause",
        "",
        "the cause",
    ]
    return "\n".join(lines)


def _parse(body: str) -> loop_queue.ParsedFinding:
    return loop_queue.parse_finding(body, JUDGE)


def _status(finding: loop_queue.ParsedFinding) -> str:
    return loop_queue.classify_finding(finding, CONFIG)


def test_tool_failure_issue() -> None:
    finding = _parse(judge_fixtures.TOOL_FAILURE)
    check_equal(finding.source, "judge", "source")
    check_equal(finding.friction_class, "agent-tool", "friction_class")
    check_equal(finding.failed_runs, ABOVE_THRESHOLD_RUNS, "failed_runs")
    check_equal(finding.cost, {"retries": 11.0}, "cost")
    check_equal(finding.metric, "failure_rate", "metric")
    check_equal(finding.problems, [], "problems")
    check_equal(_status(finding), "ready", "status")


def test_evidence_holds_the_record_ids_and_the_evidence_lines() -> None:
    finding = _parse(judge_fixtures.TOOL_FAILURE)
    check_equal(finding.evidence[:3], ["2d557bd4", "492bcdbd", "6393bb1c"], "record ids")
    check_in(f"failed_tool_calls: 11 {judge_fixtures.WINDOW}", finding.evidence, "evidence line")
    check_equal([line for line in finding.evidence if "Record ids" in line], [], "ids line")


def test_director_finding_carries_its_violation_id_into_the_queue() -> None:
    key = "director:settlement"
    citation = "Related factory violation `V001`."
    body = f"<!-- friction-key: {key} -->\n" + _body(
        ["11 failed_tool_calls (measured)"],
        ["failed_runs: 11", "total_runs: 12", citation],
    )
    queue = loop_queue.build_queue([issue(1, body)], CONFIG)
    [item] = cast("list[JsonObject]", queue["ready"])
    check_equal(item["friction_key"], key, "director key")
    check_in(citation, cast("list[str]", item["evidence"]), "violation citation")
    check_equal(item["failed_runs"], 11, "measured failed runs")


def test_root_cause_stops_at_the_footer() -> None:
    cause = _parse(judge_fixtures.TOOL_FAILURE).suspected_root_cause
    check_flag(cause.startswith("The normalized failure"), "start", expected=True)
    check_flag(cause.endswith("pays for the same failure again."), "end", expected=True)
    check_flag("Filed by" in cause or "Step 0" in cause, "footer", expected=False)


def test_root_cause_stops_at_the_next_section() -> None:
    cause = _parse(judge_fixtures.SCORER).suspected_root_cause
    check_equal(
        cause,
        "Run a cheap static and proxy preflight before launching paid baseline runners.",
        "cause",
    )


def test_root_cause_stops_at_the_next_heading_when_there_is_no_footer() -> None:
    body = judge_fixtures.TOOL_FAILURE.replace(judge_fixtures.FOOTER, "")
    body = body.replace("## Step 0", "## Another heading", 1)
    cause = _parse(body).suspected_root_cause
    check_flag(cause.endswith("pays for the same failure again."), "end", expected=True)
    check_flag("Another heading" in cause or "Q3" in cause, "next section", expected=False)


def test_excess_tokens_are_not_counted_twice() -> None:
    finding = _parse(judge_fixtures.SPEND_ANOMALY)
    check_equal(finding.cost, {"tokens": TOKEN_COUNT}, "cost")
    check_equal(finding.metric, "tokens_per_successful_outcome", "metric")
    check_equal(finding.failed_runs, 14, "failed_runs")


def test_tokens_alone_count_as_tokens() -> None:
    finding = _parse(_body(["100 tokens (w)"], ["sessions: 12 (w)"]))
    check_equal(finding.cost, {"tokens": 100.0}, "cost")


def test_scored_sessions_is_the_last_resort_count() -> None:
    finding = _parse(judge_fixtures.SCORER)
    check_equal(finding.failed_runs, 1, "failed_runs")
    check_equal(finding.cost, {"retries": 5.0}, "cost")
    check_equal(finding.metric, "retry_count", "metric")
    check_equal(finding.friction_class, "agent-prior-run", "friction_class")
    check_equal(_status(finding), "below_threshold", "status")


def test_runner_minutes_count_as_wall_minutes() -> None:
    finding = _parse(judge_fixtures.RED_WORKFLOW)
    check_equal(finding.cost, {"wall_minutes": 2.0}, "cost")
    check_equal(finding.failed_runs, 7, "failed_runs from failed_runs")
    check_equal(finding.metric, "failure_rate", "metric")
    check_equal(finding.total_runs, 7, "total_runs from completed_runs")
    check_equal(_status(finding), "ready", "ready on the rate path: 7 of 7 runs failed")


@pytest.mark.parametrize(
    ("evidence", "expected"),
    [
        (["scored_sessions: 3 (w)", "failed_runs: 2 (w)", "sessions: 1 (w)"], 2),
        (["sessions: 3 (w)", "failed_runs: 40 (w)"], 40),
        (["scored_sessions: 3 (w)", "sessions: 1 (w)"], 1),
        (["scored_sessions: 3 (w)", "failed_runs: 2 (w)"], 2),
        (["scored_sessions: 3 (w)"], 3),
    ],
)
def test_failed_runs_key_order(evidence: list[str], expected: int) -> None:
    finding = _parse(_body(["4 failed_requests (w)"], evidence))
    check_equal(finding.failed_runs, expected, "failed_runs")


@pytest.mark.parametrize(
    ("unit", "part"),
    [
        ("failed_requests", "retries"),
        ("failed_tool_calls", "retries"),
        ("failed_tool_calls_events", "retries"),
        ("iteration_cycles_events", "retries"),
        ("rework_events", "retries"),
        ("flailing_events", "retries"),
        ("retries", "retries"),
        ("session_tokens", "tokens"),
        ("wall_minutes", "wall_minutes"),
        ("blocked_hours", "blocked_hours"),
        ("runner_minutes_on_failed_runs", "wall_minutes"),
        ("excess_tokens", "tokens"),
    ],
)
def test_every_known_unit_maps_to_a_cost_part(unit: str, part: str) -> None:
    finding = _parse(_body([f"7 {unit} (w)"], ["sessions: 12 (w)"]))
    check_equal(finding.cost, {part: 7.0}, "cost")
    check_equal(finding.problems, [], "problems")


def test_two_units_of_one_part_add_up() -> None:
    finding = _parse(
        _body(["3 failed_requests (w)", "4 failed_tool_calls (w)"], ["sessions: 12 (w)"])
    )
    check_equal(finding.cost, {"retries": 7.0}, "cost")


def test_the_first_mapped_unit_names_the_metric() -> None:
    cost = ["3 iteration_cycles_events (w)", "4 failed_requests (w)"]
    check_equal(_parse(_body(cost, ["sessions: 12 (w)"])).metric, "retry_count", "metric")


def test_an_unknown_unit_is_noted_and_not_counted() -> None:
    finding = _parse(_body(["3 failed_requests (w)", "9 mystery_unit (w)"], ["sessions: 12 (w)"]))
    check_equal(finding.cost, {"retries": 3.0}, "cost")
    check_equal(finding.problems, ["unknown cost unit 'mystery_unit'"], "problems")
    check_equal(_status(finding), "ready", "status")


def test_an_issue_with_no_known_unit_is_unparsed() -> None:
    finding = _parse(_body(["9 mystery_unit (w)"], ["sessions: 12 (w)"]))
    check_equal(finding.cost, {}, "cost")
    check_equal(_status(finding), "needs_format", "status")


def test_a_missing_run_count_is_unparsed() -> None:
    finding = _parse(_body(["3 failed_requests (w)"], ["requests: 99 (w)"]))
    check_equal(finding.failed_runs, None, "failed_runs")
    check_equal(_status(finding), "needs_format", "status")


@pytest.mark.parametrize(
    ("cost", "evidence", "fragment"),
    [
        (["1.2.3 failed_requests (w)"], ["sessions: 12 (w)"], "is not a number"),
        (["3 failed_requests (w)"], ["sessions: 1.5 (w)"], "is not a whole number"),
        (["99999999999999 tokens (w)"], ["sessions: 12 (w)"], "cost.tokens"),
        (["3 failed_requests (w)"], ["sessions: 99999999999 (w)"], "failed_runs"),
    ],
)
def test_unreadable_values_make_the_issue_unparsed(
    cost: list[str], evidence: list[str], fragment: str
) -> None:
    finding = _parse(_body(cost, evidence))
    check_contains("\n".join(finding.problems), fragment)
    check_equal(_status(finding), "needs_format", "status")


def test_a_fenced_block_wins_over_the_judge_format() -> None:
    finding = _parse(fenced() + judge_fixtures.TOOL_FAILURE)
    check_equal(finding.source, "fenced", "source")


def test_prose_is_still_the_fallback() -> None:
    finding = _parse("Failed runs: 20\nRetries: 1")
    check_equal(finding.source, "prose", "source")
    check_equal(finding.failed_runs, 20, "failed_runs")


def test_a_body_without_the_cost_section_is_not_a_judge_body() -> None:
    check_flag(loop_judge.is_judge_body("Friction class: `x`."), "plain", expected=False)
    check_flag(loop_judge.is_judge_body(judge_fixtures.SCORER), "judge", expected=True)


def test_a_class_without_backticks_reads_as_empty() -> None:
    body = _body(["3 failed_requests (w)"], ["sessions: 12 (w)"]).replace("`x`", "x")
    check_equal(_parse(body).friction_class, "", "friction_class")


def test_queue_orders_the_judge_issues_by_cost() -> None:
    issues = [
        issue(WORKFLOW_ISSUE, judge_fixtures.RED_WORKFLOW),
        issue(TOOL_ISSUE, judge_fixtures.TOOL_FAILURE),
        issue(SCORER_ISSUE, judge_fixtures.SCORER),
        issue(TOKENS_ISSUE, judge_fixtures.SPEND_ANOMALY),
    ]
    queue = loop_queue.build_queue(issues, CONFIG)
    ready = cast("list[JsonObject]", queue["ready"])
    below = cast("list[JsonObject]", queue["below_threshold"])
    wanted = [TOKENS_ISSUE, TOOL_ISSUE, WORKFLOW_ISSUE]
    check_equal([entry["issue"] for entry in ready], wanted, "ready")
    check_equal([entry["issue"] for entry in below], [SCORER_ISSUE], "below")
    check_equal(
        queue["counts"],
        {
            "untrusted": 0,
            "shipped": 0,
            "attempted": 0,
            "blocked": 0,
            "unmeasured": 0,
            "needs_format": 0,
            "below_threshold": 1,
            "ready": 3,
            "total": 4,
        },
        "counts",
    )
    check_equal(ready[0]["metric"], "tokens_per_successful_outcome", "metric")


def test_fresh_token_spend_counts_once_as_tokens() -> None:
    finding = _parse(judge_fixtures.FRESH_SPEND)
    check_equal(finding.cost, {"tokens": FRESH_TOKEN_COUNT}, "cost")
    check_equal(finding.metric, "tokens_per_successful_outcome", "metric")
    check_equal(finding.failed_runs, 14, "failed_runs")
    check_equal(finding.problems, [], "problems")
    check_equal(_status(finding), "ready", "status")


@pytest.mark.parametrize("unit", ["tokens", "fresh_tokens"])
def test_plain_token_units_yield_to_either_excess_unit(unit: str) -> None:
    for excess in ("excess_tokens", "excess_fresh_tokens"):
        cost = [f"10 {excess} (w)", f"99 {unit} (w)"]
        finding = _parse(_body(cost, ["sessions: 12 (w)"]))
        check_equal(finding.cost, {"tokens": 10.0}, f"{unit} with {excess}")


def test_fresh_tokens_alone_count_as_tokens() -> None:
    finding = _parse(_body(["99 fresh_tokens (w)"], ["sessions: 12 (w)"]))
    check_equal(finding.cost, {"tokens": 99.0}, "cost")
