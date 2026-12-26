"""The share of merged pull requests that drew a changes-requested review, per month.

A pull request counts when a review asked for changes at any time before this read.
GitHub drops the ``CHANGES_REQUESTED`` state when somebody dismisses the review, so a
count of current states falls with every dismissal. The dismissal event keeps the
earlier state, and this module reads both. Of the last 94 pull requests merged
before 2026-12-22T19:04Z, 11 still showed the state and 17 drew it at some time (measured
2026-12-24).

The search API returns at most 1000 rows for one query. Each month is read in weekly
windows. A month is ``truncated``, and its counts are lower bounds, when a window holds
more rows than the API returned or a pull request has more dismissals than one page.
"""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from threading import Thread
from typing import NamedTuple, TypedDict

from scripts.friction_judge.github_io import GitHubError, token_denied
from scripts.github_core import api

MONTHS = 2
SLICE_DAYS = 7
# The search API stops at 1000 rows, and one page holds 100.
MAX_PAGES = 10
# Reads that run at once. Kept low, because GitHub throttles bursts of search calls. Two
# months took 12.9 s at 4 and 32.3 s at 1 (2026-12-24).
WORKERS = 4
# The issue report waits for this read, so a slow GitHub must not hold it. The
# read ends after this many seconds, also when a search still waits for a retry.
BUDGET_SECONDS = 90
AUTH_EXIT = 4
EXTERNAL_EXIT = 3
CHANGES_REQUESTED = "CHANGES_REQUESTED"
UNAVAILABLE = "changes_requested=unavailable"
DENIED = "changes_requested=denied"

_QUERY = """\
query($search: String!, $cursor: String) {
  search(query: $search, type: ISSUE, first: 100, after: $cursor) {
    issueCount
    pageInfo { hasNextPage endCursor }
    nodes {
      ... on PullRequest {
        reviews(first: 1, states: [CHANGES_REQUESTED]) { totalCount }
        timelineItems(first: 100, itemTypes: [REVIEW_DISMISSED_EVENT]) {
          pageInfo { hasNextPage }
          nodes { ... on ReviewDismissedEvent { previousReviewState } }
        }
      }
    }
  }
}"""


class ReviewCount(TypedDict):
    totalCount: int


class Dismissal(TypedDict):
    previousReviewState: str


class MorePages(TypedDict):
    hasNextPage: bool


class Dismissals(TypedDict):
    pageInfo: MorePages
    nodes: list[Dismissal]


class PullRow(TypedDict):
    """One merged pull request, as the query returns it."""

    reviews: ReviewCount
    timelineItems: Dismissals


class MonthRate(TypedDict):
    month: str
    merged: int
    changes_requested: int
    rate: float | None
    truncated: bool


class _Tally(NamedTuple):
    merged: int
    hits: int
    truncated: bool


class _Page(NamedTuple):
    tally: _Tally
    matches: int
    has_next: bool
    cursor: str | None


def drew_changes_requested(pull: PullRow) -> bool:
    """Tell whether a review asked for changes, dismissed since then or not.

    Returns:
        True when a current or a dismissed review asked for changes.
    """
    dismissals = pull["timelineItems"]["nodes"]
    states = {event["previousReviewState"] for event in dismissals}
    return pull["reviews"]["totalCount"] > 0 or CHANGES_REQUESTED in states


def complete_months(now: datetime, count: int = MONTHS) -> list[tuple[date, date]]:
    """Find the last ``count`` finished UTC months.

    Returns:
        The first and the last day of each month, oldest first.
    """
    months: list[tuple[date, date]] = []
    first = now.astimezone(UTC).date().replace(day=1)
    for _ in range(count):
        last = first - timedelta(days=1)
        first = last.replace(day=1)
        months.append((first, last))
    return months[::-1]


def _slices(first: date, last: date) -> list[tuple[date, date]]:
    starts = range(0, (last - first).days + 1, SLICE_DAYS)
    days = [first + timedelta(days=offset) for offset in starts]
    return [(day, min(day + timedelta(days=SLICE_DAYS - 1), last)) for day in days]


def _tally(pulls: list[PullRow]) -> _Tally:
    drew = [drew_changes_requested(pull) for pull in pulls]
    more = [pull["timelineItems"]["pageInfo"]["hasNextPage"] for pull in pulls]
    unread = any(cut and not hit for hit, cut in zip(drew, more, strict=True))
    return _Tally(len(pulls), sum(drew), unread)


def _failure(search: str, exc: Exception) -> GitHubError:
    cause = str(exc)
    if isinstance(exc, api.subprocess.TimeoutExpired):
        # Its text starts with the whole query, which would push the reason past the limit.
        cause = f"timed out after {exc.timeout} s"
    denied = api.is_auth_failure_text(cause) or token_denied(cause)
    code = AUTH_EXIT if denied else EXTERNAL_EXIT
    detail = api.sanitize_failure_detail(f"{type(exc).__name__}: {cause}")
    return GitHubError(f"merged pull request search '{search}' failed: {detail}", exit_code=code)


def _page(search: str, cursor: str | None) -> _Page:
    # A malformed response raises KeyError, TypeError or ValueError here.
    variables = {"search": search} | ({"cursor": cursor} if cursor else {})
    try:
        found = api.gh_graphql(_QUERY, variables)["search"]
        info = found["pageInfo"]
        return _Page(
            _tally(found["nodes"]), int(found["issueCount"]), info["hasNextPage"], info["endCursor"]
        )
    except (
        RuntimeError,
        OSError,
        KeyError,
        TypeError,
        ValueError,
        api.subprocess.SubprocessError,
    ) as exc:
        raise _failure(search, exc) from exc


def _page_before(stop: float, search: str, cursor: str | None) -> _Page:
    # gh_graphql sleeps as long as a Retry-After header asks, so the read leaves it when
    # the budget ends. A daemon thread that was left does not hold the process exit either.
    answers: list[_Page | GitHubError] = []

    def run() -> None:
        try:
            answers.append(_page(search, cursor))
        except GitHubError as exc:
            answers.append(exc)

    thread = Thread(target=run, daemon=True)
    left = stop - time.monotonic()
    if left > 0:
        thread.start()
        thread.join(left)
    if not answers and (left <= 0 or thread.is_alive()):
        late = RuntimeError(f"passed the {BUDGET_SECONDS} s time budget")
        raise _failure(search, late)
    # A crash in the thread prints its own traceback and leaves no answer, so this fails too.
    [answer] = answers
    if isinstance(answer, GitHubError):
        raise answer
    return answer


def _window(repo: str, first: date, last: date, stop: float) -> _Tally:
    span = f"{first}T00:00:00Z..{last}T23:59:59Z"
    search = f"repo:{repo} is:pr is:merged merged:{span}"
    pages: list[_Page] = []
    cursor: str | None = None
    while len(pages) < MAX_PAGES:
        page = _page_before(stop, search, cursor)
        pages.append(page)
        if not page.has_next:
            break
        if page.cursor in {None, "", cursor}:
            raise _failure(search, RuntimeError("the next page has no new cursor"))
        cursor = page.cursor
    merged = sum(page.tally.merged for page in pages)
    short = merged < pages[-1].matches or any(page.tally.truncated for page in pages)
    return _Tally(merged, sum(page.tally.hits for page in pages), short)


def _windows(repo: str, first: date, last: date, stop: float) -> list[_Tally]:
    def attempt(window: tuple[date, date]) -> _Tally | GitHubError:
        try:
            return _window(repo, *window, stop)
        except GitHubError as exc:
            return exc

    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        results = list(pool.map(attempt, _slices(first, last)))
    failures = [result for result in results if isinstance(result, GitHubError)]
    if failures:
        # A denial outranks an outage in an earlier window: a retry does not clear it.
        raise next((exc for exc in failures if exc.exit_code == AUTH_EXIT), failures[0])
    return [result for result in results if isinstance(result, _Tally)]


def month_rate(repo: str, first: date, last: date, stop: float) -> MonthRate:
    """Read one month of merged pull requests and count the ones that drew the review.

    The read fails once ``time.monotonic()`` reaches ``stop``.

    Returns:
        The counts and the rate. The rate is None when nothing merged.
    """
    reads = _windows(repo, first, last, stop)
    merged = sum(read.merged for read in reads)
    hits = sum(read.hits for read in reads)
    return {
        "month": f"{first:%Y-%m}",
        "merged": merged,
        "changes_requested": hits,
        "rate": hits / merged if merged else None,
        "truncated": any(read.truncated for read in reads),
    }


def monthly_rates(owner: str, repo: str, now: datetime) -> list[MonthRate]:
    """Read the rate for each of the last two finished months.

    A failed search, or one past ``BUDGET_SECONDS``, raises ``GitHubError``. Its
    ``exit_code`` is 4 for an authentication failure, else 3 (ADR-035).

    Returns:
        One record per month, oldest first.
    """
    stop = time.monotonic() + BUDGET_SECONDS
    return [month_rate(f"{owner}/{repo}", *month, stop) for month in complete_months(now)]


def rate_field(rate: MonthRate) -> str:
    """Print one month as ``changes_requested_2026-10=45/752(6.0%)``.

    Returns:
        The health line field. A truncated month prints ``>=`` and ``~``.
    """
    bound, about = (">=", "~") if rate["truncated"] else ("", "")
    share = f"{about}{rate['rate']:.1%}" if rate["merged"] else "n/a"
    counts = f"{bound}{rate['changes_requested']}/{bound}{rate['merged']}"
    return f"changes_requested_{rate['month']}={counts}({share})"


class Rates(NamedTuple):
    """The months that were read, or the cause when the read failed."""

    months: list[MonthRate]
    error: str | None = None
    denied: bool = False

    @property
    def text(self) -> str:
        failed = DENIED if self.denied else UNAVAILABLE
        return " ".join(map(rate_field, self.months)) or failed


def read_rates(owner: str, repo: str, now: datetime) -> Rates:
    """Read the monthly rates and turn a failure into a named result.

    The caller also reports issue counts, and those stay true when this read fails.

    Returns:
        The months, or no month and the error. ``denied`` marks rejected credentials.
    """
    try:
        return Rates(monthly_rates(owner, repo, now))
    except GitHubError as exc:
        return Rates([], str(exc), denied=exc.exit_code == AUTH_EXIT)
