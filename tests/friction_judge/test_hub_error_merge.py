"""Hub error clusters that share a finding key merge, so the filer never sees a repeated key."""

from __future__ import annotations

from collections import Counter
from typing import TYPE_CHECKING, cast

from scripts.friction_judge import hub
from scripts.friction_judge.filing_gate import refuse_duplicate_keys
from tests.friction_judge.builders import expect_conforms
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from scripts.friction_judge.schema import HubRow

START, END = "2026-12-11 00:00:00", "2026-12-18 00:00:00"


def _row(
    msg_class: str, provider: str = "codex", **fields: str | int | list[str] | list[int]
) -> HubRow:
    row: dict[str, str | int | list[str] | list[int]] = {
        "client_status": 502,
        "statuses": [502],
        "provider": provider,
        "msg_class": msg_class,
        "sample": "",
        "n": 12,
        "sessions": 2,
        "never_sent": 1,
        "first": "2026-12-12 00:00:00",
        "last": "2026-12-13 00:00:00",
        "ids": ["a"],
        "models": ["m1"],
    }
    row.update(fields)
    return cast("HubRow", row)


def test_classes_that_differ_by_space_or_underscore_merge_into_one_finding() -> None:
    rows = [
        _row("bad gateway", n=12, ids=["a", "b"], statuses=[502]),
        _row("bad_gateway", n=5, ids=["b", "c"], statuses=[503], first="2026-12-10 00:00:00"),
    ]
    [finding] = hub.error_findings(rows, {"codex": 100})
    expect_equal(finding.key, "hub:error:502:codex:bad-gateway")
    expect_equal((finding.counts["failed_runs"], finding.counts["total_runs"]), (17, 100))
    expect_equal((finding.counts["sessions"], finding.counts["never_sent"]), (4, 2))
    expect_equal(finding.ids, ["a", "b", "c"])
    expect_equal(finding.first_seen, "2026-12-10T00:00:00Z")
    expect("(upstream status 502, 503)" in finding.root_cause, finding.root_cause)
    expect_conforms(finding)


def test_providers_that_differ_by_case_merge_and_each_total_counts_once() -> None:
    rows = [_row("bad gateway", "Codex", n=3), _row("bad gateway", "codex", n=4)]
    [finding] = hub.error_findings(rows, {"Codex": 30, "codex": 100})
    expect_equal((finding.counts["failed_runs"], finding.counts["total_runs"]), (7, 130))


def test_no_provider_merged_with_a_none_provider_counts_the_window_once() -> None:
    # "" rates over every request in the window; the "none" bucket is part of that window.
    rows = [_row("bad gateway", "", n=3), _row("bad gateway", "none", n=4)]
    [finding] = hub.error_findings(rows, {"none": 20, "codex": 80})
    expect_equal(finding.key, "hub:error:502:none:bad-gateway")
    expect_equal((finding.counts["failed_runs"], finding.counts["total_runs"]), (7, 100))


def test_classes_that_share_a_long_prefix_merge() -> None:
    prefix = "upstream connect error or disconnect before headers reset reason"
    rows = [_row(prefix + " alpha"), _row(prefix + " beta")]
    expect_equal(len(hub.error_findings(rows, {"codex": 100})), 1)


def test_no_two_findings_share_a_key_after_merging() -> None:
    rows = [
        _row("bad gateway"),
        _row("bad_gateway"),
        _row("timeout", statuses=[504]),
        _row("rate limited", "other"),
        _row("Rate-Limited", "other"),
    ]
    findings = hub.error_findings(rows, {"codex": 100, "other": 50})
    refuse_duplicate_keys(f.key for f in findings)
    expect_equal(len(findings), 3)


def test_distinct_classes_and_providers_stay_separate_findings() -> None:
    rows = [_row("bad gateway"), _row("timeout"), _row("bad gateway", "other")]
    findings = hub.error_findings(rows, {"codex": 100, "other": 50})
    expect_equal(len(findings), 3)
    expect_equal(sorted(f.counts["failed_runs"] for f in findings), [12, 12, 12])


def _failover(provider: str, n: int, ids: list[str]) -> HubRow:
    row: dict[str, str | int | list[str]] = {
        "provider": provider,
        "n": n,
        "retries": n * 5,
        "sessions": 2,
        "first": "2026-12-12 00:00:00",
        "last": "2026-12-13 00:00:00",
        "ids": ids,
    }
    return cast("HubRow", row)


def test_failover_providers_that_differ_by_case_merge_into_one_finding() -> None:
    rows = [_failover("Codex", 3, ["a", "b"]), _failover("codex", 9, ["b", "c"])]
    findings = hub.failover_findings(rows, {"Codex": 30, "codex": 100})
    refuse_duplicate_keys(f.key for f in findings)
    [finding] = findings
    expect_equal(finding.key, "hub:failover:codex")
    expect_equal((finding.counts["failed_runs"], finding.counts["total_runs"]), (12, 130))
    expect_equal((finding.counts["retries"], finding.cost.value), (60, 60))
    expect_equal(finding.ids, ["a", "b", "c"])
    expect_conforms(finding)


def test_distinct_failover_providers_stay_separate_findings() -> None:
    rows = [_failover("codex", 9, ["a"]), _failover("claude", 9, ["b"])]
    findings = hub.failover_findings(rows, {"codex": 100, "claude": 100})
    expect_equal([f.key for f in findings], ["hub:failover:codex", "hub:failover:claude"])


def _session(ua: str, session_id: str) -> HubRow:
    row: dict[str, str | int] = {
        "ua": ua,
        "t": 900_000,
        "req": 40,
        "first": "2026-12-12 00:00:00",
        "last": "2026-12-13 00:00:00",
        "session_id": session_id,
    }
    return cast("HubRow", row)


def test_spend_clients_that_differ_by_case_merge_into_one_finding() -> None:
    rows = [_session("Codex/1.2", "s1"), _session("codex/1.3", "s2")]
    spend = hub.SpendRows("", 100_000.0, 500_000, 5.0, 1000, rows)
    sessions = hub.ClientSessions(
        total=Counter({"Codex": 4, "codex": 6}), anomalous=Counter({"Codex": 1, "codex": 1})
    )
    findings = hub.spend_findings(spend, sessions)
    refuse_duplicate_keys(f.key for f in findings)
    [finding] = findings
    expect_equal(finding.key, "hub:spend-anomaly:codex")
    expect_equal((finding.counts["failed_runs"], finding.counts["total_runs"]), (2, 10))
    expect_equal(finding.ids, ["s1", "s2"])
    expect_conforms(finding)
