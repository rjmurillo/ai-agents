"""The queue gate: which finding qualifies for work, and the state GitHub holds for an issue.

A finding qualifies by count (``min_failed_runs`` failed runs) or by rate (at least
``min_rate_runs`` runs and a failed share of ``min_failure_rate`` or more). A daily
workflow gives 7 runs in a 7-day scan window, so the count path alone can never fire for
it.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from scripts.factory.loop_config import Config
    from scripts.factory.loop_core import Issue

RATE_DIGITS = 4
COUNT_PATH = "count"
RATE_PATH = "rate"


def failure_rate(failed_runs: int | None, total_runs: int | None) -> float | None:
    """Compute failed runs divided by total runs.

    Returns:
        The share from 0 up, rounded, or None when either count is missing or the total is 0.
    """
    if failed_runs is None or not total_runs:
        return None
    return round(failed_runs / total_runs, RATE_DIGITS)


def gate_path(failed_runs: int | None, total_runs: int | None, config: Config) -> str | None:
    """Name the path a finding takes through the gate.

    Args:
        failed_runs: The failed-run count, or None when unknown.
        total_runs: The run total, or None when the finding has none.
        config: The blueprint config.

    Returns:
        ``count`` when ``failed_runs`` reaches ``min_failed_runs``. Otherwise ``rate`` when
        ``total_runs`` reaches ``min_rate_runs`` and ``failed_runs / total_runs`` reaches
        ``min_failure_rate``. Otherwise None. The count path wins when both hold.
    """
    count_holds = failed_runs is not None and failed_runs >= config["min_failed_runs"]
    paths = ((COUNT_PATH, count_holds), (RATE_PATH, _rate_holds(failed_runs, total_runs, config)))
    return next((name for name, held in paths if held), None)


def _rate_holds(failed_runs: int | None, total_runs: int | None, config: Config) -> bool:
    if failed_runs is None:
        return False
    return (
        total_runs is not None
        and total_runs >= config["min_rate_runs"]
        and failed_runs / total_runs >= config["min_failure_rate"]
    )


def label_names(issue: Issue) -> set[str]:
    """Collect the label names of an issue.

    Returns:
        The names. A malformed label entry is skipped.
    """
    entries = issue.get("labels") or []
    names = [entry if isinstance(entry, str) else entry.get("name") for entry in entries]
    return {name for name in names if isinstance(name, str)}


def verdict_labels(config: Config) -> set[str]:
    """Name the labels that take an issue out of the queue on their own.

    Returns:
        The ``attempted`` and ``unmeasured`` labels. The three intake labels are not here:
        ``intake-sync`` sets them from the body, whoever set them last. When a bot already
        set the correct one, the issue gets no comment that explains it.
    """
    labels = config["state_labels"]
    return {labels["attempted"], labels["unmeasured"]}


def without_labels(issue: Issue, names: set[str]) -> Issue:
    """Copy an issue without some of its labels.

    Returns:
        The copy, with only the names of the labels that stay.
    """
    copy = issue.copy()
    copy["labels"] = [{"name": name} for name in sorted(label_names(issue) - names)]
    return copy


def blocked_by_count(issue: Issue) -> int:
    """Read the number of OPEN issues that block this one.

    Only users with triage or write access can set a dependency, so it is trusted state.
    The REST issue list returns ``issue_dependencies_summary.blocked_by``. It drops when a
    blocker closes, so a blocked issue returns to the normal path on its own.

    Returns:
        The count, 0 when the summary is absent or malformed.
    """
    summary = issue.get("issue_dependencies_summary") or {}
    count = summary.get("blocked_by")
    return count if isinstance(count, int) else 0
