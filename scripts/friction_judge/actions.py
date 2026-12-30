"""Agent-and-tool friction from GitHub Actions: workflows that keep failing on main."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta
from itertools import groupby
from operator import itemgetter
from typing import TYPE_CHECKING, NamedTuple

from scripts.friction_judge.findings import RED_WORKFLOW_PREFIX, Cost, Finding, slug

if TYPE_CHECKING:
    from collections.abc import Callable

    from scripts.friction_judge.schema import RunRow

FAILED_CONCLUSIONS = ("failure", "timed_out")
RATED_CONCLUSIONS = frozenset({"success", *FAILED_CONCLUSIONS})
RUN_PAGE_SIZE = 100
MAX_RUN_PAGES = 10
# A run created before the window start can finish inside it. Page this far past the start.
RUN_COMPLETION_SLACK = timedelta(days=1)
MIN_HISTORY_READS = 3
MAX_HISTORY_READS = 6
WHOLE_READS = 2


def completed_at(run: RunRow) -> datetime:
    """When a completed run finished: its ``updated_at`` stamp.

    Returns:
        The completion time of ``run``.
    """
    return datetime.fromisoformat(run["updated_at"])


def _created(run: RunRow) -> datetime:
    return datetime.fromisoformat(run["created_at"])


class RunHistory(NamedTuple):
    runs: list[RunRow]
    capped: bool
    steady: bool = True


def fetch_runs_since(fetch_page: Callable[[int], list[RunRow]], start: datetime) -> RunHistory:
    """Page through newest-first runs until a page reaches back before the window.

    Stops at an empty page, at a full page whose oldest run was created more than
    ``RUN_COMPLETION_SLACK`` before ``start``, or after ``MAX_RUN_PAGES`` pages. A short
    page can be the end of the history or a page that lacks runs, so the next page decides,
    also when the short page reaches past that horizon.
    A run created earlier than that horizon is not read, even when it finishes
    inside the window (for example, a run that waits days for an environment
    approval). A missed failure lowers the rate; a missed success raises it and
    can make a finding. ``outlasts_slack`` finds the workflows where this can
    happen, so the caller does not rate them.

    Returns:
        Every run on the pages read, once each, and ``capped`` when the page cap stopped
        the read before it reached the horizon, so the history is incomplete. ``steady`` is
        false when runs followed a short page: that page lacked runs. Such a read still
        goes on to the horizon, so that its runs can show what another read lacks.
    """
    horizon = start - RUN_COMPLETION_SLACK
    # A run that ends during the read moves the rows, so one run can be on two pages.
    runs: dict[int | str, RunRow] = {}
    short = gap = False
    for page in range(1, MAX_RUN_PAGES + 1):
        rows = fetch_page(page)
        runs.update((r["id"], r) for r in rows)
        gap = gap or (short and bool(rows))
        short = len(rows) < RUN_PAGE_SIZE
        may_end = gap or not short
        if not rows or (may_end and min(_created(r) for r in rows) < horizon):
            return RunHistory(list(runs.values()), capped=False, steady=not gap)
    return RunHistory(list(runs.values()), capped=True, steady=not gap)


def steady_history(read: Callable[[], RunHistory], start: datetime) -> RunHistory:
    """Repeat a history read until two reads hold every run that any read returned.

    GitHub can leave runs out of a list and still report success. On 2026-12-30, 7 reads
    of one workflow within 5 minutes gave 309 runs 4 times, 293 once, and 32 twice. Every
    returned run was real, so a read that lacks a run of another read does not count. The
    same short answer came twice, so two equal reads alone are not enough. Only runs that
    ended since ``start`` are compared: no other run enters the count, and a new run can
    move an older one off the last page.
    A run that starts again during the reads leaves the list of completed runs. Then the
    reads do not settle, and the next cycle reads the history again.

    Returns:
        A read that holds every run seen, a capped read without a gap at once, or no runs
        with ``steady`` false when ``MAX_HISTORY_READS`` reads did not settle.
    """
    reads: list[tuple[RunHistory, set[int | str]]] = []
    for _ in range(MAX_HISTORY_READS):
        history = read()
        if history.capped and history.steady:
            return history
        reads.append((history, {r["id"] for r in history.runs if completed_at(r) >= start}))
        every = set().union(*(ids for _, ids in reads))
        whole = [found for found, ids in reads if found.steady and ids == every]
        if len(reads) >= MIN_HISTORY_READS and len(whole) >= WHOLE_READS:
            return whole[-1]
    return RunHistory([], capped=False, steady=False)


def outlasts_slack(runs: list[RunRow]) -> bool:
    """Whether any first-attempt rated run stayed open longer than ``RUN_COMPLETION_SLACK``.

    Such a workflow can have a run that started before the paging horizon and
    finished inside the window, which the read misses. A history without one
    can still miss such a run, but only one that no other read run resembles.

    A re-run keeps its first ``created_at`` and moves ``updated_at``, so a
    re-run (``run_attempt`` above 1) is not evidence of a long run and is
    skipped. A cancelled or skipped run never enters the rate, so it is
    skipped too. A re-run of a run created before the horizon is not read.

    Returns:
        True when such a run completed more than the slack after its creation.
    """
    return any(
        completed_at(r) - _created(r) > RUN_COMPLETION_SLACK
        for r in runs
        if r.get("conclusion") in RATED_CONCLUSIONS and int(r.get("run_attempt") or 1) == 1
    )


def runs_for_failing_workflows(
    failed: list[RunRow],
    completed_for: Callable[[str], list[RunRow]],
    start: datetime,
    end: datetime,
    min_failures: int,
) -> list[RunRow]:
    """Completed runs of each workflow that failed ``min_failures`` times in the window.

    A run counts when it completed in ``[start, end)``.

    The newest completed runs across all workflows cover only a few hours of a
    busy default branch, so the failure rate needs each failing workflow's own
    run history. Workflows under ``.github/workflows/`` only: a dynamic
    workflow (Dependabot, Copilot) has no file to query by.

    Returns:
        The completed runs of every workflow that failed often enough.
    """
    counts: dict[str, int] = defaultdict(int)
    for run in failed:
        path = run.get("workflow_path") or ""
        if path.startswith(".github/workflows/") and start <= completed_at(run) < end:
            counts[path] += 1
    paths = sorted(p for p, n in counts.items() if n >= min_failures)
    return [run for path in paths for run in completed_for(path)]


def _workflow_key(run: RunRow) -> str:
    for field in ("workflow_path", "workflow"):
        value = run.get(field)
        if value:
            return str(value)
    return run["name"]


def finding_key(path: str) -> str:
    return RED_WORKFLOW_PREFIX + slug(path, 80)


def rated_runs(runs: list[RunRow], start: datetime, end: datetime) -> list[RunRow]:
    """The runs that completed in the period with a result that enters the failure rate.

    Returns:
        The runs in their given order.
    """
    return [
        run
        for run in runs
        if start <= completed_at(run) < end and run.get("conclusion") in RATED_CONCLUSIONS
    ]


def red_workflow_findings(
    runs: list[RunRow],
    start: datetime,
    end: datetime,
    min_failures: int,
    min_failure_rate: float,
) -> list[Finding]:
    """One finding per workflow whose completed default-branch runs fail too often in the window.

    ``runs`` are completed runs from ``get_workflow_runs.py``. A run belongs to the
    window by its completion time, so a run created before ``end`` that finishes
    after it is counted by the next cycle, once. Runs outside the window are ignored.
    The cost is runner minutes spent on failed runs.

    Returns:
        One finding per workflow over both thresholds, ordered by workflow path.
    """
    rated = sorted(rated_runs(runs, start, end), key=_workflow_key)
    by_workflow = {path: list(group) for path, group in groupby(rated, key=_workflow_key)}
    findings = []
    for path, members in sorted(by_workflow.items()):
        failed = sum(r["conclusion"] != "success" for r in members)
        if failed >= min_failures and failed / len(members) >= min_failure_rate:
            findings.append(workflow_finding(path, members))
    return findings


def workflow_finding(path: str, members: list[RunRow]) -> Finding:
    """Describe the failed runs among ``members``, the rated runs of the workflow at ``path``.

    Returns:
        The finding. Its failure count is 0 when every run passed.
    """
    failed = [r for r in members if r["conclusion"] != "success"]
    minutes = sum((completed_at(r) - _created(r)).total_seconds() for r in failed) / 60
    passed = [r["created_at"] for r in members if r["conclusion"] == "success"]
    shown = failed or members
    name = shown[0].get("workflow") or shown[0]["name"]
    events = sorted({r.get("event", "") for r in failed}) or ["none"]
    return Finding(
        key=finding_key(path),
        friction_class="agent-tool",
        title=f"{name} fails on the default branch",
        source="actions",
        cost=Cost(unit="runner_minutes_on_failed_runs", value=round(minutes, 1)),
        fix_detail=path,
        root_cause=(
            f"Workflow `{path}` failed {len(failed)} times on the default branch "
            f"(events: {', '.join(events)}). Last green run in the window: "
            f"{max(passed, default='none in window')}. "
            "A red default branch makes every agent PR triage a failure it did not cause."
        ),
        counts={"failed_runs": len(failed), "total_runs": len(members)},
        first_seen=min(r["created_at"] for r in shown),
        last_seen=max(r["created_at"] for r in shown),
        ids=[str(r["id"]) for r in sorted(failed, key=itemgetter("created_at"), reverse=True)],
        search_terms=[name],
    )
