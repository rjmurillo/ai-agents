"""Recount a tool failure or a red workflow from its source over the whole count window.

A cycle reads only the hours since the last one, so the count of one cycle is a part of
the count of the problem. An open issue that keeps its first count shows a problem that
repeats every day as a small one. ``file`` therefore counts each open issue again, from
the transcripts or from the Actions history, since the later of two times: the start of
the count window, or the last close of an issue for the key.

``report`` lists the runs behind one count. ``compare`` sets the runs before a merge
against as many runs after it.
"""

from __future__ import annotations

import re
from collections import defaultdict
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, NamedTuple

from scripts.factory.loop_config import load_blueprint
from scripts.factory.loop_core import DEFAULT_BLUEPRINT
from scripts.friction_judge import actions, recurrence, sources, transcripts
from scripts.friction_judge.findings import (
    RED_WORKFLOW_PREFIX,
    TOOL_FAILURE_PREFIX,
    is_source_key,
)
from scripts.friction_judge.github_io import GitHubError
from scripts.friction_judge.ledger import TrustedAuthors, find_ledger
from scripts.friction_judge.sources import iso_z

if TYPE_CHECKING:
    from collections.abc import Mapping

    from scripts.friction_judge.findings import Finding
    from scripts.friction_judge.github_io import GitHub
    from scripts.friction_judge.schema import (
        Config,
        MergeReport,
        PatternReport,
        PeriodCounts,
        Recurrence,
        RunRow,
    )

_WORKFLOW_PATH = re.compile(
    r"^codebase: (\.github/workflows/[A-Za-z0-9_][A-Za-z0-9._-]*\.ya?ml)$", re.MULTILINE
)
_NO_END = "9999-12-31T00:00:00Z"
# A session that was quiet for this long has ended. Agents wait hours for a host queue.
_SESSION_QUIET = timedelta(hours=6)


class SourceError(RuntimeError):
    """The source of a key cannot give a complete count."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class Recount(NamedTuple):
    """The new counts by key, and why each other key has none."""

    findings: dict[str, Finding]
    left: dict[str, str]


class Host(NamedTuple):
    """Where the counts come from."""

    config: Config
    gh: GitHub
    env: Mapping[str, str]


class _Run(NamedTuple):
    run_id: str
    failed: bool
    ended: bool = True


def recount(host: Host, state: Recurrence, bodies: Mapping[str, str]) -> Recount:
    """Count each key of ``bodies`` over the count window that ``scan`` stored.

    ``bodies`` maps a tool failure or red workflow key to its issue body. The body names
    the failure or the workflow, because a key holds only a hash or a slug of it.

    Returns:
        The findings with the new counts, and the reason for each key without one.
    """
    result = Recount({}, {})
    tool_failures: dict[str, dict[str, str]] = defaultdict(dict)
    for key, body in bodies.items():
        start = recurrence.since(state, key)
        if key.startswith(TOOL_FAILURE_PREFIX):
            # The keys that share a start time share one read of the transcripts.
            tool_failures[start][key] = body
        else:
            _recount_workflow(host, (key, body), (start, state["count_end"]), result)
    for start, group in tool_failures.items():
        _recount_tool_failures(host, group, (start, state["count_end"]), result)
    for finding in result.findings.values():
        window = (recurrence.since(state, finding.key), state["count_end"])
        finding.evidence = _evidence(finding.key, window)
    return result


def _evidence(key: str, window: tuple[str, str]) -> list[str]:
    where = (
        "the transcripts on the judge's host"
        if key.startswith(TOOL_FAILURE_PREFIX)
        else "the Actions history of the default branch"
    )
    return [
        f"Count window: {window[0]} to {window[1]}, for both counts, from {where}.",
        f"`python -m scripts.friction_judge recurrence --key {key}` lists the runs.",
    ]


def _recount_tool_failures(
    host: Host, bodies: dict[str, str], window: tuple[str, str], result: Recount
) -> None:
    start, end = window
    try:
        files = sources.session_files(host.config, host.env, datetime.fromisoformat(start))
        found, sessions = transcripts.tool_failure_findings(files, start[:-1], end[:-1], 1, 1)
    except (transcripts.TranscriptsUnavailableError, OSError) as exc:
        result.left.update((key, f"transcripts unavailable: {exc}") for key in bodies)
        return
    if not sessions:
        result.left.update((key, "no session in the count window on this host") for key in bodies)
        return
    failing = {f.key: f for f in found}
    for key, body in bodies.items():
        finding = failing.get(key) or transcripts.quiet_finding(key, body, sessions, window)
        if finding is None:
            result.left[key] = "no session shows it, and the body does not name the failure"
        else:
            result.findings[key] = finding


def _recount_workflow(
    host: Host, issue: tuple[str, str], window: tuple[str, str], result: Recount
) -> None:
    key, body = issue
    named = _WORKFLOW_PATH.search(body)
    if named is None or actions.finding_key(named[1]) != key:
        result.left[key] = "the fix target does not name the workflow of the key"
        return
    try:
        runs = _workflow_runs(host, named[1], window)
    except (GitHubError, SourceError) as exc:
        result.left[key] = f"Actions history unavailable: {exc}"
        return
    if runs:
        result.findings[key] = actions.workflow_finding(named[1], runs)
    else:
        result.left[key] = "no completed run in the count window"


def _workflow_runs(host: Host, path: str, window: tuple[str, str]) -> list[RunRow]:
    start, end = (datetime.fromisoformat(moment) for moment in window)
    branch = host.config["sources"]["actions"]["branch"]
    runs, problem = sources.workflow_history(host.gh, start, branch, path)
    if problem:
        raise SourceError(problem)
    return actions.rated_runs(runs, start, end)


def report(host: Host, now: datetime, key: str, period: recurrence.Period) -> PatternReport:
    """List the runs behind the count of one pattern, tool failure, or red workflow.

    Without a start time, the count starts where ``file`` starts it for a scan at the end
    time. With a start time, a run that began before it is left out, so the counts from
    before and after a merge share no run.

    Returns:
        Both counts, with every run id, oldest first. A source without a complete count is
        a ``SourceError``.

    Raises:
        ValueError: For a key that the judge does not count, or a bad number of sessions.
    """
    if not is_source_key(key):
        return recurrence.report(host.config, host.gh, now, key, period)
    if period.sessions is not None and period.sessions < 1:
        message = f"the number of sessions must be 1 or more, got {period.sessions}"
        raise ValueError(message)
    end = period.until or iso_z(now)
    start = period.since or _count_start(host, key, end)
    whole = period.since is not None
    runs = _source_runs(host, key, (start, end), whole=whole, for_merge=False)
    runs = runs[: period.sessions]
    return {
        "key": key,
        "since": start,
        "until": end,
        **_counts(runs),
        "scored_sessions": [run.run_id for run in runs],
    }


def _source_runs(
    host: Host, key: str, window: tuple[str, str], *, whole: bool, for_merge: bool
) -> list[_Run]:
    # With ``for_merge``, a run belongs to the side of a merge that it tested: a workflow run
    # to the period in which it was created, and a session only when its agent did work.
    if key.startswith(TOOL_FAILURE_PREFIX):
        return _session_runs(host, key, window, whole=whole, worked=for_merge)
    return _action_runs(host, key, window, whole=whole, for_merge=for_merge)


def _merge_runs(host: Host, now: datetime, key: str, period: recurrence.Period) -> list[_Run]:
    # The runs on one side of a merge, oldest first.
    if is_source_key(key):
        end = period.until or iso_z(now)
        start = period.since or _count_start(host, key, end)
        whole = period.since is not None
        return _source_runs(host, key, (start, end), whole=whole, for_merge=True)
    counted = recurrence.report(host.config, host.gh, now, key, period)
    failed = set(counted["failed_sessions"])
    return [_Run(run, run in failed) for run in counted["scored_sessions"]]


def _trusted(host: Host) -> TrustedAuthors:
    return TrustedAuthors(host.gh, host.config, find_ledger(host.gh, host.config))


def _count_start(host: Host, key: str, end: str) -> str:
    window = timedelta(hours=host.config["window"]["recurrence_hours"])
    start = iso_z(datetime.fromisoformat(end) - window)
    closed = recurrence.restarts_between(
        host.gh, host.config["label"], _trusted(host), (start, end)
    )
    return max(start, closed.get(key, ""))


def _session_runs(
    host: Host, key: str, window: tuple[str, str], *, whole: bool, worked: bool
) -> list[_Run]:
    start, end = window
    try:
        files = sources.session_files(host.config, host.env, datetime.fromisoformat(start))
        if whole:
            files = [f for f in files if not transcripts.started_before(f, start[:-1])]
        rows = transcripts.failure_runs(files, key, start[:-1], end[:-1], worked=worked)
    except (transcripts.TranscriptsUnavailableError, OSError) as exc:
        message = f"transcripts unavailable: {exc}"
        raise SourceError(message) from exc
    quiet = iso_z(datetime.fromisoformat(end) - _SESSION_QUIET)[:-1]
    return [_Run(row.session_id, row.failed, row.last_seen < quiet) for row in rows]


def _action_runs(
    host: Host, key: str, window: tuple[str, str], *, whole: bool, for_merge: bool
) -> list[_Run]:
    start, end = window
    path = _workflow_path(host, key)
    if for_merge:
        # A run tests the code of the moment it was created. Its completion time can move
        # past the end: a rerun keeps the run and changes that time.
        rows = _workflow_runs(host, path, (start, _NO_END))
        rows = [row for row in rows if row["created_at"] < end]
    else:
        rows = _workflow_runs(host, path, window)
    if whole:
        rows = [row for row in rows if row["created_at"] >= start]
    rows.sort(key=lambda row: (row["created_at"], str(row["id"])))
    return [_Run(str(row["id"]), row["conclusion"] != "success") for row in rows]


def _workflow_path(host: Host, key: str) -> str:
    # The key holds a slug of the path, so the issue that carries the key names the path.
    trusted = _trusted(host)
    for state in ("open", "closed"):
        for issue in host.gh.list_issues(label=host.config["label"], state=state):
            if not trusted.trusts(issue.get("author", "")):
                continue
            body = host.gh.issue_body(int(issue["number"]))
            named = _WORKFLOW_PATH.search(body) if recurrence.held_key(body) == key else None
            if named and actions.finding_key(named[1]) == key:
                return named[1]
    message = f"no issue with the key {key.removeprefix(RED_WORKFLOW_PREFIX)!r} names its workflow"
    raise SourceError(message)


def compare(host: Host, now: datetime, key: str, merged_at: str) -> MergeReport:
    """Compare the runs before a merge with as many runs after it.

    The runs before the merge are the newest ones that hold ``min_failed_runs`` failures
    (the loop's own limit), or all runs of the count window when they hold fewer. A short
    period after the merge then never passes for a fix: the same number of runs must
    follow first, and each session must end. A fix that already shows as many failures as
    before is measurable at once.

    Returns:
        Both counts, whether they can be compared, and whether the failures went down.
    """
    before = _merge_runs(host, now, key, recurrence.Period(until=merged_at))
    after = _merge_runs(host, now, key, recurrence.Period(since=merged_at))
    old = _newest_with(before, load_blueprint(DEFAULT_BLUEPRINT)["config"]["min_failed_runs"])
    size = old["total_runs"]
    # An open session keeps its place here, so this count of failures can only go up.
    new = _counts(after[:size])
    not_fixed = 0 < old["failed_runs"] <= new["failed_runs"]
    if not not_fixed:
        # An open session can still fail, so it is no pass yet.
        new = _counts([run for run in after if run.ended][:size])
    failures = old["failed_runs"], new["failed_runs"]
    measurable = not_fixed or (new["total_runs"] == size > 0 and any(failures))
    return {
        "key": key,
        "merged_at": merged_at,
        "before": old,
        "after": new,
        "measurable": measurable,
        "moved": failures[1] < failures[0] if measurable else None,
    }


def _newest_with(runs: list[_Run], failures: int) -> PeriodCounts:
    positions = [index for index, run in enumerate(runs) if run.failed]
    first = positions[-failures] if len(positions) >= failures else 0
    return _counts(runs[first:])


def _counts(runs: list[_Run]) -> PeriodCounts:
    failed = [run.run_id for run in runs if run.failed]
    return {"failed_runs": len(failed), "total_runs": len(runs), "failed_sessions": failed}
