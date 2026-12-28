"""The monthly changes-requested rate: month bounds, dismissals, paging, truncation, failures."""

from __future__ import annotations

import json
import threading
import time
from datetime import UTC, date, datetime, timedelta, timezone
from typing import TYPE_CHECKING, TypeAlias, TypedDict

import pytest

from scripts.friction_judge import __main__ as cli
from scripts.friction_judge import queue_health, review_rate
from scripts.friction_judge.github_io import GitHubError
from scripts.github_core import api
from tests.friction_judge.test_queue_health import FakeQueue, issue
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

    from scripts.friction_judge.review_rate import MonthRate, MorePages, PullRow

Variables: TypeAlias = dict[str, str]

NOW = datetime(2026, 12, 24, 22, 0, tzinfo=UTC)


class PageInfo(TypedDict):
    hasNextPage: bool
    endCursor: str | None


class SearchPage(TypedDict):
    issueCount: int
    pageInfo: PageInfo
    nodes: list[PullRow]


LAST_PAGE: PageInfo = {"hasNextPage": False, "endCursor": None}


def pull(current: int = 0, dismissed: tuple[str, ...] = (), *, more: bool = False) -> PullRow:
    info: MorePages = {"hasNextPage": more}
    return {
        "reviews": {"totalCount": current},
        "timelineItems": {
            "pageInfo": info,
            "nodes": [{"previousReviewState": state} for state in dismissed],
        },
    }


class FakeSearch:
    """Answer each search from a table keyed by the first day of its window."""

    def __init__(self) -> None:
        self.pages: dict[str, list[list[PullRow]]] = {}
        self.counts: dict[str, int] = {}
        self.searches: list[str] = []
        self.queries: set[str] = set()

    def __call__(self, query: str, variables: Variables) -> dict[str, SearchPage]:
        search = variables["search"]
        self.queries.add(query)
        self.searches.append(search)
        start = search.split("merged:")[1][:10]
        pages = self.pages.get(start) or [[]]
        index = int(variables.get("cursor", "0"))
        info = LAST_PAGE
        if index + 1 < len(pages):
            info = {"hasNextPage": True, "endCursor": str(index + 1)}
        count = self.counts.get(start, sum(len(page) for page in pages))
        return {"search": {"issueCount": count, "pageInfo": info, "nodes": pages[index]}}


@pytest.fixture(name="search")
def _search(monkeypatch: pytest.MonkeyPatch) -> FakeSearch:
    fake = FakeSearch()
    monkeypatch.setattr(api, "gh_graphql", fake)
    return fake


def november(_search: FakeSearch) -> review_rate.MonthRate:
    stop = time.monotonic() + review_rate.BUDGET_SECONDS
    return review_rate.month_rate("o/r", date(2026, 11, 1), date(2026, 11, 30), stop)


@pytest.mark.parametrize(
    "row",
    [
        pull(current=1),
        pull(dismissed=("CHANGES_REQUESTED",)),
        pull(dismissed=("APPROVED", "CHANGES_REQUESTED")),
    ],
)
def test_a_dismissed_request_still_counts(row: PullRow) -> None:
    expect(review_rate.drew_changes_requested(row), str(row))


@pytest.mark.parametrize("row", [pull(), pull(dismissed=("APPROVED", "COMMENTED"))])
def test_a_pull_request_with_no_request_does_not_count(row: PullRow) -> None:
    expect(not review_rate.drew_changes_requested(row), str(row))


def test_the_query_asks_for_change_requests_and_dismissals_only(search: FakeSearch) -> None:
    november(search)
    [query] = search.queries
    for part in ("states: [CHANGES_REQUESTED]", "itemTypes: [REVIEW_DISMISSED_EVENT]"):
        expect(part in query, f"the query lost {part}")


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


def test_unread_dismissals_make_a_lower_bound_unless_the_pull_request_counts(
    search: FakeSearch,
) -> None:
    search.pages = {"2026-11-01": [[pull(current=1, more=True)]]}
    expect(not november(search)["truncated"], "a counted pull request marked the month")
    search.pages = {"2026-11-01": [[pull(more=True)]]}
    expect(november(search)["truncated"], "the unread dismissals were not flagged")


def test_a_window_stops_at_the_page_cap(search: FakeSearch) -> None:
    search.pages = {"2026-11-01": [[pull()] for _ in range(review_rate.MAX_PAGES + 2)]}
    rate = november(search)
    expect_equal(rate["merged"], review_rate.MAX_PAGES)
    expect(rate["truncated"], "the capped read was not flagged")


# failures


def _raising(error: Exception) -> Callable[[str, Variables], dict[str, SearchPage]]:
    def call(_query: str, _variables: Variables) -> dict[str, SearchPage]:
        raise error

    return call


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (RuntimeError("GraphQL request failed: HTTP 502"), 3),
        (RuntimeError("GraphQL request failed: Bad credentials (HTTP 401)"), 4),
        (RuntimeError("Resource not accessible by personal access token"), 4),
        (RuntimeError("Resource not accessible by personal access token: rate limit exceeded"), 3),
        (api.subprocess.TimeoutExpired("gh", 30), 3),
        (FileNotFoundError("gh"), 3),
    ],
)
def test_a_failed_search_raises_and_never_reports_a_rate(
    monkeypatch: pytest.MonkeyPatch, error: Exception, code: int
) -> None:
    monkeypatch.setattr(api, "gh_graphql", _raising(error))
    with pytest.raises(GitHubError) as caught:
        review_rate.monthly_rates("o", "r", NOW)
    expect_equal(caught.value.exit_code, code)
    expect("merged:2026-10-01" in str(caught.value), f"no window in: {caught.value}")


class Clock:
    """A clock that each search moves forward."""

    def __init__(self, step: float) -> None:
        self.now = 0.0
        self.step = step

    def monotonic(self) -> float:
        return self.now


def test_the_budget_stops_the_next_page(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = Clock(review_rate.BUDGET_SECONDS)
    searches: list[str] = []

    def call(_query: str, variables: Variables) -> dict[str, SearchPage]:
        searches.append(variables["search"])
        clock.now += clock.step
        info: PageInfo = {"hasNextPage": True, "endCursor": str(len(searches))}
        return {"search": {"issueCount": 9, "pageInfo": info, "nodes": [pull()]}}

    monkeypatch.setattr(review_rate, "time", clock)
    monkeypatch.setattr(review_rate, "WORKERS", 1)
    monkeypatch.setattr(api, "gh_graphql", call)
    rates = review_rate.read_rates("o", "r", NOW)
    expect_equal(len(searches), 1)
    expect_equal(rates.text, "changes_requested=unavailable")
    expect("90 s time budget" in str(rates.error), f"wrong cause: {rates.error}")


def test_both_months_share_one_budget(monkeypatch: pytest.MonkeyPatch) -> None:
    # October has five windows, so the budget ends after the first window of November.
    clock = Clock(review_rate.BUDGET_SECONDS / 6)
    searches: list[str] = []

    def call(_query: str, variables: Variables) -> dict[str, SearchPage]:
        searches.append(variables["search"])
        clock.now += clock.step
        return {"search": {"issueCount": 1, "pageInfo": LAST_PAGE, "nodes": [pull()]}}

    monkeypatch.setattr(review_rate, "time", clock)
    monkeypatch.setattr(review_rate, "WORKERS", 1)
    monkeypatch.setattr(api, "gh_graphql", call)
    rates = review_rate.read_rates("o", "r", NOW)
    expect_equal(len(searches), 6)
    expect("merged:2026-11-08" in str(rates.error), f"wrong window: {rates.error}")


@pytest.fixture(name="hang")
def _hang(monkeypatch: pytest.MonkeyPatch) -> Iterator[threading.Event]:
    # A hanging search waits for this event. The teardown frees it. The clock stands still,
    # so each search gets the whole budget and a slow machine cannot use it up first.
    monkeypatch.setattr(review_rate, "BUDGET_SECONDS", 0.5)
    monkeypatch.setattr(review_rate, "time", Clock(0))
    release = threading.Event()
    yield release
    release.set()


def test_a_long_retry_holds_neither_the_report_nor_the_exit(
    monkeypatch: pytest.MonkeyPatch, hang: threading.Event
) -> None:
    before = set(threading.enumerate())
    monkeypatch.setattr(api, "gh_graphql", lambda _query, _variables: hang.wait(20))
    rates = review_rate.read_rates("o", "r", NOW)
    left = set(threading.enumerate()) - before
    expect_equal(rates.text, "changes_requested=unavailable")
    expect("0.5 s time budget" in str(rates.error), f"wrong cause: {rates.error}")
    expect(bool(left), "the read waited for the hanging searches")
    # Python waits for each thread that is not a daemon before it exits.
    expect_equal([thread for thread in left if not thread.daemon], [])


def test_a_hanging_search_does_not_hide_a_denial(
    monkeypatch: pytest.MonkeyPatch, hang: threading.Event
) -> None:
    def call(_query: str, variables: Variables) -> dict[str, SearchPage]:
        if "merged:2026-10-01" in variables["search"]:
            hang.wait(20)
        message = "Bad credentials"
        raise RuntimeError(message)

    monkeypatch.setattr(api, "gh_graphql", call)
    rates = review_rate.read_rates("o", "r", NOW)
    expect(rates.denied, f"the denial was lost: {rates.error}")


@pytest.mark.filterwarnings("ignore::pytest.PytestUnhandledThreadExceptionWarning")
def test_a_crash_in_the_read_is_not_reported_as_an_outage(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(api, "gh_graphql", _raising(AttributeError("a defect")))
    with pytest.raises(ValueError, match="not enough values"):
        review_rate.read_rates("o", "r", NOW)


@pytest.mark.parametrize("denied_window", ["2026-10-01", "2026-10-29"])
def test_a_denial_outranks_an_outage_in_any_other_window(
    monkeypatch: pytest.MonkeyPatch, denied_window: str
) -> None:
    def call(_query: str, variables: Variables) -> dict[str, SearchPage]:
        denied = f"merged:{denied_window}" in variables["search"]
        message = "Bad credentials" if denied else "HTTP 502"
        raise RuntimeError(message)

    monkeypatch.setattr(api, "gh_graphql", call)
    rates = review_rate.read_rates("o", "r", NOW)
    expect(rates.denied, f"the denial was lost: {rates.error}")
    expect("Bad credentials" in str(rates.error), f"wrong cause: {rates.error}")


@pytest.mark.parametrize(
    "answer",
    [
        None,
        {},
        {"search": None},
        {"search": {"issueCount": None, "pageInfo": LAST_PAGE, "nodes": []}},
        {"search": {"issueCount": "many", "pageInfo": LAST_PAGE, "nodes": []}},
        {"search": {"issueCount": 1, "pageInfo": LAST_PAGE, "nodes": [None]}},
        {"search": {"issueCount": 1, "pageInfo": LAST_PAGE, "nodes": [{}]}},
        {"search": {"issueCount": 0, "pageInfo": {"hasNextPage": True, "endCursor": None}}},
    ],
)
def test_a_malformed_answer_is_a_github_failure(
    monkeypatch: pytest.MonkeyPatch, answer: dict[str, SearchPage]
) -> None:
    monkeypatch.setattr(api, "gh_graphql", lambda _query, _variables: answer)
    with pytest.raises(GitHubError) as caught:
        november(FakeSearch())
    expect_equal(caught.value.exit_code, 3)


def test_a_timeout_names_the_limit_and_not_the_query(monkeypatch: pytest.MonkeyPatch) -> None:
    command = ["gh", "api", "graphql", "query=" + "x" * 500]
    monkeypatch.setattr(api, "gh_graphql", _raising(api.subprocess.TimeoutExpired(command, 30)))
    with pytest.raises(GitHubError, match="timed out after 30 s"):
        november(FakeSearch())


@pytest.mark.parametrize("cursor", [None, "", "same"])
def test_a_next_page_with_no_new_cursor_fails(
    monkeypatch: pytest.MonkeyPatch, cursor: str | None
) -> None:
    info: PageInfo = {"hasNextPage": True, "endCursor": cursor}
    page: SearchPage = {"issueCount": 9, "pageInfo": info, "nodes": [pull()]}
    monkeypatch.setattr(api, "gh_graphql", lambda _query, _variables: {"search": page})
    with pytest.raises(GitHubError, match="no new cursor"):
        november(FakeSearch())


# the health line


def month(name: str, hits: int, merged: int) -> MonthRate:
    return {
        "month": name,
        "merged": merged,
        "changes_requested": hits,
        "rate": hits / merged,
        "truncated": False,
    }


def test_the_line_carries_two_months_of_the_rate(monkeypatch: pytest.MonkeyPatch) -> None:
    rates = [month("2026-10", 45, 752), month("2026-11", 56, 570)]
    asked: list[tuple[str, str, datetime]] = []

    def read(owner: str, repo: str, now: datetime) -> review_rate.Rates:
        asked.append((owner, repo, now))
        return review_rate.Rates(rates)

    monkeypatch.setattr(queue_health, "read_rates", read)
    queue = FakeQueue()
    queue.opened = [issue(1)]
    result = queue_health.report(queue.github(), NOW)
    expect(
        result["health_line"].endswith(
            "v0.7.0=0 DRIFT=growing_queue changes_requested_2026-10=45/752(6.0%) "
            "changes_requested_2026-11=56/570(9.8%) attempts_per_merged_pr=unavailable"
        ),
        result["health_line"],
    )
    expect_equal(result["changes_requested"], rates)
    expect_equal(result["changes_requested_error"], None)
    expect_equal(asked, [("o", "r", NOW)])


@pytest.fixture
def _live_rates(monkeypatch: pytest.MonkeyPatch) -> None:
    # Undo the stub in conftest.py, so the report runs the real read over a failing search.
    monkeypatch.setattr(queue_health, "read_rates", review_rate.read_rates)


@pytest.mark.usefixtures("_live_rates")
def test_an_outage_of_the_rate_read_is_named_and_keeps_the_queue_report(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(api, "gh_graphql", _raising(RuntimeError("HTTP 502")))
    queue = FakeQueue()
    queue.unmilestoned = [issue(7)]
    result = queue_health.report(queue.github(), NOW)
    line = result["health_line"]
    expect(line.endswith(" changes_requested=unavailable attempts_per_merged_pr=unavailable"), line)
    expect("HTTP 502" in str(result["changes_requested_error"]), "the error lost its cause")
    expect_equal([row["number"] for row in result["unmilestoned"]], [7])


@pytest.mark.usefixtures("_live_rates")
def test_rejected_credentials_on_the_rate_read_keep_the_report_and_exit_4(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(api, "gh_graphql", _raising(RuntimeError("Bad credentials")))
    queue = FakeQueue()
    queue.unmilestoned = [issue(7)]
    monkeypatch.setattr(cli, "GitHub", lambda *_args, **_kwargs: queue.github())
    expect_equal(cli.main(["queue"]), 4)
    result = json.loads(capsys.readouterr().out)
    line = result["health_line"]
    expect(line.endswith(" changes_requested=denied attempts_per_merged_pr=unavailable"), line)
    expect("Bad credentials" in result["changes_requested_error"], "the error lost its cause")
    expect_equal([row["number"] for row in result["unmilestoned"]], [7])
