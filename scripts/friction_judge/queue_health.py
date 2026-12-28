"""Queue health: the deterministic half of issue queue governance.

Counts the open issue queue, finds the issues with no milestone, and lists the
release-milestone issues that nobody visibly owns. The scheduled agent does the judgment:
maintainer review, release necessity, and thread ownership. This module reads
issues only through ``GitHub.call`` (the github skill scripts), never raw ``gh``.

The line also carries the factory quality number: the share of merged pull requests
that drew a changes-requested review, for the last two finished months
(``review_rate.py``). When only that read fails, the line says
``changes_requested=unavailable``, or ``changes_requested=denied`` when GitHub rejected
the credentials, and ``changes_requested_error`` holds the cause.

``attempts_per_merged_pr`` is the factory rework number for the last seven days
(``attempts.py``). Without a live, trusted dispatcher ledger the line says ``unavailable``, and
``attempts_error`` holds the cause.

Every list the module reads carries a ``truncated`` flag from ``list_issues.py``.
A truncated list holds a lower bound, never an exact count. The health line marks
it with ``>=``, and ``truncated`` in the report names the list.

An orphan candidate is an open issue in the release milestone with no assignee and no open pull
request that claims it with a closing keyword (``check_existing_pr_for_issue.py``
rules). A candidate is not proof of an orphan: an agent thread or a workstream can
own an issue without either signal. The scheduled agent checks those.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from statistics import median
from typing import TYPE_CHECKING, NamedTuple, TypedDict

from scripts.friction_judge.attempts import read_attempts
from scripts.friction_judge.cycle import CycleError
from scripts.friction_judge.github_io import GitHubError, token_denied
from scripts.friction_judge.review_rate import read_rates

if TYPE_CHECKING:
    from scripts.friction_judge.attempts import AttemptCounts
    from scripts.friction_judge.github_io import GitHub
    from scripts.friction_judge.review_rate import MonthRate
    from scripts.friction_judge.schema import DispatcherLedger, IssueRow

DEFAULT_RELEASE_MILESTONE = "v0.7.0"
WINDOW_DAYS = 7
LIST_LIMIT = "1000"
DRIFT_GROWING = "growing_queue"
DRIFT_UNMILESTONED = "unmilestoned"
AUTH_EXIT = 4
LIST_SCRIPT = "issue/list_issues.py"
PR_SCRIPT = "issue/check_existing_pr_for_issue.py"


class Counts(TypedDict):
    open: int
    unmilestoned: int
    opened_7d: int
    closed_7d: int
    median_age_days: float | None
    release: int


class IssueRef(TypedDict):
    """Number and URL only: an issue title is untrusted text, so the report omits it."""

    number: int
    url: str


class QueueReport(TypedDict):
    generated_at: str
    health_line: str
    counts: Counts
    truncated: dict[str, bool]
    drift: list[str]
    unmilestoned: list[IssueRef]
    orphan_candidates: list[IssueRef]
    changes_requested: list[MonthRate]
    changes_requested_error: str | None
    changes_requested_denied: bool
    attempts: AttemptCounts | None
    attempts_error: str | None


class Listing(NamedTuple):
    """One issue list and whether it hit the cap (so its count is a lower bound)."""

    issues: list[IssueRow]
    truncated: bool

    @property
    def size(self) -> int:
        return len(self.issues)


def _stamp(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _read(gh: GitHub, *args: str) -> Listing:
    data = gh.call(LIST_SCRIPT, *args, "--limit", LIST_LIMIT)
    return Listing(list(data["issues"]), data["truncated"])


def _ref(issue: IssueRow) -> IssueRef:
    return {"number": issue["number"], "url": issue["url"]}


def _age_days(issue: IssueRow, now: datetime) -> float | None:
    created = issue.get("createdAt")
    if not created:
        return None
    return (now - datetime.fromisoformat(created)).total_seconds() / 86400


def median_age_days(issues: list[IssueRow], now: datetime) -> float | None:
    """Median age in days of ``issues``, one decimal.

    Returns:
        The median, or None when no issue has a creation time.
    """
    ages = [age for issue in issues if (age := _age_days(issue, now)) is not None]
    if not ages:
        return None
    return round(median(ages), 1)


def _has_open_pr(gh: GitHub, number: int) -> bool:
    # The script exits 1 when an open PR claims the issue and puts the matches in Data.
    # Any other failure, such as exit 3 with no match count, is not an answer: it propagates.
    try:
        data = gh.call(PR_SCRIPT, "--issue", str(number), "--include-current-branch")
    except GitHubError as exc:
        if exc.script != PR_SCRIPT or not exc.data.get("existing_pr_count"):
            raise
        data = exc.data
    return data["existing_pr_count"] > 0


def orphan_candidates(gh: GitHub, release_issues: list[IssueRow]) -> list[IssueRef]:
    """The release issues with no assignee and no open PR that claims them.

    Returns:
        One reference per candidate, in the order of ``release_issues``.
    """
    unassigned = [i for i in release_issues if not i["assignees"]]
    return [_ref(i) for i in unassigned if not _has_open_pr(gh, i["number"])]


def drift(counts: Counts, *, closed_truncated: bool) -> list[str]:
    """The drift findings. A truncated closed list is a lower bound, so it cannot prove growth.

    Returns:
        ``growing_queue`` and ``unmilestoned`` when they fire, in that order.
    """
    findings: list[str] = []
    if counts["opened_7d"] > counts["closed_7d"] and not closed_truncated:
        findings.append(DRIFT_GROWING)
    if counts["unmilestoned"] > 0:
        findings.append(DRIFT_UNMILESTONED)
    return findings


def _bound(count: int, *, truncated: bool) -> str:
    return f">={count}" if truncated else str(count)


def _age_text(age: float | None, *, approximate: bool) -> str:
    if age is None:
        return "n/a"
    return f"~{age}" if approximate else str(age)


def health_line(
    now: datetime,
    counts: Counts,
    truncated: dict[str, bool],
    findings: list[str],
    release_milestone: str = DEFAULT_RELEASE_MILESTONE,
) -> str:
    """One line: ``queue 2026-12-18T16:30Z: open=209 unmilestoned=0 ...``.

    A truncated list prints ``>=N``. The median prints with ``~`` when the open
    list is truncated, because it then covers only the rows returned.

    Returns:
        The line, with ``DRIFT=`` and the findings when any fired.
    """
    age_text = _age_text(counts["median_age_days"], approximate=truncated["open"])
    fields = [
        f"open={_bound(counts['open'], truncated=truncated['open'])}",
        f"unmilestoned={_bound(counts['unmilestoned'], truncated=truncated['unmilestoned'])}",
        f"opened_7d={_bound(counts['opened_7d'], truncated=truncated['opened_7d'])}",
        f"closed_7d={_bound(counts['closed_7d'], truncated=truncated['closed_7d'])}",
        f"median_age_days={age_text}",
        f"{release_milestone}={_bound(counts['release'], truncated=truncated['release'])}",
    ]
    line = f"queue {now.astimezone(UTC).strftime('%Y-%m-%dT%H:%MZ')}: {' '.join(fields)}"
    if findings:
        return f"{line} DRIFT={','.join(findings)}"
    return line


def _reads(gh: GitHub, now: datetime, release_milestone: str) -> dict[str, Listing]:
    since = _stamp(now - timedelta(days=WINDOW_DAYS))
    milestone_query = json.dumps(release_milestone, ensure_ascii=False)
    queries = {
        "open": ("--state", "open"),
        "unmilestoned": ("--search", "is:issue is:open no:milestone"),
        "release": ("--search", f"is:issue is:open milestone:{milestone_query}"),
        "opened": ("--state", "all", "--search", f"is:issue created:>={since}"),
        "closed": ("--state", "all", "--search", f"is:issue closed:>={since}"),
    }
    return {name: _read(gh, *args) for name, args in queries.items()}


def report(
    gh: GitHub,
    now: datetime,
    release_milestone: str = DEFAULT_RELEASE_MILESTONE,
    dispatcher_ledger: DispatcherLedger | None = None,
) -> QueueReport:
    """Read the queue and build the report.

    Args:
        gh: The GitHub client.
        now: The clock. Tests inject it; the CLI passes the current time.
        release_milestone: The release milestone to count, from ``config.json``.
        dispatcher_ledger: Where the factory dispatcher keeps its state, from ``config.json``.

    Returns:
        The health line, the counts, the truncation flags, the drift findings,
        the unmilestoned issues, the orphan candidates, the monthly
        changes-requested rates, and the factory attempts of the last week.

    Raises:
        CycleError: GitHub failed. Exit code 4 when the script reported an
            authentication failure (ADR-035), else 3.
    """
    try:
        lists = _reads(gh, now, release_milestone)
        orphans = orphan_candidates(gh, lists["release"].issues)
        rates = read_rates(gh.owner, gh.repo, now)
    except GitHubError as exc:
        detail = str(exc)
        auth_failure = exc.exit_code == AUTH_EXIT or token_denied(detail)
        message = f"GitHub failed while reading the queue: {detail}"
        raise CycleError(message, AUTH_EXIT if auth_failure else 3) from exc
    attempts = read_attempts(gh, now, dispatcher_ledger)
    counts: Counts = {
        "open": lists["open"].size,
        "unmilestoned": lists["unmilestoned"].size,
        "opened_7d": lists["opened"].size,
        "closed_7d": lists["closed"].size,
        "median_age_days": median_age_days(lists["open"].issues, now),
        "release": lists["release"].size,
    }
    truncated = {
        "open": lists["open"].truncated,
        "unmilestoned": lists["unmilestoned"].truncated,
        "release": lists["release"].truncated,
        "opened_7d": lists["opened"].truncated,
        "closed_7d": lists["closed"].truncated,
    }
    findings = drift(counts, closed_truncated=truncated["closed_7d"])
    line = health_line(now, counts, truncated, findings, release_milestone)
    return {
        "generated_at": _stamp(now),
        "health_line": f"{line} {rates.text} {attempts.text}",
        "counts": counts,
        "truncated": truncated,
        "drift": findings,
        "unmilestoned": [_ref(i) for i in lists["unmilestoned"].issues],
        "orphan_candidates": orphans,
        "changes_requested": rates.months,
        "changes_requested_error": rates.error,
        "changes_requested_denied": rates.denied,
        "attempts": attempts.counts,
        "attempts_error": attempts.error,
    }
