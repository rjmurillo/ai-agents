"""The ``queue`` subcommand: parse friction issues, classify them, and rank the ready ones."""

from __future__ import annotations

import argparse
import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from scripts.factory import loop_github as github
from scripts.factory.loop_config import load_blueprint
from scripts.factory.loop_core import (
    EXIT_OK,
    JsonObject,
    clean_number,
    is_int,
    load_json_strict,
)

COST_KEYS = ("tokens", "wall_minutes", "retries", "blocked_hours")

_FENCE_RE = re.compile(r"```friction-finding[ \t]*\r?\n(.*?)\r?\n[ \t]*```", re.DOTALL)
_SEP = r"\**\s*:\s*\**\s*"
_PROSE_PATTERNS: dict[str, re.Pattern[str]] = {
    "failed_runs": re.compile(rf"failed runs?{_SEP}([\d,]+)", re.IGNORECASE),
    "tokens": re.compile(rf"\btokens?{_SEP}([\d,]+)", re.IGNORECASE),
    "retries": re.compile(rf"\bretries{_SEP}([\d,]+)", re.IGNORECASE),
    "wall_minutes": re.compile(rf"\bwall(?: time)?(?: minutes)?{_SEP}([\d.]+)", re.IGNORECASE),
    "blocked_hours": re.compile(rf"\bblocked hours{_SEP}([\d.]+)", re.IGNORECASE),
    "friction_class": re.compile(rf"friction class{_SEP}(.+)", re.IGNORECASE),
}


@dataclass
class ParsedFinding:
    friction_class: str = ""
    metric: str = ""
    failed_runs: int | None = None
    cost: dict[str, float] = field(default_factory=dict)
    evidence: list[str] = field(default_factory=list)
    suspected_root_cause: str = ""
    source: str = "none"
    problems: list[str] = field(default_factory=list)


def _text_field(data: Mapping[str, Any], key: str) -> str:
    value = data.get(key)
    return value if isinstance(value, str) else ""


def _runs_field(value: object, problems: list[str]) -> int | None:
    if value is None:
        return None
    if is_int(value) and isinstance(value, int) and value >= 0:
        return value
    problems.append("failed_runs must be a non-negative integer")
    return None


def _cost_field(raw: object, problems: list[str]) -> dict[str, float]:
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        problems.append("cost must be an object")
        return {}
    cost: dict[str, float] = {}
    for key in COST_KEYS:
        if key not in raw:
            continue
        number = clean_number(raw[key])
        if number is None:
            problems.append(f"cost.{key} must be a finite non-negative number")
        else:
            cost[key] = number
    return cost


def _parse_fenced(body: str) -> ParsedFinding | None:
    match = _FENCE_RE.search(body)
    if not match:
        return None
    try:
        data = load_json_strict(match.group(1))
    except ValueError:
        return None
    if not isinstance(data, dict):
        return None
    problems: list[str] = []
    evidence = data.get("evidence")
    return ParsedFinding(
        friction_class=_text_field(data, "friction_class"),
        metric=_text_field(data, "metric"),
        failed_runs=_runs_field(data.get("failed_runs"), problems),
        cost=_cost_field(data.get("cost"), problems),
        evidence=[e for e in evidence if isinstance(e, str)] if isinstance(evidence, list) else [],
        suspected_root_cause=_text_field(data, "suspected_root_cause"),
        source="fenced",
        problems=problems,
    )


def _prose_runs(text: str, problems: list[str]) -> int | None:
    try:
        return int(text.replace(",", ""))
    except ValueError:
        problems.append("failed runs is not a readable integer")
        return None


def _prose_number(key: str, text: str, problems: list[str]) -> float | None:
    try:
        number = clean_number(float(text.replace(",", "")))
    except ValueError:
        number = None
    if number is None:
        problems.append(f"{key} is not a finite non-negative number")
    return number


def _parse_prose(body: str) -> ParsedFinding:
    found: dict[str, str] = {}
    for key, pattern in _PROSE_PATTERNS.items():
        match = pattern.search(body)
        if match:
            found[key] = match.group(1).strip()
    problems: list[str] = []
    runs = _prose_runs(found["failed_runs"], problems) if "failed_runs" in found else None
    cost: dict[str, float] = {}
    for key in COST_KEYS:
        number = _prose_number(key, found[key], problems) if key in found else None
        if number is not None:
            cost[key] = number
    return ParsedFinding(
        friction_class=found.get("friction_class", "").strip("* "),
        failed_runs=runs,
        cost=cost,
        source="prose" if found else "none",
        problems=problems,
    )


def parse_finding(body: object) -> ParsedFinding:
    """Parse a friction finding. A valid fenced block wins; prose lines are the fallback."""
    text = body if isinstance(body, str) else ""
    return _parse_fenced(text) or _parse_prose(text)


def _safe_parse(body: object) -> ParsedFinding:
    try:
        return parse_finding(body)
    except (ArithmeticError, ValueError, TypeError) as exc:
        return ParsedFinding(problems=[f"finding could not be read: {exc}"])


def compute_cost_agent_minutes(cost: Mapping[str, float], ranking: Mapping[str, float]) -> float:
    """tokens / tokens_per_agent_minute + wall + retries * per-retry + blocked * per-hour."""
    return (
        cost.get("tokens", 0.0) / ranking["tokens_per_agent_minute"]
        + cost.get("wall_minutes", 0.0)
        + cost.get("retries", 0.0) * ranking["minutes_per_retry"]
        + cost.get("blocked_hours", 0.0) * ranking["minutes_per_blocked_hour"]
    )


def classify_finding(
    finding: ParsedFinding, comment_bodies: Sequence[str], config: Mapping[str, Any]
) -> str:
    """Return attempted, unparsed, below_threshold, or ready. The attempt marker wins."""
    if any(config["attempt_marker"] in body for body in comment_bodies):
        return "attempted"
    if finding.problems or finding.failed_runs is None or not finding.cost:
        return "unparsed"
    if finding.failed_runs < config["min_failed_runs"]:
        return "below_threshold"
    return "ready"


def trusted_bodies(comments: Sequence[Mapping[str, Any]]) -> list[str]:
    """Comment bodies from owners, members, and collaborators only."""
    return [c.get("body") or "" for c in comments if github.is_trusted(c)]


def _queue_item(
    issue: Mapping[str, Any], finding: ParsedFinding, cost: float, status: str
) -> JsonObject:
    return {
        "issue": issue.get("number"),
        "title": issue.get("title", ""),
        "url": issue.get("html_url", ""),
        "created_at": issue.get("created_at", ""),
        "status": status,
        "friction_class": finding.friction_class,
        "metric": finding.metric,
        "failed_runs": finding.failed_runs,
        "cost": finding.cost,
        "cost_agent_minutes": round(cost, 4),
        "evidence": finding.evidence,
        "suspected_root_cause": finding.suspected_root_cause,
        "parsed_from": finding.source,
        "problems": finding.problems,
    }


def rank_ready(items: list[JsonObject]) -> list[JsonObject]:
    """Sort by cost desc, then failed runs desc, then oldest issue first."""
    return sorted(
        items,
        key=lambda item: (-item["cost_agent_minutes"], -item["failed_runs"], item["created_at"]),
    )


def _cost_or_problem(finding: ParsedFinding, ranking: Mapping[str, float]) -> float:
    try:
        cost = compute_cost_agent_minutes(finding.cost, ranking)
    except ArithmeticError:
        cost = math.inf
    if math.isfinite(cost):
        return cost
    finding.problems.append("cost_agent_minutes is not finite")
    return 0.0


def build_queue(
    issues: Sequence[Mapping[str, Any]],
    comments_by_issue: Mapping[int, Sequence[str]],
    config: Mapping[str, Any],
) -> JsonObject:
    """Pure queue builder. ``comments_by_issue`` holds trusted comment bodies only.

    A malformed issue lands in ``unparsed`` with its problems listed. It never raises.
    """
    groups: dict[str, list[JsonObject]] = {
        "ready": [],
        "below_threshold": [],
        "unparsed": [],
        "attempted": [],
    }
    for issue in issues:
        if "pull_request" in issue:
            continue
        finding = _safe_parse(issue.get("body"))
        cost = _cost_or_problem(finding, config["cost_ranking"])
        comments = comments_by_issue.get(issue.get("number", -1), ())
        status = classify_finding(finding, comments, config)
        groups[status].append(_queue_item(issue, finding, cost, status))
    groups["ready"] = rank_ready(groups["ready"])
    counts = {name: len(items) for name, items in groups.items()}
    counts["total"] = sum(counts.values())
    return {"label": config["issue_label"], "counts": counts, **groups}


def cmd_queue(args: argparse.Namespace) -> tuple[int, JsonObject]:
    config = load_blueprint(args.blueprint)["config"]
    repo = github.resolve_repo_params()
    issues = [
        issue
        for issue in github.fetch_issues(repo.owner, repo.repo, config["issue_label"], "open")
        if "pull_request" not in issue
    ]
    comments: dict[int, list[str]] = {}
    for issue in issues:
        if issue.get("comments", 0):
            fetched = github.fetch_comments(repo.owner, repo.repo, issue["number"])
            comments[issue["number"]] = trusted_bodies(fetched)
    return EXIT_OK, build_queue(issues, comments, config)
