"""The ``scoreboard`` subcommand: merged-PR metrics for the loop. Nothing is estimated."""

from __future__ import annotations

import argparse
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, date, datetime, timedelta

from scripts.factory import loop_github as github
from scripts.factory.loop_config import load_blueprint
from scripts.factory.loop_core import EXIT_LOGIC, EXIT_OK, JsonObject, LoopError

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
        "value": round(numerator / denominator, 4),
        "status": "MEASURED",
        "numerator": numerator,
        "denominator": denominator,
        "source": source,
    }


def is_factory_pr(pr: Mapping[str, object]) -> bool:
    body = str(pr.get("body") or "").lower()
    return any(marker in body for marker in FACTORY_BODY_MARKERS)


def is_revert_pr(pr: Mapping[str, object]) -> bool:
    return str(pr.get("title") or "").lstrip().lower().startswith("revert")


def _operator_metric(value: float, build: Callable[[float], float]) -> JsonObject:
    return {"value": round(build(value), 4), "status": "MEASURED", "source": OPERATOR_SOURCE}


def _cost_metrics(
    merged: int, cost_usd: float | None, hours: float | None
) -> dict[str, JsonObject]:
    metrics: dict[str, JsonObject] = {}
    if not merged:
        return metrics
    if cost_usd is not None:
        metrics["cost_per_merged_pr_usd"] = _operator_metric(cost_usd, lambda c: c / merged)
        metrics["prs_per_1k_usd"] = (
            _operator_metric(cost_usd, lambda c: merged / c * 1000)
            if cost_usd > 0
            else _not_measured("", "cost must be above zero")
        )
    if hours is not None:
        metrics["agent_hours_per_pr"] = _operator_metric(hours, lambda h: h / merged)
    return metrics


def compute_scoreboard(
    prs: Sequence[Mapping[str, object]],
    metric_names: Sequence[str],
    cost_usd: float | None = None,
    agent_hours: float | None = None,
) -> dict[str, JsonObject]:
    """Build the metric block. Only measured values are reported; nothing is estimated."""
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


def _check_inputs(args: argparse.Namespace, days: int) -> None:
    for flag, value in (("--cost-usd", args.cost_usd), ("--agent-hours", args.agent_hours)):
        if value is not None and value < 0:
            raise LoopError(EXIT_LOGIC, f"{flag} must not be negative")
    if days < 1:
        raise LoopError(EXIT_LOGIC, "--days must be at least 1")


def cmd_scoreboard(args: argparse.Namespace) -> tuple[int, JsonObject]:
    config = load_blueprint(args.blueprint)["config"]
    days = args.days if args.days is not None else config["scoreboard_window_days"]
    _check_inputs(args, days)
    end = today()
    start = end - timedelta(days=days)
    repo = github.resolve_repo_params()
    found = github.fetch_merged_prs(repo.owner, repo.repo, start)
    payload: JsonObject = {
        "window": {"start": start.isoformat(), "end": end.isoformat(), "days": days},
        "merged_prs": len(found.items),
        "truncated": found.total_count > len(found.items) or found.incomplete,
        "incomplete_results": found.incomplete,
        "metrics": compute_scoreboard(
            found.items, config["scoreboard_metrics"], args.cost_usd, args.agent_hours
        ),
    }
    return EXIT_OK, payload
