"""The ``scoreboard`` subcommand: merged-PR metrics for the loop. Nothing is estimated."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, TypedDict, cast

from scripts.factory import loop_github as github
from scripts.factory.loop_config import load_blueprint
from scripts.factory.loop_core import EXIT_LOGIC, EXIT_OK, JsonObject, LoopError

if TYPE_CHECKING:
    import argparse
    from collections.abc import Callable, Sequence
    from datetime import date

FACTORY_BODY_MARKERS = ("generated with [claude code]", "co-authored-by: claude")
OPERATOR_SOURCE = "operator input"
DEFAULT_NOT_MEASURED_REASON = "no measurement source is defined for this metric"
NOT_MEASURED_REASONS = {
    "cost_per_merged_pr_usd": "needs a cost source (hub logs) this script does not read; "
    "pass --cost-usd",
    "prs_per_1k_usd": "needs a cost source (hub logs) this script does not read; pass --cost-usd",
    "agent_hours_per_pr": "needs agent hours from a cost source this script does not read; "
    "pass --agent-hours",
    "human_touchpoints_per_merged_pr": "git and GitHub identity cannot separate human actions "
    "from agent actions; agents act under the owner account",
    "scorer_weighted_pass_rate": "comes from the friction judge's scorers, which are not "
    "yet published",
}
MEASURED_STATUS = "MEASURED"
PARTIAL_STATUS = "PARTIAL"
PARTIAL_REASON = "the PR search was truncated or incomplete; counts cover only the PRs read"
PER_THOUSAND = 1000
ROUND_DIGITS = 4


class Pr(TypedDict, total=False):
    title: str | None
    body: str | None


def today() -> date:
    return datetime.now(UTC).date()


def _not_measured(name: str, reason: str | None = None) -> JsonObject:
    return {
        "value": None,
        "status": "NOT MEASURED",
        "reason": reason or NOT_MEASURED_REASONS.get(name, DEFAULT_NOT_MEASURED_REASON),
    }


def _share(numerator: int, denominator: int, source: str) -> JsonObject:
    if denominator == 0:
        return _not_measured("", "no merged PRs in the window")
    return {
        "value": round(numerator / denominator, ROUND_DIGITS),
        "status": "MEASURED",
        "numerator": numerator,
        "denominator": denominator,
        "source": source,
    }


def is_factory_pr(pr: Pr) -> bool:
    body = (pr.get("body") or "").lower()
    return any(marker in body for marker in FACTORY_BODY_MARKERS)


def is_revert_pr(pr: Pr) -> bool:
    return (pr.get("title") or "").lstrip().lower().startswith("revert")


def _operator_metric(value: float, build: Callable[[float], float]) -> JsonObject:
    return {
        "value": round(build(value), ROUND_DIGITS),
        "status": "MEASURED",
        "source": OPERATOR_SOURCE,
    }


def _cost_metrics(
    merged: int, cost_usd: float | None, hours: float | None
) -> dict[str, JsonObject]:
    metrics: dict[str, JsonObject] = {}
    if not merged:
        return metrics
    if cost_usd is not None:
        metrics["cost_per_merged_pr_usd"] = _operator_metric(cost_usd, lambda cost: cost / merged)
        metrics["prs_per_1k_usd"] = (
            _operator_metric(cost_usd, lambda cost: merged / cost * PER_THOUSAND)
            if cost_usd > 0
            else _not_measured("", "cost must be above zero")
        )
    if hours is not None:
        metrics["agent_hours_per_pr"] = _operator_metric(hours, lambda spent: spent / merged)
    return metrics


def compute_scoreboard(
    prs: Sequence[Pr],
    metric_names: Sequence[str],
    cost_usd: float | None = None,
    agent_hours: float | None = None,
) -> dict[str, JsonObject]:
    """Build the metric block. Only measured values are reported; nothing is estimated.

    Args:
        prs: The merged PRs in the window.
        metric_names: ``config.scoreboard_metrics``.
        cost_usd: Operator-supplied spend, or None.
        agent_hours: Operator-supplied agent hours, or None.

    Returns:
        One entry per metric name, each ``MEASURED`` or ``NOT MEASURED`` with a reason.
    """
    merged = len(prs)
    measured: dict[str, JsonObject] = {
        "factory_share_of_merged_prs": _share(
            sum(1 for pr in prs if is_factory_pr(pr)),
            merged,
            "github search: PR body carries a Claude Code attribution line",
        ),
        "revert_rate": _share(
            sum(1 for pr in prs if is_revert_pr(pr)),
            merged,
            "github search: PR title starts with Revert",
        ),
        **_cost_metrics(merged, cost_usd, agent_hours),
    }
    return {name: measured.get(name) or _not_measured(name) for name in metric_names}


def mark_partial(metrics: dict[str, JsonObject]) -> dict[str, JsonObject]:
    """Downgrade every measured metric when the PR search did not return every PR.

    Args:
        metrics: The metric block from ``compute_scoreboard``.

    Returns:
        The same block with ``MEASURED`` entries changed to ``PARTIAL``. Counts stay.
        ``NOT MEASURED`` entries are unchanged.
    """
    return {
        name: {**entry, "status": PARTIAL_STATUS, "reason": PARTIAL_REASON}
        if entry["status"] == MEASURED_STATUS
        else entry
        for name, entry in metrics.items()
    }


def _check_inputs(args: argparse.Namespace, days: int) -> None:
    negative = [
        flag
        for flag, value in (("--cost-usd", args.cost_usd), ("--agent-hours", args.agent_hours))
        if value is not None and value < 0
    ]
    checks = (
        (bool(negative), f"{', '.join(negative)} must not be negative"),
        (days < 1, "--days must be at least 1"),
    )
    messages = [message for failed, message in checks if failed]
    if messages:
        raise LoopError(EXIT_LOGIC, "; ".join(messages))


def cmd_scoreboard(args: argparse.Namespace) -> tuple[int, JsonObject]:
    config = load_blueprint(args.blueprint)["config"]
    days = args.days if args.days is not None else config["scoreboard_window_days"]
    _check_inputs(args, days)
    end = today()
    start = end - timedelta(days=days)
    repo = github.current_repo()
    found = github.fetch_merged_prs(repo.owner, repo.repo, start)
    prs = cast("list[Pr]", found.items)
    partial = found.total_count > len(prs) or found.incomplete
    metrics = compute_scoreboard(prs, config["scoreboard_metrics"], args.cost_usd, args.agent_hours)
    payload: JsonObject = {
        "window": {"start": start.isoformat(), "end": end.isoformat(), "days": days},
        "merged_prs": len(prs),
        "truncated": partial,
        "incomplete_results": found.incomplete,
        "metrics": cast("JsonObject", mark_partial(metrics) if partial else metrics),
    }
    return EXIT_OK, payload
