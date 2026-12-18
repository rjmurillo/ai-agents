"""The three friction sources a cycle reads: the model hub, GitHub Actions, and transcripts.

Each reader returns its findings and a state string. ``ok`` means the source
was read. ``unavailable: <reason>`` means it was not, and the ledger rules use
that state to decide whether the cycle must abort.
"""

from __future__ import annotations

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
    from scripts.friction_judge.schema import Config, RunRow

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


def read_hub(
    config: Config, env: Mapping[str, str], start: datetime, end: datetime
) -> SourceResult:
    """Read hub errors, failovers, and token-spend outliers for the window.

    Returns:
        The findings read before any failure, and ``ok`` or ``unavailable: <reason>``.
    """
    limits = config["thresholds"]
    window = (start.strftime(HUB_TIME_FORMAT), end.strftime(HUB_TIME_FORMAT))
    found: list[Finding] = []
    try:
        client = hub.client_from_env(config["sources"]["hub"], env)
        found += hub.error_findings(client.query, *window, limits["hub_error_min_count"])
        found += hub.failover_findings(client.query, *window, limits["hub_failover_min_retries"])
        found += hub.spend_findings(
            client.query, *window, limits["spend_multiplier"], limits["spend_min_tokens"]
        )
    except hub.HubUnavailableError as exc:
        return SourceResult(found, f"unavailable: {exc}")
    return SourceResult(found, "ok")


def _runs_since(
    gh: GitHub, start: datetime, branch: str, status: str, workflow: str | None = None
) -> list[RunRow]:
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


def read_actions(config: Config, gh: GitHub, start: datetime, end: datetime) -> SourceResult:
    """Read workflows that keep failing on the default branch.

    Returns:
        The red-workflow findings, and ``ok`` or ``unavailable: <reason>``.
    """
    limits = config["thresholds"]
    branch = config["sources"]["actions"]["branch"]
    try:
        failed = [
            run
            for status in actions.FAILED_CONCLUSIONS
            for run in _runs_since(gh, start, branch, status)
        ]
        runs = actions.runs_for_failing_workflows(
            failed,
            lambda path: _runs_since(gh, start, branch, "completed", Path(path).name),
            start,
            end,
            limits["actions_min_failures"],
        )
        found = actions.red_workflow_findings(
            runs, start, end, limits["actions_min_failures"], limits["actions_min_failure_rate"]
        )
    except GitHubError as exc:
        return SourceResult([], f"unavailable: {exc}")
    return SourceResult(found, "ok")


def read_transcripts(
    config: Config, env: Mapping[str, str], start: datetime, end: datetime
) -> TranscriptResult:
    """Read tool failures that recur across agent session transcripts.

    Returns:
        The findings, the state, the transcript files found, and the number of
        sessions that had records in the window.
    """
    settings = config["sources"]["transcripts"]
    limits = config["thresholds"]
    root = env.get(settings["root_env"], "").strip()
    if not root:
        return TranscriptResult([], f"unavailable: {settings['root_env']} is not set", [], 0)
    files: list[Path] = []
    try:
        files = [
            path
            for path in transcripts.transcript_files(Path(root), settings["slug_contains"], start)
            if not transcripts.is_eval_session(
                path, settings["exclude_branch_prefixes"], settings["exclude_cwd_patterns"]
            )
        ]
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
