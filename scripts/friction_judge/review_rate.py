"""The share of merged pull requests that drew a changes-requested review, per month.

A pull request counts when a review asked for changes at any time before this read.
GitHub drops the ``CHANGES_REQUESTED`` state when somebody dismisses the review, so a
count of current states falls with every dismissal. The dismissal event keeps the
earlier state, and this module reads both. Of the 94 pull requests merged before
2026-12-22T19:04Z, 11 still showed the state and 17 drew it at some time (measured
2026-12-24).

The search API returns at most 1000 rows for one query. Each month is read in weekly
windows. A window that still holds more rows than the API returned marks the month
``truncated``, and its counts are lower bounds.
"""

from __future__ import annotations

import subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from typing import Any, TypedDict

from scripts.friction_judge.github_io import GitHubError
from scripts.github_core.api import gh_graphql, is_auth_failure_text

MONTHS = 2
SLICE_DAYS = 7
# Reads that run at once. Kept low, because GitHub throttles bursts of search calls.
WORKERS = 4
AUTH_EXIT = 4
EXTERNAL_EXIT = 3
CHANGES_REQUESTED = "CHANGES_REQUESTED"

_QUERY = """\
query($search: String!, $cursor: String) {
  search(query: $search, type: ISSUE, first: 100, after: $cursor) {
    issueCount
    pageInfo { hasNextPage endCursor }
    nodes {
      ... on PullRequest {
        reviews(first: 1, states: [CHANGES_REQUESTED]) { totalCount }
        timelineItems(first: 100, itemTypes: [REVIEW_DISMISSED_EVENT]) {
          nodes { ... on ReviewDismissedEvent { previousReviewState } }
        }
      }
    }
  }
}"""


class MonthRate(TypedDict):
    month: str
    merged: int
    changes_requested: int
    rate: float | None
    truncated: bool


def drew_changes_requested(pull: dict[str, Any]) -> bool:
    """True when a review asked for changes, dismissed since then or not."""
    if pull["reviews"]["totalCount"] > 0:
        return True
    dismissals = pull["timelineItems"]["nodes"]
    return any(event["previousReviewState"] == CHANGES_REQUESTED for event in dismissals)


def complete_months(now: datetime, count: int = MONTHS) -> list[tuple[date, date]]:
    """The first and last day of the last ``count`` finished UTC months, oldest first."""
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


def _page(search: str, cursor: str | None) -> dict[str, Any]:
    variables = {"search": search} | ({"cursor": cursor} if cursor else {})
    try:
        page: dict[str, Any] = gh_graphql(_QUERY, variables)["search"]
    except (RuntimeError, subprocess.SubprocessError, OSError) as exc:
        code = AUTH_EXIT if is_auth_failure_text(str(exc)) else EXTERNAL_EXIT
        message = f"merged pull request search failed: {exc}"
        raise GitHubError(message, exit_code=code) from exc
    return page


def _merged_pulls(repo: str, first: date, last: date) -> tuple[list[dict[str, Any]], bool]:
    # The rows of one window, and whether GitHub counted more rows than it returned.
    window = f"{first}T00:00:00Z..{last}T23:59:59Z"
    search = f"repo:{repo} is:pr is:merged merged:{window}"
    pulls: list[dict[str, Any]] = []
    cursor: str | None = None
    while True:
        page = _page(search, cursor)
        pulls += page["nodes"]
        if not page["pageInfo"]["hasNextPage"]:
            return pulls, len(pulls) < page["issueCount"]
        cursor = page["pageInfo"]["endCursor"]


def month_rate(repo: str, first: date, last: date) -> MonthRate:
    """Read one month of merged pull requests and count the ones that drew the review.

    Returns:
        The counts and the rate. The rate is None when nothing merged.
    """
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        reads = list(pool.map(lambda window: _merged_pulls(repo, *window), _slices(first, last)))
    pulls = [pull for rows, _ in reads for pull in rows]
    hits = sum(drew_changes_requested(pull) for pull in pulls)
    return {
        "month": f"{first:%Y-%m}",
        "merged": len(pulls),
        "changes_requested": hits,
        "rate": hits / len(pulls) if pulls else None,
        "truncated": any(cut for _, cut in reads),
    }


def monthly_rates(owner: str, repo: str, now: datetime) -> list[MonthRate]:
    """The rate for each of the last two finished months, oldest first.

    Raises:
        GitHubError: A search failed. ``exit_code`` is 4 for an authentication
            failure, else 3 (ADR-035).
    """
    return [month_rate(f"{owner}/{repo}", *month) for month in complete_months(now)]


def rate_field(rate: MonthRate) -> str:
    """One health line field: ``changes_requested_2026-10=45/752(6.0%)``."""
    bound, about = (">=", "~") if rate["truncated"] else ("", "")
    share = "n/a" if rate["rate"] is None else f"{about}{rate['rate']:.1%}"
    counts = f"{bound}{rate['changes_requested']}/{bound}{rate['merged']}"
    return f"changes_requested_{rate['month']}={counts}({share})"
