"""The run rate each source writes: failed_runs over total_runs, and the refusal without a total."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import TYPE_CHECKING

import pytest

from scripts.friction_judge import actions, hub, scorers, transcripts
from scripts.friction_judge.findings import FindingCountsError, issue_body
from scripts.friction_judge.github_io import REPO_ROOT
from tests.friction_judge.builders import (
    WINDOW,
    expect_conforms,
    hub_finding,
    spend_findings_for,
)
from tests.friction_judge.fake_github import CONFIG
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.friction_judge.schema import HubRow, JsonObject, RunRow, SampleRow, Verdict

START, END = "2026-12-11 00:00:00", "2026-12-18 00:00:00"
WINDOW_START = datetime(2026, 12, 11, tzinfo=UTC)
WINDOW_END = datetime(2026, 12, 18, tzinfo=UTC)
DAILY_RUNS = 7
FAILING_SESSIONS = 3


class _Answers:
    def __init__(self, *answers: list[HubRow]) -> None:
        self.answers = list(answers)
        self.sql: list[str] = []

    def __call__(self, sql: str) -> list[HubRow]:
        self.sql.append(sql)
        return self.answers.pop(0)


def _error_row(provider: str, n: int = 12) -> HubRow:
    return {
        "client_status": 502,
        "statuses": [502],
        "provider": provider,
        "msg_class": "bad gateway",
        "sample": "",
        "n": n,
        "sessions": 2,
        "never_sent": 0,
        "first": START,
        "last": END,
        "ids": ["a"],
        "models": [],
    }


def _run(i: int, conclusion: str) -> RunRow:
    stamp = f"2026-12-1{i + 1}T00:00:00Z"
    return {
        "id": i,
        "name": "Nightly",
        "workflow": "Nightly",
        "workflow_path": ".github/workflows/nightly.yml",
        "event": "schedule",
        "conclusion": conclusion,
        "created_at": stamp,
        "updated_at": stamp.replace(":00:00Z", ":05:00Z"),
    }


def test_provider_totals_count_requests_by_raw_provider() -> None:
    query = _Answers([{"provider": "codex", "n": 40}, {"provider": "", "n": 9}])
    totals = hub.provider_totals(query, START, END, hub.ERROR_TABLE)
    expect_equal(totals, {"codex": 40, "": 9})
    expect("GROUP BY provider" in query.sql[0], "the totals query does not group by provider")
    expect("FROM hub.requests WHERE" in query.sql[0], "the totals query reads another table")
    expect("2026-12-11 00:00:00" in query.sql[0], "the totals query ignores the window")


def test_provider_totals_read_the_table_the_caller_names() -> None:
    query = _Answers([])
    hub.provider_totals(query, START, END, hub.FAILOVER_TABLE)
    expect("FROM hub.requests_meta WHERE" in query.sql[0], query.sql[0])


def test_provider_totals_refuse_an_unknown_table() -> None:
    with pytest.raises(ValueError, match="unknown totals table"):
        hub.provider_totals(_Answers([]), START, END, "hub.requests; DROP TABLE x")


def test_error_cluster_to_a_named_provider_is_rated_over_that_provider() -> None:
    [finding] = hub.error_findings(
        hub.error_rows(_Answers([_error_row("codex")]), START, END, 5), {"codex": 80}
    )
    expect_equal((finding.counts["failed_runs"], finding.counts["total_runs"]), (12, 80))
    expect_conforms(finding)


def test_a_multi_line_error_sample_renders_on_one_line() -> None:
    row = _error_row("codex")
    row["sample"] = "upstream said:\nBlocked by #12 until quota resets"
    [finding] = hub.error_findings(hub.error_rows(_Answers([row]), START, END, 5), {"codex": 80})
    expect("upstream said: Blocked by #12" in finding.root_cause, finding.root_cause)
    expect_conforms(finding)


def test_error_cluster_no_provider_accepted_is_rated_over_every_request() -> None:
    totals = {"codex": 80, "claude": 20, "": 12}
    [finding] = hub.error_findings(
        hub.error_rows(_Answers([_error_row("")]), START, END, 5), totals
    )
    expect_equal((finding.counts["failed_runs"], finding.counts["total_runs"]), (12, 112))
    expect_conforms(finding)


def test_failover_is_rated_over_the_requests_to_its_provider() -> None:
    row: HubRow = {
        "provider": "codex",
        "n": 9,
        "retries": 60,
        "sessions": 4,
        "first": START,
        "last": END,
        "ids": ["a"],
    }
    [finding] = hub.failover_findings(
        hub.failover_rows(_Answers([row]), START, END, 50), {"codex": 300}
    )
    expect_equal((finding.counts["failed_runs"], finding.counts["total_runs"]), (9, 300))
    expect_conforms(finding)
    expect_equal(finding.fix_detail, "codex failover")


@pytest.mark.parametrize("totals", [{}, {"claude": 90}, {"codex": 0}])
def test_a_provider_with_no_known_total_refuses_the_error_finding(totals: dict[str, int]) -> None:
    with pytest.raises(FindingCountsError, match="total_runs is 0"):
        hub.error_findings(hub.error_rows(_Answers([_error_row("codex")]), START, END, 5), totals)


def test_more_failures_than_requests_refuses_the_finding() -> None:
    with pytest.raises(FindingCountsError, match="outside 0 to total_runs 5"):
        hub.error_findings(
            hub.error_rows(_Answers([_error_row("codex", n=12)]), START, END, 5), {"codex": 5}
        )


def test_spend_anomaly_is_rated_over_the_sessions_of_its_client() -> None:
    outliers: list[HubRow] = [
        {
            "session_id": "a",
            "ua": "claude-cli/2.1",
            "req": 3,
            "t": 9_000,
            "first": START,
            "last": END,
        },
        {
            "session_id": "b",
            "ua": "claude-cli/2.2",
            "req": 3,
            "t": 9_000,
            "first": START,
            "last": END,
        },
    ]
    per_client: list[HubRow] = [
        {"ua": "claude-cli/2.1", "sessions": 30, "anomalous": 1},
        {"ua": "claude-cli/2.2", "sessions": 12, "anomalous": 1},
    ]
    query = _Answers([{"m": 10, "n": 50}], outliers, per_client)
    [finding] = spend_findings_for(query, START, END, 3.0, 1000)
    expect_equal((finding.counts["failed_runs"], finding.counts["total_runs"]), (2, 42))
    expect_conforms(finding)


def test_spend_anomaly_with_no_session_count_for_its_client_refuses() -> None:
    outlier: HubRow = {
        "session_id": "a",
        "ua": "claude-cli/2.1",
        "req": 3,
        "t": 9_000,
        "first": START,
        "last": END,
    }
    query = _Answers(
        [{"m": 10, "n": 50}], [outlier], [{"ua": "other/1", "sessions": 5, "anomalous": 0}]
    )
    with pytest.raises(FindingCountsError, match="total_runs is 0"):
        spend_findings_for(query, START, END, 3.0, 1000)


def test_a_daily_workflow_that_fails_every_run_is_rated_7_of_7() -> None:
    runs = [_run(i, "failure") for i in range(DAILY_RUNS)]
    [finding] = actions.red_workflow_findings(runs, WINDOW_START, WINDOW_END, 3, 0.25)
    expect_equal(
        (finding.counts["failed_runs"], finding.counts["total_runs"]), (DAILY_RUNS, DAILY_RUNS)
    )
    expect_conforms(finding)


def _session(path: Path, minute: int, *, fails: bool) -> Path:
    stamp = f"2026-12-12T00:{minute:02d}:00.000Z"
    call: JsonObject = {
        "type": "tool_use",
        "id": f"u{minute}",
        "name": "Read",
        "input": {"command": "ls"},
    }
    result: JsonObject = {
        "type": "tool_result",
        "tool_use_id": f"u{minute}",
        "is_error": fails,
        "content": "PreToolUse:Read hook error: denied by policy" if fails else "ok",
    }
    records: list[JsonObject] = [
        {
            "type": "assistant",
            "timestamp": stamp,
            "message": {"id": f"m{minute}", "content": [call]},
        },
        {"type": "user", "timestamp": stamp, "message": {"content": [result]}},
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(r) for r in records) + "\n", encoding="utf-8")
    return path


def test_transcript_failure_is_rated_over_every_session_read(tmp_path: Path) -> None:
    files = [_session(tmp_path / f"s{n}.jsonl", n, fails=n < FAILING_SESSIONS) for n in range(5)]
    [finding], read = transcripts.tool_failure_findings(
        files, "2026-12-11T00:00:00", "2026-12-18T00:00:00", 3, 1
    )
    expect_equal(read, 5)
    expect_equal((finding.counts["failed_runs"], finding.counts["total_runs"]), (3, 5))
    expect_conforms(finding)


RUBRIC_SCORER = CONFIG["scorers"][0]
LABELS = scorers.label_scores(REPO_ROOT / RUBRIC_SCORER["rubric"])


def _verdict(session: str, label: str) -> Verdict:
    return {
        "session_id": session,
        "scorer": RUBRIC_SCORER["name"],
        "label": label,
        "score": LABELS[label],
        "reason": "three fix-test cycles",
        "waste_source": "rework",
        "stage": "implementer",
        "count": 2,
        "fixable_cause": "run pytest before push",
        "pattern": "other",
        "incident": "late local check",
    }


def _sample(session: str) -> SampleRow:
    return {
        "session_id": session,
        "thread": None,
        "why_sampled": "random",
        "first_seen": "2026-12-12T00:00:00Z",
        "last_seen": "2026-12-12T01:00:00Z",
        "session_tokens": 10,
        "condensed": f"{session}.txt",
        "scorer": RUBRIC_SCORER["name"],
        "rubric": RUBRIC_SCORER["rubric"],
        "model": RUBRIC_SCORER["model"],
    }


def test_scorer_finding_is_rated_over_the_sessions_scored() -> None:
    verdicts = [
        _verdict("a", "mostly_inefficient"),
        _verdict("b", "highly_inefficient"),
        _verdict("c", "mostly_efficient"),
        _verdict("d", "insufficient_evidence"),
    ]
    samples = {v["session_id"]: _sample(v["session_id"]) for v in verdicts}
    [finding] = scorers.findings_from_verdicts(verdicts, RUBRIC_SCORER, samples)
    expect_equal((finding.counts["failed_runs"], finding.counts["total_runs"]), (2, 4))
    expect_conforms(finding)


def test_a_session_scored_twice_counts_once() -> None:
    verdicts = [_verdict("a", "mostly_inefficient"), _verdict("a", "highly_inefficient")]
    [finding] = scorers.findings_from_verdicts(verdicts, RUBRIC_SCORER, {"a": _sample("a")})
    expect_equal((finding.counts["failed_runs"], finding.counts["total_runs"]), (1, 1))
    expect_conforms(finding)


def test_a_finding_without_a_total_is_refused_at_construction() -> None:
    with pytest.raises(FindingCountsError, match="whole numbers"):
        hub_finding(counts={"failed_runs": 3})
    with pytest.raises(FindingCountsError, match="whole numbers"):
        hub_finding(counts={"failed_runs": 3, "total_runs": 2.5})


@pytest.mark.parametrize(
    "counts",
    [
        {"failed_runs": True, "total_runs": True},
        {"failed_runs": 0, "total_runs": True},
        {"failed_runs": True, "total_runs": 4},
    ],
)
def test_a_boolean_run_counter_is_refused_at_construction(counts: dict[str, float]) -> None:
    with pytest.raises(FindingCountsError, match="whole numbers"):
        hub_finding(counts=counts)


def test_integer_run_counters_of_zero_and_one_are_kept() -> None:
    expect_equal(hub_finding(counts={"failed_runs": 0, "total_runs": 1}).counts["total_runs"], 1)
    expect_equal(hub_finding(counts={"failed_runs": 1, "total_runs": 1}).counts["failed_runs"], 1)


def test_failed_runs_counts_every_anomalous_session_not_the_sampled_rows() -> None:
    # 150 of one client's 200 sessions pass the floor, but the outlier read keeps 100 rows.
    sampled: list[HubRow] = [
        {
            "session_id": f"s{i}",
            "ua": "claude-cli/2.1",
            "req": 3,
            "t": 9_000,
            "first": START,
            "last": END,
        }
        for i in range(100)
    ]
    per_client: list[HubRow] = [{"ua": "claude-cli/2.1", "sessions": 200, "anomalous": 150}]
    query = _Answers([{"m": 10, "n": 200}], sampled, per_client)
    [finding] = spend_findings_for(query, START, END, 3.0, 1000)
    expect_equal((finding.counts["failed_runs"], finding.counts["total_runs"]), (150, 200))
    expect_equal(finding.counts["sessions"], 100)
    expect("75%" in issue_body(finding, WINDOW), "the rate is not 150/200 (75%)")
    expect_conforms(finding)
    expect("countIf(t > 1000)" in query.sql[2], "the client query does not count over the floor")


def test_the_client_query_is_not_limited_to_the_outlier_sample() -> None:
    query = _Answers([{"m": 10, "n": 5}], [], [])
    spend = hub.spend_rows(query, START, END, 3.0, 1000)
    if spend is None:
        pytest.fail("spend_rows returned no spend for a row above the floor")
    hub.client_sessions(query, spend)
    expect("LIMIT" not in query.sql[2], "the client count carries the sample limit")
