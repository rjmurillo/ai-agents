"""The three friction sources a cycle reads: the model hub, GitHub Actions, and transcripts.

Each reader returns its findings and a state string. ``ok`` means the source
was read; ``ok (<note>)`` means it was read with a stated limit.
``unavailable: <reason>`` means it was not, and the ledger rules use that
state to decide whether the cycle must abort.
"""

from __future__ import annotations

from collections import Counter
from datetime import UTC
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from scripts.friction_judge import actions, hub, transcripts
from scripts.friction_judge.github_io import GitHubError

if TYPE_CHECKING:
    from collections.abc import Mapping
    from datetime import datetime

    from scripts.friction_judge.findings import Finding
    from scripts.friction_judge.github_io import GitHub
    from scripts.friction_judge.schema import Config, HubRow, RunRow

HUB_TIME_FORMAT = "%Y-%m-%d %H:%M:%S"


class SourceResult(NamedTuple):
    findings: list[Finding]
    state: str


class TranscriptResult(NamedTuple):
    findings: list[Finding]
    state: str
    files: list[Path]
    sessions_read: int


def iso_z(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


class HubReads(NamedTuple):
    """What one hub read returned: the counts first, then the totals that bound them."""

    errors: list[HubRow]
    failovers: list[HubRow]
    spend: hub.SpendRows | None
    error_totals: Mapping[str, int]
    failover_totals: Mapping[str, int]
    sessions: hub.ClientSessions


def _read_hub_rows(client: hub.HubClient, config: Config, window: tuple[str, str]) -> HubReads:
    # The counts come first and the totals last. Ingestion only adds rows, so a total
    # read after a count is never below it.
    limits = config["thresholds"]
    errors = hub.error_rows(client.query, *window, limits["hub_error_min_count"])
    failovers = hub.failover_rows(client.query, *window, limits["hub_failover_min_retries"])
    spend = hub.spend_rows(
        client.query, *window, limits["spend_multiplier"], limits["spend_min_tokens"]
    )
    # Each finding is rated over the table its counts come from.
    error_totals = hub.provider_totals(client.query, *window, hub.ERROR_TABLE)
    failover_totals = hub.provider_totals(client.query, *window, hub.FAILOVER_TABLE)
    sessions = (
        hub.client_sessions(client.query, spend)
        if spend and spend.rows
        else hub.ClientSessions(Counter(), Counter())
    )
    return HubReads(errors, failovers, spend, error_totals, failover_totals, sessions)


def read_hub(
    config: Config, env: Mapping[str, str], start: datetime, end: datetime
) -> SourceResult:
    """Read hub errors, failovers, and token-spend outliers for the window.

    The rows come first and the totals that rate them come last. A finding with
    no known run total is not caught here: ``FindingCountsError`` stops the
    cycle instead of filing a finding with an invented rate.

    Returns:
        The findings and ``ok``, or no findings and ``unavailable: <reason>``
        when any query fails. The next cycle then reads the window again.
    """
    window = (start.strftime(HUB_TIME_FORMAT), end.strftime(HUB_TIME_FORMAT))
    try:
        reads = _read_hub_rows(hub.client_from_env(config["sources"]["hub"], env), config, window)
    except hub.HubUnavailableError as exc:
        return SourceResult([], f"unavailable: {exc}")
    found = [
        *hub.error_findings(reads.errors, reads.error_totals),
        *hub.failover_findings(reads.failovers, reads.failover_totals),
        *(hub.spend_findings(reads.spend, reads.sessions) if reads.spend else []),
    ]
    return SourceResult(found, "ok")


def _runs_since(
    gh: GitHub, start: datetime, branch: str, status: str, workflow: str | None = None
) -> actions.RunHistory:
    return actions.fetch_runs_since(
        lambda page: gh.workflow_runs(
            branch=branch,
            status=status,
            workflow=workflow,
            limit=actions.RUN_PAGE_SIZE,
            page=page,
        ),
        start,
    )


def _failed_runs(gh: GitHub, start: datetime, branch: str, capped: list[str]) -> list[RunRow]:
    failed: list[RunRow] = []
    for status in actions.FAILED_CONCLUSIONS:
        history = _runs_since(gh, start, branch, status)
        failed += history.runs
        if history.capped:
            capped.append(f"{status} runs (page cap)")
    return failed


def workflow_history(
    gh: GitHub, start: datetime, branch: str, path: str
) -> tuple[list[RunRow], str]:
    """Read the completed runs of one workflow since ``start``.

    Returns:
        The runs and an empty string, or no runs and why the history is incomplete.
    """
    history = actions.steady_history(
        lambda: _runs_since(gh, start, branch, "completed", Path(path).name), start
    )
    if history.capped:
        return [], "page cap"
    if not history.steady:
        return [], "GitHub gave a different run list on each read"
    if actions.outlasts_slack(history.runs):
        return [], "a run stayed open over one day"
    return history.runs, ""


def read_actions(config: Config, gh: GitHub, start: datetime, end: datetime) -> SourceResult:
    """Read workflows that keep failing on the default branch.

    A workflow is not rated when its history is incomplete: the page cap
    stopped the read, repeated reads did not agree, or a run stayed open longer
    than the paging slack, so a run that started before the horizon can be missing.
    Each gives a wrong
    failure count and rate. The state names each incomplete history, so the
    cycle record shows it.

    Returns:
        The red-workflow findings, and ``ok``, ``ok (incomplete history: ...)``,
        or ``unavailable: <reason>``.
    """
    limits = config["thresholds"]
    branch = config["sources"]["actions"]["branch"]
    capped: list[str] = []

    def completed_for(path: str) -> list[RunRow]:
        runs, problem = workflow_history(gh, start, branch, path)
        if problem:
            capped.append(f"{path} ({problem})")
        return runs

    try:
        failed = _failed_runs(gh, start, branch, capped)
        runs = actions.runs_for_failing_workflows(
            failed, completed_for, start, end, limits["actions_min_failures"]
        )
    except GitHubError as exc:
        return SourceResult([], f"unavailable: {exc}")
    found = actions.red_workflow_findings(
        runs, start, end, limits["actions_min_failures"], limits["actions_min_failure_rate"]
    )
    state = f"ok (incomplete history: {', '.join(capped)})" if capped else "ok"
    return SourceResult(found, state)


def session_files(config: Config, env: Mapping[str, str], start: datetime) -> list[Path]:
    """Find the transcripts of agent sessions that changed since ``start``, without eval runs.

    Returns:
        The transcript files, sorted by path.

    Raises:
        TranscriptsUnavailableError: The root is not set, or it holds no matching project.
    """
    settings = config["sources"]["transcripts"]
    root = env.get(settings["root_env"], "").strip()
    if not root:
        message = f"{settings['root_env']} is not set"
        raise transcripts.TranscriptsUnavailableError(message)
    return [
        path
        for path in transcripts.transcript_files(Path(root), settings["slug_contains"], start)
        if not transcripts.is_eval_session(
            path, settings["exclude_branch_prefixes"], settings["exclude_cwd_patterns"]
        )
    ]


def read_transcripts(
    config: Config, env: Mapping[str, str], start: datetime, end: datetime
) -> TranscriptResult:
    """Read tool failures that recur across agent session transcripts.

    Returns:
        The findings, the state, the transcript files found, and the number of
        sessions that had records of their own in the window.
    """
    limits = config["thresholds"]
    files: list[Path] = []
    try:
        files = session_files(config, env, start)
        found, sessions_read = transcripts.tool_failure_findings(
            files,
            iso_z(start)[:-1],
            iso_z(end)[:-1],
            limits["transcript_min_sessions"],
            limits["transcript_min_occurrences"],
        )
    except (transcripts.TranscriptsUnavailableError, OSError) as exc:
        return TranscriptResult([], f"unavailable: {exc}", files, 0)
    return TranscriptResult(found, "ok", files, sessions_read)
