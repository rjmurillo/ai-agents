"""The monthly changes-requested rate: month bounds, dismissals, paging, truncation, failures."""

from __future__ import annotations

import subprocess
from datetime import UTC, date, datetime, timedelta, timezone
from typing import TYPE_CHECKING, Any

import pytest

from scripts.friction_judge import cycle, queue_health, review_rate
from scripts.friction_judge.github_io import GitHubError
from tests.friction_judge.test_queue_health import FakeQueue, issue
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from collections.abc import Callable

    from scripts.friction_judge.review_rate import MonthRate

NOW = datetime(2026, 12, 24, 22, 0, tzinfo=UTC)


def pull(current: int = 0, dismissed: tuple[str, ...] = ()) -> dict[str, Any]:
    return {
        "reviews": {"totalCount": current},
        "timelineItems": {"nodes": [{"previousReviewState": state} for state in dismissed]},
    }


class FakeSearch:
    """Answer each search from a table keyed by the first day of its window."""

    def __init__(self) -> None:
        self.pages: dict[str, list[list[dict[str, Any]]]] = {}
        self.counts: dict[str, int] = {}
        self.searches: list[str] = []

    def __call__(self, _query: str, variables: dict[str, Any]) -> dict[str, Any]:
        search = variables["search"]
        self.searches.append(search)
        start = search.split("merged:")[1][:10]
        pages = self.pages.get(start, [[]])
        index = int(variables.get("cursor", "0"))
        more = index + 1 < len(pages)
        return {
            "search": {
                "issueCount": self.counts.get(start, sum(len(page) for page in pages)),
                "pageInfo": {"hasNextPage": more, "endCursor": str(index + 1) if more else None},
                "nodes": pages[index],
            }
        }


@pytest.fixture(name="search")
def _search(monkeypatch: pytest.MonkeyPatch) -> FakeSearch:
    fake = FakeSearch()
    monkeypatch.setattr(review_rate, "gh_graphql", fake)
    return fake


def november(_search: FakeSearch) -> review_rate.MonthRate:
    return review_rate.month_rate("o/r", date(2026, 11, 1), date(2026, 11, 30))


@pytest.mark.parametrize(
    ("row", "drew"),
    [
        (pull(), False),
        (pull(current=1), True),
        (pull(dismissed=("CHANGES_REQUESTED",)), True),
        (pull(dismissed=("APPROVED", "COMMENTED")), False),
        (pull(dismissed=("APPROVED", "CHANGES_REQUESTED")), True),
    ],
)
def test_a_dismissed_request_still_counts(row: dict[str, Any], drew: bool) -> None:
    expect_equal(review_rate.drew_changes_requested(row), drew)


@pytest.mark.parametrize(
    ("now", "expected"),
    [
        (NOW, [("2026-10-01", "2026-10-31"), ("2026-11-01", "2026-11-30")]),
        (
            datetime(2027, 1, 1, tzinfo=UTC),
            [("2026-11-01", "2026-11-30"), ("2026-12-01", "2026-12-31")],
        ),
        (
            datetime(2028, 3, 31, tzinfo=UTC),
            [("2028-01-01", "2028-01-31"), ("2028-02-01", "2028-02-29")],
        ),
        # 2026-12-01T01:00+02:00 is still November in UTC.
        (
            datetime(2026, 12, 1, 1, tzinfo=timezone(timedelta(hours=2))),
            [("2026-09-01", "2026-09-30"), ("2026-10-01", "2026-10-31")],
        ),
    ],
)
def test_only_finished_utc_months_are_read(now: datetime, expected: list[tuple[str, str]]) -> None:
    months = [(str(first), str(last)) for first, last in review_rate.complete_months(now)]
    expect_equal(months, expected)


def test_the_windows_cover_the_month_once(search: FakeSearch) -> None:
    november(search)
    windows = sorted(text.split("merged:")[1] for text in search.searches)
    expect_equal(
        windows,
        [
            "2026-11-01T00:00:00Z..2026-11-07T23:59:59Z",
            "2026-11-08T00:00:00Z..2026-11-14T23:59:59Z",
            "2026-11-15T00:00:00Z..2026-11-21T23:59:59Z",
            "2026-11-22T00:00:00Z..2026-11-28T23:59:59Z",
            "2026-11-29T00:00:00Z..2026-11-30T23:59:59Z",
        ],
    )
    expect(
        all(text.startswith("repo:o/r is:pr is:merged ") for text in search.searches),
        str(search.searches),
    )


def test_the_rate_sums_every_page_of_every_window(search: FakeSearch) -> None:
    search.pages = {
        "2026-11-01": [[pull(current=1), pull()], [pull(dismissed=("CHANGES_REQUESTED",))]],
        "2026-11-29": [[pull()]],
    }
    expect_equal(
        november(search),
        {
            "month": "2026-11",
            "merged": 4,
            "changes_requested": 2,
            "rate": 0.5,
            "truncated": False,
        },
    )


def test_a_month_with_no_merge_has_no_rate(search: FakeSearch) -> None:
    rate = november(search)
    expect_equal(rate["rate"], None)
    expect_equal(review_rate.rate_field(rate), "changes_requested_2026-11=0/0(n/a)")


def test_a_window_past_the_search_cap_prints_lower_bounds(search: FakeSearch) -> None:
    search.pages = {"2026-11-08": [[pull(current=1), pull()]]}
    search.counts = {"2026-11-08": 1200}
    rate = november(search)
    expect(rate["truncated"], "the short read was not flagged")
    expect_equal(review_rate.rate_field(rate), "changes_requested_2026-11=>=1/>=2(~50.0%)")


def test_monthly_rates_returns_two_consecutive_months(search: FakeSearch) -> None:
    search.pages = {"2026-10-01": [[pull(current=1)]], "2026-11-01": [[pull()]]}
    rates = review_rate.monthly_rates("o", "r", NOW)
    expect_equal([rate["month"] for rate in rates], ["2026-10", "2026-11"])
    expect_equal([rate["rate"] for rate in rates], [1.0, 0.0])


def _raise(error: Exception) -> Callable[..., dict[str, Any]]:
    def call(*_args: object) -> dict[str, Any]:
        raise error

    return call


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (RuntimeError("GraphQL request failed: HTTP 502"), 3),
        (RuntimeError("GraphQL request failed: Bad credentials (HTTP 401)"), 4),
        (subprocess.TimeoutExpired("gh", 30), 3),
        (FileNotFoundError("gh"), 3),
    ],
)
def test_a_failed_search_raises_and_never_reports_a_rate(
    monkeypatch: pytest.MonkeyPatch, error: Exception, code: int
) -> None:
    monkeypatch.setattr(review_rate, "gh_graphql", _raise(error))
    with pytest.raises(GitHubError) as caught:
        review_rate.monthly_rates("o", "r", NOW)
    expect_equal(caught.value.exit_code, code)


# the health line


def month(name: str, hits: int, merged: int) -> MonthRate:
    return {
        "month": name,
        "merged": merged,
        "changes_requested": hits,
        "rate": hits / merged,
        "truncated": False,
    }


def test_the_line_reports_two_months_of_the_rate_before_the_drift(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rates = [month("2026-10", 45, 752), month("2026-11", 56, 570)]
    asked: list[tuple[str, str, datetime]] = []

    def read(owner: str, repo: str, now: datetime) -> list[MonthRate]:
        asked.append((owner, repo, now))
        return rates

    monkeypatch.setattr(queue_health, "monthly_rates", read)
    queue = FakeQueue()
    queue.opened = [issue(1)]
    result = queue_health.report(queue.github(), NOW)
    expect(
        result["health_line"].endswith(
            "v0.7.0=0 changes_requested_2026-10=45/752(6.0%) "
            "changes_requested_2026-11=56/570(9.8%) DRIFT=growing_queue"
        ),
        result["health_line"],
    )
    expect_equal(result["changes_requested"], rates)
    expect_equal(asked, [("o", "r", NOW)])


@pytest.mark.parametrize("code", [3, 4])
def test_a_failed_rate_read_is_a_github_failure_not_a_missing_field(
    monkeypatch: pytest.MonkeyPatch, code: int
) -> None:
    def fail(_owner: str, _repo: str, _now: datetime) -> list[MonthRate]:
        message = "merged pull request search failed: down"
        raise GitHubError(message, exit_code=code)

    monkeypatch.setattr(queue_health, "monthly_rates", fail)
    with pytest.raises(cycle.CycleError) as caught:
        queue_health.report(FakeQueue().github(), NOW)
    expect_equal(caught.value.code, code)
