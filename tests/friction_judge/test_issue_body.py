"""The issue body: friction schema v1 lines, the run rate, and the fix target."""

from __future__ import annotations

import re

import pytest

from scripts.friction_judge.filing_gate import check_body
from scripts.friction_judge.findings import Cost, Finding, failure_percent, issue_body
from scripts.friction_judge.fix_target import fix_target
from tests.friction_judge.builders import WINDOW, hub_finding
from tests.lib.expectations import expect, expect_equal

SPAN = "2026-12-15T10:40:28Z to 2026-12-18T02:19:28Z"


def _lines(body: str) -> list[str]:
    return body.splitlines()


def test_body_starts_with_the_identity_marker_and_validates() -> None:
    body = issue_body(hub_finding(), WINDOW)
    expect(
        body.startswith("<!-- friction-key: hub:error:503:none:auth-unavailable -->"),
        "the body does not start with the friction key marker",
    )
    result = check_body(body)
    expect(result.valid, f"the body breaks schema v1: {result.errors}")
    expect_equal(result.labels, ["friction"])


def test_cost_lines_say_measured_with_the_time_span() -> None:
    body = issue_body(hub_finding(cost=Cost(unit="excess_tokens", value=10, tokens=10)), WINDOW)
    cost = _lines(body)[_lines(body).index("## Measured cost") + 2 :][:2]
    expect_equal(
        cost,
        [f"- 10 excess_tokens (measured, {SPAN})", f"- 10 tokens (measured, {SPAN})"],
    )


def test_run_rate_leads_the_evidence_and_the_other_counts_follow() -> None:
    body = issue_body(hub_finding(), WINDOW)
    start = _lines(body).index("## Evidence") + 2
    evidence = _lines(body)[start : start + 6]
    expect_equal(
        evidence[:3],
        ["- failed_runs: 611", "- total_runs: 5000", "- failure_rate: 611/5000 (12%)"],
    )
    expect_equal(
        evidence[3:],
        [
            f"- failed_requests: 611 ({SPAN})",
            f"- sessions: 564 ({SPAN})",
            "- Record ids: `s1`",
        ],
    )


def test_a_daily_workflow_that_fails_every_run_reads_100_percent() -> None:
    counts: dict[str, float] = {"failed_runs": 7, "total_runs": 7}
    body = issue_body(hub_finding(counts=counts), WINDOW)
    expect("- failure_rate: 7/7 (100%)" in body, "7 of 7 did not read 7/7 (100%)")


@pytest.mark.parametrize(
    ("failed", "total", "percent"),
    [(7, 7, 100), (0, 4, 0), (1, 3, 33), (2, 3, 67), (1, 8, 13), (3, 8, 38), (1, 200, 1)],
)
def test_failure_percent_rounds_half_up(failed: int, total: int, percent: int) -> None:
    expect_equal(failure_percent(failed, total), percent)


def test_fix_target_is_the_last_section_and_one_line() -> None:
    lines = _lines(issue_body(hub_finding(), WINDOW))
    cause = lines.index("## Suspected root cause")
    target = lines.index("## Fix target")
    expect(cause < target, "the fix target does not follow the root cause")
    expect_equal(lines[target + 1 :], ["", "environment and runner config: none status 503"])


@pytest.mark.parametrize(
    ("key", "friction_class", "target"),
    [
        ("hub:error:503:none:x", "model-provider", "environment and runner config"),
        ("hub:failover:codex", "model-provider", "model routing"),
        ("hub:spend-anomaly:claude-cli", "model-provider", "model routing"),
        ("actions:red:pytest", "agent-tool", "codebase"),
        ("transcripts:tool-failure:abc", "agent-requirements", "AGENTS.md and rules"),
        ("transcripts:tool-failure:abc", "agent-tool", "codebase"),
        ("scorer:s:i", "agent-prior-run", "skill files"),
        ("scorer:s:i", "agent-requirements", "AGENTS.md and rules"),
        ("scorer:s:i", "agent-tool", "codebase"),
        ("scorer:s:i", "model-provider", "model routing"),
    ],
)
def test_fix_target_map(key: str, friction_class: str, target: str) -> None:
    expect_equal(fix_target(key, friction_class), target)


def test_a_fix_target_the_skill_does_not_list_would_fail_the_body() -> None:
    body = issue_body(hub_finding(), WINDOW).replace(
        "environment and runner config:", "an unlisted target:"
    )
    result = check_body(body)
    expect(not result.valid, "an unlisted fix target passed the gate")
    expect(any("Fix target" in e for e in result.errors), f"errors: {result.errors}")


def test_an_html_comment_in_free_text_does_not_reach_the_body() -> None:
    page = "<!--[if lt IE 7]> <html class='no-js'> <![endif]-->"
    body = issue_body(hub_finding(root_cause=f"attempts = 0. Error: `{page}`"), WINDOW)
    openers = [line for line in _lines(body) if "<!--" in line]
    expect_equal(openers, ["<!-- friction-key: hub:error:503:none:auth-unavailable -->"])
    result = check_body(body)
    expect(result.valid, f"an HTML error page made the body invalid: {result.errors}")


def test_the_body_has_no_blocker_or_state_marker() -> None:
    body = issue_body(hub_finding(), WINDOW)
    expect(not re.search(r"(?i)blocked by|depends on", body), "the body carries a blocker")


BLOCKER = "Blocked by #12, which has to land first."


def _scorer_finding(cause: str, reason: str = "three fix-test cycles") -> Finding:
    return hub_finding(
        key="scorer:factory-efficiency:late-local-check",
        friction_class="agent-prior-run",
        source="scorer:factory-efficiency",
        root_cause=cause,
        fix_detail="implementer",
        score={"scorer": "factory-efficiency", "score": 0.4, "reason": reason},
    )


def test_a_scorer_cause_that_starts_a_line_with_a_blocker_still_validates() -> None:
    body = issue_body(_scorer_finding(f"Run pytest before push.\n{BLOCKER}"), WINDOW)
    result = check_body(body)
    expect(result.valid, f"a scorer cause stalled the gate: {result.errors}")
    expect(f"> {BLOCKER}" in body, "the scorer cause lost its text")
    expect("> Run pytest before push." in body, "the first line is not quoted")


@pytest.mark.parametrize("phrase", ["Blocked by #12", "Depends on #7", "Blocking #3", "Blocks #9"])
def test_every_blocker_phrase_the_validator_rejects_is_safe_when_quoted(phrase: str) -> None:
    plain = hub_finding(root_cause=phrase)
    expect(not check_body(issue_body(plain, WINDOW)).valid, f"{phrase!r} passes unquoted")
    quoted = _scorer_finding(phrase)
    expect(check_body(issue_body(quoted, WINDOW)).valid, f"{phrase!r} fails when quoted")


def test_a_blank_line_in_a_scorer_cause_stays_inside_the_quote() -> None:
    lines = issue_body(_scorer_finding("one\n\ntwo"), WINDOW).splitlines()
    start = lines.index("## Suspected root cause")
    expect_equal(lines[start + 2 : start + 5], ["> one", ">", "> two"])


def test_a_newline_in_the_scorer_reason_does_not_start_a_bare_line() -> None:
    body = issue_body(_scorer_finding("cause", reason=f"slow\n{BLOCKER}"), WINDOW)
    expect(check_body(body).valid, f"a verdict reason stalled the gate: {check_body(body).errors}")
    expect(f"- reason: slow {BLOCKER}" in body, "the reason lost its text")


def test_a_hub_cause_is_not_quoted() -> None:
    body = issue_body(hub_finding(root_cause="plain cause"), WINDOW)
    expect("\nplain cause\n" in body, "a non-scorer cause was quoted")


@pytest.mark.parametrize("stage", ["", "   ", "\n\t"])
def test_a_blank_scorer_stage_still_gives_a_body_that_validates(stage: str) -> None:
    finding = _scorer_finding("Run pytest before push.")
    finding = Finding.from_dict({**finding.to_dict(), "fix_detail": stage})
    body = issue_body(finding, WINDOW)
    result = check_body(body)
    expect(result.valid, f"a blank stage stalled the gate: {result.errors}")
    target = body.rstrip("\n").splitlines()[-1]
    expect(target.endswith(f"scorer:factory-efficiency: {finding.title}"), target)


def test_a_fix_detail_with_text_is_written_unchanged() -> None:
    body = issue_body(_scorer_finding("cause"), WINDOW)
    expect_equal(body.rstrip("\n").splitlines()[-1], "skill files: implementer")
