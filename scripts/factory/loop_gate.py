"""The queue gate: which finding qualifies for work.

A finding qualifies by count (``min_failed_runs`` failed runs) or by rate (at least
``min_rate_runs`` runs and a failed share of ``min_failure_rate`` or more). A daily
workflow gives 7 runs in a 7-day scan window, so the count path alone can never fire for
it.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from scripts.factory.loop_config import Config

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
    if failed_runs is None:
        return None
    if failed_runs >= config["min_failed_runs"]:
        return COUNT_PATH
    if total_runs is not None and total_runs >= config["min_rate_runs"]:
        share = failed_runs / total_runs
        return RATE_PATH if share >= config["min_failure_rate"] else None
    return None
