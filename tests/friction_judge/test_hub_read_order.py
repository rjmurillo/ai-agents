"""The hub reader reads counts first and totals last, so ingestion cannot break the rate."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING

import pytest

from scripts.friction_judge import hub, sources
from scripts.friction_judge.findings import FindingCountsError
from tests.friction_judge.fake_github import CONFIG
from tests.lib.expectations import expect_equal

if TYPE_CHECKING:
    from scripts.friction_judge.schema import HubRow

WINDOW_START = datetime(2026, 12, 11, tzinfo=UTC)
WINDOW_END = datetime(2026, 12, 18, tzinfo=UTC)
FIRST_CALL_FAILURES = 10
INGESTED_PER_CALL = 3
FAILOVER_REQUESTS = 4
QUERY_KINDS = (
    ("is_error = 1", "errors"),
    ("attempts > 1", "failovers"),
    ("median(t)", "spend"),
    ("FROM hub.requests_meta", "failover_totals"),
    ("FROM hub.requests ", "error_totals"),
)


class _GrowingHub:
    """A hub where every request to a provider fails and each query call ingests more rows.

    The rows land after the query returns, inside the window, so a total read
    before a count is smaller than that count.
    """

    def __init__(
        self, provider: str, totals_provider: str, meta_provider: str | None = None
    ) -> None:
        self.provider = provider
        self.totals_provider = totals_provider
        self.meta_provider = meta_provider if meta_provider is not None else totals_provider
        self.meta_offset = 0
        self.failover = False
        self.requests = FIRST_CALL_FAILURES
        self.calls: list[str] = []

    def query(self, sql: str) -> list[HubRow]:
        rows = self._answer(sql)
        self.requests += INGESTED_PER_CALL
        return rows

    def _answer(self, sql: str) -> list[HubRow]:
        kind = next(name for needle, name in QUERY_KINDS if needle in sql)
        self.calls.append(kind)
        meta_total = self.requests + self.meta_offset
        answers: dict[str, list[HubRow]] = {
            "errors": [self._error_row()],
            "failovers": [self._failover_row()] if self.failover else [],
            "spend": [{"m": 0, "n": 0}],
            "error_totals": [{"provider": self.totals_provider, "n": self.requests}],
            "failover_totals": [{"provider": self.meta_provider, "n": meta_total}],
        }
        return answers[kind]

    def _failover_row(self) -> HubRow:
        return {
            "provider": self.provider,
            "n": FAILOVER_REQUESTS,
            "retries": FAILOVER_REQUESTS * 2,
            "sessions": 2,
            "first": "2026-12-12 00:00:00",
            "last": "2026-12-13 00:00:00",
            "ids": ["a"],
        }

    def _error_row(self) -> HubRow:
        return {
            "client_status": 502,
            "statuses": [502],
            "provider": self.provider,
            "msg_class": "bad gateway",
            "sample": "",
            "n": self.requests,
            "sessions": 2,
            "never_sent": 0,
            "first": "2026-12-12 00:00:00",
            "last": "2026-12-13 00:00:00",
            "ids": ["a"],
            "models": [],
        }


def _read(monkeypatch: pytest.MonkeyPatch, fake: _GrowingHub) -> sources.SourceResult:
    monkeypatch.setattr(hub, "client_from_env", lambda *_a: fake)
    return sources.read_hub(CONFIG, {}, WINDOW_START, WINDOW_END)


def test_rows_ingested_between_the_queries_do_not_make_failed_exceed_total(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = _GrowingHub("codex", "codex")
    result = _read(monkeypatch, fake)
    expect_equal(result.state, "ok")
    [finding] = result.findings
    expect_equal(finding.counts["failed_runs"], FIRST_CALL_FAILURES)
    expect_equal(finding.counts["total_runs"], FIRST_CALL_FAILURES + 3 * INGESTED_PER_CALL)


def test_the_totals_query_runs_after_every_query_it_bounds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = _GrowingHub("codex", "codex")
    _read(monkeypatch, fake)
    expect_equal(fake.calls, ["errors", "failovers", "spend", "error_totals", "failover_totals"])


def test_a_genuinely_missing_total_still_refuses(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = _GrowingHub("codex", "claude")
    with pytest.raises(FindingCountsError, match="hub:error:502:codex"):
        _read(monkeypatch, fake)


def test_error_clusters_are_rated_over_the_requests_table_not_the_meta_table(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The provider has no row in hub.requests_meta. Rating the errors over that table
    # leaves failed_runs above total_runs 0 and stops the scan.
    fake = _GrowingHub("codex", "codex", meta_provider="claude")
    result = _read(monkeypatch, fake)
    expect_equal(result.state, "ok")
    [finding] = result.findings
    expect_equal(finding.counts["total_runs"], FIRST_CALL_FAILURES + 3 * INGESTED_PER_CALL)


def test_error_clusters_ignore_a_meta_table_count_below_the_failed_count(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = _GrowingHub("codex", "codex")
    fake.meta_offset = -FIRST_CALL_FAILURES
    result = _read(monkeypatch, fake)
    expect_equal(result.state, "ok")
    [finding] = result.findings
    expect_equal(finding.counts["failed_runs"], FIRST_CALL_FAILURES)


def test_failover_findings_are_rated_over_the_meta_table(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    meta_extra = 100
    fake = _GrowingHub("codex", "codex")
    fake.failover = True
    fake.meta_offset = meta_extra
    result = _read(monkeypatch, fake)
    by_key = {f.key: f for f in result.findings}
    failover = by_key["hub:failover:codex"]
    error = by_key["hub:error:502:codex:bad-gateway"]
    expect_equal(error.counts["total_runs"], FIRST_CALL_FAILURES + 3 * INGESTED_PER_CALL)
    expect_equal(
        failover.counts["total_runs"], FIRST_CALL_FAILURES + 4 * INGESTED_PER_CALL + meta_extra
    )
