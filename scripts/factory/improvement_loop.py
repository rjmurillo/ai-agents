#!/usr/bin/env python3
"""Deterministic helpers for the factory improvement loop.

The loop definition lives in
``.project-toolkit/factory/improvement-loop/blueprint.yaml``. This script reads
its ``config`` section and checks the shape of ``types`` and ``stages``. The
agent that runs a cycle calls these subcommands and prints their JSON.

Subcommands:
    validate     Check the blueprint shape.
    queue        List open friction issues, parse them, and rank the ready ones.
    ledger       Read the cycle ledger issue, or append one cycle record.
    check-paths  Fail when a diff touches a protected path.
    scoreboard   Count merged PRs in a window and report the loop metrics.

EXIT CODES (ADR-035):
    0 - ok
    1 - logic error (invalid blueprint, bad record, protected path touched)
    2 - config error (blueprint unreadable, repository not inferable)
    3 - external error (GitHub API or git failure)
    4 - auth error (GitHub refused the credentials)
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlencode

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
# The file runs as `python scripts/factory/improvement_loop.py`, so sys.path[0] is
# `scripts/factory` and the `scripts` package is unreachable without this.
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.github_core.api import (  # noqa: E402
    _run_gh,
    create_issue_comment,
    get_issue_comments,
    gh_api_paginated,
    resolve_repo_params,
)

EXIT_OK = 0
EXIT_LOGIC = 1
EXIT_CONFIG = 2
EXIT_EXTERNAL = 3
EXIT_AUTH = 4

DEFAULT_BLUEPRINT = REPO_ROOT / ".project-toolkit/factory/improvement-loop/blueprint.yaml"

REQUIRED_TOP_LEVEL = ("name", "version", "config", "types", "stages")
PRIMITIVES = ("str", "int", "float", "bool", "dict")
CYCLE_OUTCOMES = ("pr", "no-pr", "no-op", "aborted")
COST_KEYS = ("tokens", "wall_minutes", "retries", "blocked_hours")
COST_RANKING_KEYS = ("tokens_per_agent_minute", "minutes_per_retry", "minutes_per_blocked_hour")

# Config keys the subcommands read, with the type expression each must match.
CONFIG_SCHEMA: dict[str, str] = {
    "cadence_minutes": "int",
    "issue_label": "str",
    "ledger_issue_title": "str",
    "ledger_label": "str",
    "cycle_marker": "str",
    "attempt_marker": "str",
    "min_failed_runs": "int",
    "abort_after_cycles_without_pr": "int",
    "cost_ranking": "dict",
    "protected_paths": "list[str]",
    "scoreboard_window_days": "int",
    "scoreboard_metrics": "list[str]",
}
POSITIVE_INT_KEYS = (
    "cadence_minutes",
    "min_failed_runs",
    "abort_after_cycles_without_pr",
    "scoreboard_window_days",
)
NON_EMPTY_STR_KEYS = (
    "issue_label",
    "ledger_issue_title",
    "ledger_label",
    "cycle_marker",
    "attempt_marker",
)

SEARCH_PAGE_SIZE = 100
SEARCH_MAX_PAGES = 10
GH_TIMEOUT_SECONDS = 30
LEDGER_LABEL_COLOR = "ededed"

FACTORY_BODY_MARKERS = ("generated with [claude code]", "co-authored-by: claude")


class LoopError(Exception):
    """A failure that maps to an ADR-035 exit code."""

    def __init__(self, code: int, message: str, details: Sequence[str] = ()) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = list(details)


# ---------------------------------------------------------------------------
# Type expressions and value matching
# ---------------------------------------------------------------------------

_LIST_RE = re.compile(r"list\[(.+)\]")
_DICT_RE = re.compile(r"dict\[\s*str\s*,\s*(.+)\]")


def _is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def type_expr_ok(expr: object, names: Mapping[str, Any]) -> bool:
    """True when ``expr`` is a primitive, a blueprint type name, or list/dict of those."""
    if not isinstance(expr, str):
        return False
    expr = expr.strip()
    if expr in PRIMITIVES or expr in names:
        return True
    inner = _LIST_RE.fullmatch(expr) or _DICT_RE.fullmatch(expr)
    return bool(inner) and type_expr_ok(inner.group(1), names)


def _primitive_matches(value: object, name: str) -> bool:
    if name == "str":
        return isinstance(value, str)
    if name == "int":
        return _is_int(value)
    if name == "float":
        return _is_number(value)
    if name == "bool":
        return isinstance(value, bool)
    return isinstance(value, dict)


def value_matches(value: object, expr: str, types: Mapping[str, Any]) -> bool:
    """True when ``value`` matches the type expression, resolving blueprint type names."""
    expr = expr.strip()
    if expr in PRIMITIVES:
        return _primitive_matches(value, expr)
    list_match = _LIST_RE.fullmatch(expr)
    if list_match:
        return isinstance(value, list) and all(
            value_matches(item, list_match.group(1), types) for item in value
        )
    dict_match = _DICT_RE.fullmatch(expr)
    if dict_match:
        return isinstance(value, dict) and all(
            value_matches(item, dict_match.group(1), types) for item in value.values()
        )
    spec = types.get(expr)
    if not isinstance(spec, dict):
        return False
    return (
        isinstance(value, dict)
        and set(value) == set(spec)
        and all(value_matches(value[key], str(sub), types) for key, sub in spec.items())
    )


# ---------------------------------------------------------------------------
# Blueprint validation
# ---------------------------------------------------------------------------


def _check_config(config: object) -> list[str]:
    if not isinstance(config, dict):
        return ["config must be a mapping"]
    errors: list[str] = []
    for key, expr in CONFIG_SCHEMA.items():
        if key not in config:
            errors.append(f"config.{key} is missing")
        elif not value_matches(config[key], expr, {}):
            errors.append(f"config.{key} must be {expr}")
    errors.extend(_check_config_values(config))
    return errors


def _check_config_values(config: Mapping[str, Any]) -> list[str]:
    errors: list[str] = []
    for key in POSITIVE_INT_KEYS:
        if _is_int(config.get(key)) and config[key] < 1:
            errors.append(f"config.{key} must be at least 1")
    for key in NON_EMPTY_STR_KEYS:
        if isinstance(config.get(key), str) and not config[key].strip():
            errors.append(f"config.{key} must not be empty")
    ranking = config.get("cost_ranking")
    if isinstance(ranking, dict):
        for key in COST_RANKING_KEYS:
            value = ranking.get(key)
            if not _is_number(value) or value <= 0:
                errors.append(f"config.cost_ranking.{key} must be a positive number")
    return errors


def _check_types(types: object) -> list[str]:
    if not isinstance(types, dict):
        return ["types must be a mapping"]
    errors: list[str] = []
    for name, fields in types.items():
        if not isinstance(fields, dict):
            errors.append(f"types.{name} must map field names to types")
            continue
        for field_name, expr in fields.items():
            if not type_expr_ok(expr, types):
                errors.append(f"types.{name}.{field_name} has unknown type {expr!r}")
    return errors


def _check_stage_io(stage_id: str, stage: Mapping[str, Any], types: Mapping[str, Any]) -> list[str]:
    errors: list[str] = []
    for section in ("inputs", "outputs"):
        block = stage.get(section)
        if not isinstance(block, dict):
            errors.append(f"stage {stage_id}: {section} must be a mapping")
            continue
        for name, expr in block.items():
            if not type_expr_ok(expr, types):
                errors.append(f"stage {stage_id}: {section}.{name} has unknown type {expr!r}")
    return errors


def _check_stage(
    stage: object, index: int, types: Mapping[str, Any], base_dir: Path, seen: set[str]
) -> list[str]:
    if not isinstance(stage, dict):
        return [f"stages[{index}] must be a mapping"]
    stage_id = stage.get("id")
    label = stage_id if isinstance(stage_id, str) and stage_id else f"stages[{index}]"
    errors: list[str] = []
    if not isinstance(stage_id, str) or not stage_id:
        errors.append(f"{label}: id must be a non-empty string")
    elif stage_id in seen:
        errors.append(f"stage id {stage_id!r} is duplicated")
    else:
        seen.add(stage_id)
    prompt = stage.get("prompt")
    if not isinstance(prompt, str) or not prompt:
        errors.append(f"stage {label}: prompt must be a file path string")
    elif not (base_dir / prompt).is_file():
        errors.append(f"stage {label}: prompt file {prompt} does not exist")
    if not isinstance(stage.get("next"), str):
        errors.append(f"stage {label}: next must be a string")
    return errors + _check_stage_io(label, stage, types)


def _check_stages(stages: object, types: object, base_dir: Path) -> list[str]:
    if not isinstance(stages, list) or not stages:
        return ["stages must be a non-empty list"]
    type_map = types if isinstance(types, dict) else {}
    seen: set[str] = set()
    errors: list[str] = []
    for index, stage in enumerate(stages):
        errors.extend(_check_stage(stage, index, type_map, base_dir, seen))
    return errors


def validate_blueprint(blueprint: object, base_dir: Path) -> list[str]:
    """Return every shape error in the blueprint. An empty list means valid."""
    if not isinstance(blueprint, dict):
        return ["blueprint must be a mapping"]
    errors = [f"{key} is missing" for key in REQUIRED_TOP_LEVEL if key not in blueprint]
    if "config" in blueprint:
        errors.extend(_check_config(blueprint["config"]))
    if "types" in blueprint:
        errors.extend(_check_types(blueprint["types"]))
    if "stages" in blueprint:
        errors.extend(_check_stages(blueprint["stages"], blueprint.get("types"), base_dir))
    return errors


def _read_yaml(path: Path) -> tuple[Any, str | None]:
    """Read the blueprint. Returns (data, yaml_error). Unreadable file raises exit 2."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise LoopError(EXIT_CONFIG, f"cannot read blueprint {path}: {exc}") from exc
    try:
        return yaml.safe_load(text), None
    except yaml.YAMLError as exc:
        return None, f"blueprint is not valid YAML: {exc}"


def load_blueprint(path: Path) -> dict[str, Any]:
    """Load a blueprint for a subcommand that reads config. Any shape error is exit 2."""
    data, yaml_error = _read_yaml(path)
    errors = [yaml_error] if yaml_error else validate_blueprint(data, path.parent)
    if errors:
        raise LoopError(EXIT_CONFIG, f"blueprint {path} is invalid", errors)
    return data


# ---------------------------------------------------------------------------
# Output and GitHub access
# ---------------------------------------------------------------------------


def _emit(payload: Mapping[str, Any]) -> None:
    print(json.dumps(payload, indent=2))


def _gh_failure_code(text: str) -> int:
    lowered = text.lower()
    auth_markers = ("401", "403", "bad credentials", "gh auth login", "authentication")
    return EXIT_AUTH if any(marker in lowered for marker in auth_markers) else EXIT_EXTERNAL


def _gh_call(args: list[str]) -> object:
    """Run ``gh`` through github_core and return parsed JSON. Failure raises LoopError."""
    try:
        result = _run_gh(args, timeout=GH_TIMEOUT_SECONDS)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise LoopError(EXIT_EXTERNAL, f"gh {args[0]} failed to run: {exc}") from exc
    if result.returncode != 0:
        detail = (result.stderr or result.stdout).strip()
        raise LoopError(_gh_failure_code(detail), f"gh {' '.join(args[:2])} failed: {detail}")
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise LoopError(EXIT_EXTERNAL, f"gh returned invalid JSON: {exc}") from exc


def fetch_open_issues(owner: str, repo: str, label: str) -> list[dict]:
    endpoint = f"repos/{owner}/{repo}/issues?state=open&labels={quote(label)}"
    return gh_api_paginated(endpoint)


def fetch_comments(owner: str, repo: str, number: int) -> list[dict]:
    return get_issue_comments(owner, repo, number)


def fetch_merged_prs(owner: str, repo: str, since: date) -> tuple[list[dict], int]:
    """Page ``search/issues`` for merged PRs. Returns (items, total_count).

    ``gh_api_paginated`` expects list pages, and the search endpoint returns a dict
    with ``items``, so this pages the search itself. The search API serves at most
    1000 results; the caller compares ``total_count`` with the items read.
    """
    query = f"repo:{owner}/{repo} is:pr is:merged merged:>={since.isoformat()}"
    items: list[dict] = []
    total = 0
    for page in range(1, SEARCH_MAX_PAGES + 1):
        params = urlencode({"q": query, "per_page": SEARCH_PAGE_SIZE, "page": page})
        data = _gh_call(["api", f"search/issues?{params}"])
        if not isinstance(data, dict) or not isinstance(data.get("items"), list):
            raise LoopError(EXIT_EXTERNAL, "search/issues returned an unexpected shape")
        total = int(data.get("total_count", 0))
        items.extend(data["items"])
        if len(data["items"]) < SEARCH_PAGE_SIZE or len(items) >= total:
            break
    return items, total


# ---------------------------------------------------------------------------
# queue: parse, classify, rank
# ---------------------------------------------------------------------------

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


def _to_number(text: str) -> float | None:
    try:
        return float(text.replace(",", ""))
    except ValueError:
        return None


def _parse_fenced(body: str) -> ParsedFinding | None:
    match = _FENCE_RE.search(body)
    if not match:
        return None
    try:
        data = json.loads(match.group(1))
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict):
        return None
    raw_cost = data.get("cost")
    cost_source = raw_cost if isinstance(raw_cost, dict) else {}
    evidence = data.get("evidence")
    return ParsedFinding(
        friction_class=data["friction_class"]
        if isinstance(data.get("friction_class"), str)
        else "",
        metric=data["metric"] if isinstance(data.get("metric"), str) else "",
        failed_runs=data["failed_runs"] if _is_int(data.get("failed_runs")) else None,
        cost={k: float(cost_source[k]) for k in COST_KEYS if _is_number(cost_source.get(k))},
        evidence=[item for item in evidence if isinstance(item, str)]
        if isinstance(evidence, list)
        else [],
        suspected_root_cause=data["suspected_root_cause"]
        if isinstance(data.get("suspected_root_cause"), str)
        else "",
        source="fenced",
    )


def _parse_prose(body: str) -> ParsedFinding:
    found: dict[str, str] = {}
    for key, pattern in _PROSE_PATTERNS.items():
        match = pattern.search(body)
        if match:
            found[key] = match.group(1).strip()
    runs = _to_number(found["failed_runs"]) if "failed_runs" in found else None
    cost: dict[str, float] = {}
    for key in COST_KEYS:
        number = _to_number(found[key]) if key in found else None
        if number is not None:
            cost[key] = number
    return ParsedFinding(
        friction_class=found.get("friction_class", "").strip("* "),
        failed_runs=int(runs) if runs is not None else None,
        cost=cost,
        source="prose" if found else "none",
    )


def parse_finding(body: str | None) -> ParsedFinding:
    """Parse a friction finding. A valid fenced block wins; prose lines are the fallback."""
    text = body or ""
    return _parse_fenced(text) or _parse_prose(text)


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
    if any(config["attempt_marker"] in (body or "") for body in comment_bodies):
        return "attempted"
    if finding.failed_runs is None or not finding.cost:
        return "unparsed"
    if finding.failed_runs < config["min_failed_runs"]:
        return "below_threshold"
    return "ready"


def _queue_item(issue: Mapping[str, Any], finding: ParsedFinding, cost: float, status: str) -> dict:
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
    }


def rank_ready(items: list[dict]) -> list[dict]:
    """Sort by cost desc, then failed runs desc, then oldest issue first."""
    return sorted(
        items,
        key=lambda item: (-item["cost_agent_minutes"], -item["failed_runs"], item["created_at"]),
    )


def build_queue(
    issues: Sequence[Mapping[str, Any]],
    comments_by_issue: Mapping[int, Sequence[str]],
    config: Mapping[str, Any],
) -> dict[str, Any]:
    """Pure queue builder. ``issues`` are REST issue objects; PRs are skipped."""
    groups: dict[str, list[dict]] = {
        "ready": [],
        "below_threshold": [],
        "unparsed": [],
        "attempted": [],
    }
    for issue in issues:
        if "pull_request" in issue:
            continue
        finding = parse_finding(issue.get("body"))
        comments = comments_by_issue.get(issue.get("number"), ())
        status = classify_finding(finding, comments, config)
        cost = compute_cost_agent_minutes(finding.cost, config["cost_ranking"])
        groups[status].append(_queue_item(issue, finding, cost, status))
    groups["ready"] = rank_ready(groups["ready"])
    counts = {name: len(items) for name, items in groups.items()}
    counts["total"] = sum(counts.values())
    return {"label": config["issue_label"], "counts": counts, **groups}


def cmd_queue(args: argparse.Namespace) -> tuple[int, dict]:
    config = load_blueprint(args.blueprint)["config"]
    repo = resolve_repo_params()
    issues = [
        issue
        for issue in fetch_open_issues(repo.owner, repo.repo, config["issue_label"])
        if "pull_request" not in issue
    ]
    comments: dict[int, list[str]] = {}
    for issue in issues:
        if issue.get("comments", 0):
            fetched = fetch_comments(repo.owner, repo.repo, issue["number"])
            comments[issue["number"]] = [c.get("body") or "" for c in fetched]
    return EXIT_OK, build_queue(issues, comments, config)


# ---------------------------------------------------------------------------
# ledger
# ---------------------------------------------------------------------------


def parse_cycle_records(
    comments: Sequence[Mapping[str, Any]], marker: str
) -> tuple[list[dict], list[Any]]:
    """Extract CycleRecords from comments. Returns (records, ids of unreadable marker comments)."""
    pattern = re.compile(re.escape(marker) + r"\s*```json[ \t]*\r?\n(.*?)\r?\n[ \t]*```", re.DOTALL)
    records: list[dict] = []
    unreadable: list[Any] = []
    for comment in comments:
        body = comment.get("body") or ""
        if marker not in body:
            continue
        match = pattern.search(body)
        record = _load_json(match.group(1)) if match else None
        valid = (
            isinstance(record, dict)
            and _is_int(record.get("cycle"))
            and record.get("outcome") in CYCLE_OUTCOMES
        )
        if valid:
            records.append(record)
        else:
            unreadable.append(comment.get("id"))
    return records, unreadable


def _load_json(text: str) -> object:
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return None


def summarize_ledger(records: Sequence[Mapping[str, Any]], abort_after: int) -> dict[str, Any]:
    """Compute last cycle, the no-PR streak, and the abort flag.

    Walk newest first. ``no-op`` cycles are skipped. ``no-pr`` cycles count. The walk
    stops at the first ``pr`` and at an ``aborted`` record (an aborted record is not a
    worked cycle without a PR; it ends the streak and sets ``abort`` on its own).
    """
    ordered = sorted(enumerate(records), key=lambda pair: (pair[1]["cycle"], pair[0]), reverse=True)
    last_cycle = ordered[0][1]["cycle"] if ordered else 0
    worked = [record for _, record in ordered if record["outcome"] != "no-op"]
    streak = 0
    for record in worked:
        if record["outcome"] != "no-pr":
            break
        streak += 1
    newest_aborted = bool(worked) and worked[0]["outcome"] == "aborted"
    return {
        "last_cycle": last_cycle,
        "streak_without_pr": streak,
        "abort": streak >= abort_after or newest_aborted,
    }


def validate_cycle_record(record: object, types: Mapping[str, Any]) -> list[str]:
    spec = types.get("CycleRecord")
    if not isinstance(spec, dict):
        return ["blueprint types.CycleRecord is missing"]
    if not isinstance(record, dict):
        return ["record must be a JSON object"]
    errors = [f"field {key!r} is missing" for key in spec if key not in record]
    errors += [f"field {key!r} is not in types.CycleRecord" for key in record if key not in spec]
    for key, expr in spec.items():
        if key in record and not value_matches(record[key], str(expr), types):
            errors.append(f"field {key!r} does not match type {expr}")
    if _is_int(record.get("cycle")) and record["cycle"] < 1:
        errors.append("field 'cycle' must be at least 1")
    if isinstance(record.get("outcome"), str) and record["outcome"] not in CYCLE_OUTCOMES:
        errors.append(f"field 'outcome' must be one of {', '.join(CYCLE_OUTCOMES)}")
    return errors


def find_ledger_issue(owner: str, repo: str, config: Mapping[str, Any]) -> dict | None:
    endpoint = f"repos/{owner}/{repo}/issues?state=open&labels={quote(config['ledger_label'])}"
    for issue in gh_api_paginated(endpoint):
        if "pull_request" not in issue and issue.get("title") == config["ledger_issue_title"]:
            return issue
    return None


def _read_record_file(path: Path) -> object:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise LoopError(EXIT_CONFIG, f"cannot read record file {path}: {exc}") from exc
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise LoopError(EXIT_LOGIC, f"record file {path} is not valid JSON: {exc}") from exc


def render_cycle_comment(record: Mapping[str, Any], marker: str) -> str:
    return f"{marker}\n```json\n{json.dumps(record, indent=2)}\n```"


def _blueprint_display_path(path: Path) -> str:
    try:
        return path.resolve().relative_to(REPO_ROOT).as_posix()
    except ValueError:
        return str(path)


def _ensure_label(owner: str, repo: str, label: str) -> None:
    endpoint = f"repos/{owner}/{repo}/labels/{quote(label)}"
    try:
        result = _run_gh(["api", endpoint], timeout=GH_TIMEOUT_SECONDS)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise LoopError(EXIT_EXTERNAL, f"gh label lookup failed to run: {exc}") from exc
    if result.returncode == 0:
        return
    detail = (result.stderr or result.stdout).strip()
    if "404" not in detail and "not found" not in detail.lower():
        raise LoopError(_gh_failure_code(detail), f"label lookup failed: {detail}")
    _gh_call(
        [
            "api",
            f"repos/{owner}/{repo}/labels",
            "-X",
            "POST",
            "-f",
            f"name={label}",
            "-f",
            f"color={LEDGER_LABEL_COLOR}",
            "-f",
            "description=Factory improvement loop state",
        ]
    )


def _create_ledger_issue(owner: str, repo: str, config: Mapping[str, Any], blueprint: Path) -> dict:
    _ensure_label(owner, repo, config["ledger_label"])
    body = (
        "Durable state for the factory improvement loop. Each cycle posts one comment: the "
        "cycle marker, then a json block holding a CycleRecord. "
        f"Definition: `{_blueprint_display_path(blueprint)}`."
    )
    created = _gh_call(
        [
            "api",
            f"repos/{owner}/{repo}/issues",
            "-X",
            "POST",
            "-f",
            f"title={config['ledger_issue_title']}",
            "-f",
            f"body={body}",
            "-f",
            f"labels[]={config['ledger_label']}",
        ]
    )
    if not isinstance(created, dict) or "number" not in created:
        raise LoopError(EXIT_EXTERNAL, "issue creation returned an unexpected shape")
    return created


def _ledger_state(owner: str, repo: str, issue: dict | None, config: Mapping[str, Any]) -> dict:
    if issue is None:
        return {"exists": False, "last_cycle": 0, "streak_without_pr": 0, "abort": False}
    comments = fetch_comments(owner, repo, issue["number"])
    records, unreadable = parse_cycle_records(comments, config["cycle_marker"])
    state = summarize_ledger(records, config["abort_after_cycles_without_pr"])
    state.update(
        {
            "exists": True,
            "issue": issue["number"],
            "url": issue.get("html_url", ""),
            "cycles": len(records),
            "unreadable_cycle_comments": unreadable,
        }
    )
    return state


def _append_cycle(
    args: argparse.Namespace,
    record: dict,
    state: dict,
    issue: dict | None,
    bp: dict,
) -> dict[str, Any]:
    config = bp["config"]
    if record["cycle"] != state["last_cycle"] + 1:
        raise LoopError(
            EXIT_LOGIC,
            f"record cycle {record['cycle']} must be last_cycle + 1 ({state['last_cycle'] + 1})",
        )
    comment = render_cycle_comment(record, config["cycle_marker"])
    if args.dry_run:
        return {"dry_run": True, "would_create_issue": issue is None, "comment": comment}
    repo = resolve_repo_params()
    target = issue or _create_ledger_issue(repo.owner, repo.repo, config, args.blueprint)
    posted = create_issue_comment(repo.owner, repo.repo, target["number"], comment)
    return {
        "posted": True,
        "issue": target["number"],
        "created_issue": issue is None,
        "cycle": record["cycle"],
        "comment_url": posted.get("html_url", ""),
    }


def cmd_ledger(args: argparse.Namespace) -> tuple[int, dict]:
    if args.dry_run and not args.append:
        raise LoopError(EXIT_LOGIC, "--dry-run needs --append")
    bp = load_blueprint(args.blueprint)
    record = None
    if args.append:
        record = _read_record_file(Path(args.append))
        errors = validate_cycle_record(record, bp["types"])
        if errors:
            raise LoopError(EXIT_LOGIC, "cycle record is invalid", errors)
    repo = resolve_repo_params()
    issue = find_ledger_issue(repo.owner, repo.repo, bp["config"])
    state = _ledger_state(repo.owner, repo.repo, issue, bp["config"])
    if record is None:
        return EXIT_OK, state
    return EXIT_OK, _append_cycle(args, record, state, issue, bp)


# ---------------------------------------------------------------------------
# check-paths
# ---------------------------------------------------------------------------


def glob_to_regex(pattern: str) -> re.Pattern[str]:
    """Translate a protected-path glob. ``**/`` spans directories, ``dir/**`` covers the tree."""
    out: list[str] = []
    i = 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
        elif pattern.startswith("**", i):
            out.append(".*")
            i += 2
        elif pattern[i] == "*":
            out.append("[^/]*")
            i += 1
        elif pattern[i] == "?":
            out.append("[^/]")
            i += 1
        else:
            out.append(re.escape(pattern[i]))
            i += 1
    return re.compile("".join(out))


def match_protected(path: str, patterns: Sequence[str]) -> str | None:
    """Return the first pattern that covers ``path``, or None."""
    normalized = path[2:] if path.startswith("./") else path
    for pattern in patterns:
        if glob_to_regex(pattern).fullmatch(normalized):
            return pattern
    return None


def _git_lines(args: list[str], cwd: Path) -> list[str]:
    try:
        result = subprocess.run(
            ["git", *args],
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=GH_TIMEOUT_SECONDS,
            cwd=cwd,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise LoopError(EXIT_EXTERNAL, f"git {args[0]} failed to run: {exc}") from exc
    if result.returncode != 0:
        raise LoopError(EXIT_EXTERNAL, f"git {' '.join(args)} failed: {result.stderr.strip()}")
    return [line for line in result.stdout.split("\0") if line]


def changed_paths(base: str, cwd: Path) -> list[str]:
    """Committed (``base...HEAD``), uncommitted, and untracked paths, sorted and unique.

    ``--no-renames`` lists the old path of a rename, so moving a file out of a
    protected directory is still caught.
    """
    if base.startswith("-"):
        raise LoopError(EXIT_LOGIC, f"invalid base ref {base!r}")
    found: set[str] = set()
    found.update(_git_lines(["diff", "--name-only", "--no-renames", "-z", f"{base}...HEAD"], cwd))
    found.update(_git_lines(["diff", "--name-only", "--no-renames", "-z", "HEAD"], cwd))
    found.update(_git_lines(["ls-files", "--others", "--exclude-standard", "-z"], cwd))
    return sorted(found)


def cmd_check_paths(args: argparse.Namespace) -> tuple[int, dict]:
    config = load_blueprint(args.blueprint)["config"]
    patterns = config["protected_paths"]
    paths = changed_paths(args.base, REPO_ROOT)
    offending = [
        {"path": path, "pattern": pattern}
        for path in paths
        if (pattern := match_protected(path, patterns))
    ]
    payload = {"base": args.base, "checked": len(paths), "offending": offending}
    return (EXIT_LOGIC if offending else EXIT_OK), payload


# ---------------------------------------------------------------------------
# scoreboard
# ---------------------------------------------------------------------------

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
DEFAULT_NOT_MEASURED_REASON = "no measurement source is defined for this metric"
OPERATOR_SOURCE = "operator input"


def _not_measured(name: str, reason: str | None = None) -> dict[str, Any]:
    return {
        "value": None,
        "status": "NOT MEASURED",
        "reason": reason or NOT_MEASURED_REASONS.get(name, DEFAULT_NOT_MEASURED_REASON),
    }


def _share(numerator: int, denominator: int, source: str) -> dict[str, Any]:
    if denominator == 0:
        return _not_measured("", "no merged PRs in the window")
    return {
        "value": round(numerator / denominator, 4),
        "status": "MEASURED",
        "numerator": numerator,
        "denominator": denominator,
        "source": source,
    }


def is_factory_pr(pr: Mapping[str, Any]) -> bool:
    body = (pr.get("body") or "").lower()
    return any(marker in body for marker in FACTORY_BODY_MARKERS)


def is_revert_pr(pr: Mapping[str, Any]) -> bool:
    return (pr.get("title") or "").lstrip().lower().startswith("revert")


def _operator_metric(value: float | None, merged: int, build: Callable[[float], float]) -> dict:
    if merged == 0:
        return _not_measured("", "no merged PRs in the window")
    if value is None:
        return {}
    return {
        "value": round(build(value), 4),
        "status": "MEASURED",
        "source": OPERATOR_SOURCE,
    }


def _cost_metrics(merged: int, cost_usd: float | None, hours: float | None) -> dict[str, dict]:
    metrics: dict[str, dict] = {}
    if cost_usd is not None and merged:
        metrics["cost_per_merged_pr_usd"] = _operator_metric(cost_usd, merged, lambda c: c / merged)
        if cost_usd > 0:
            metrics["prs_per_1k_usd"] = _operator_metric(
                cost_usd, merged, lambda c: merged / c * 1000
            )
        else:
            metrics["prs_per_1k_usd"] = _not_measured("", "cost must be above zero")
    if hours is not None and merged:
        metrics["agent_hours_per_pr"] = _operator_metric(hours, merged, lambda h: h / merged)
    return metrics


def compute_scoreboard(
    prs: Sequence[Mapping[str, Any]],
    metric_names: Sequence[str],
    cost_usd: float | None = None,
    agent_hours: float | None = None,
) -> dict[str, dict]:
    """Build the metric block. Only measured values are reported; nothing is estimated."""
    merged = len(prs)
    measured: dict[str, dict] = {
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


def cmd_scoreboard(args: argparse.Namespace) -> tuple[int, dict]:
    config = load_blueprint(args.blueprint)["config"]
    days = args.days if args.days is not None else config["scoreboard_window_days"]
    for flag, value in (
        ("--days", days),
        ("--cost-usd", args.cost_usd),
        ("--agent-hours", args.agent_hours),
    ):
        if value is not None and value < 0:
            raise LoopError(EXIT_LOGIC, f"{flag} must not be negative")
    if days < 1:
        raise LoopError(EXIT_LOGIC, "--days must be at least 1")
    end = datetime.now(UTC).date()
    start = end - timedelta(days=days)
    repo = resolve_repo_params()
    prs, total = fetch_merged_prs(repo.owner, repo.repo, start)
    payload = {
        "window": {"start": start.isoformat(), "end": end.isoformat(), "days": days},
        "merged_prs": len(prs),
        "truncated": total > len(prs),
        "metrics": compute_scoreboard(
            prs, config["scoreboard_metrics"], args.cost_usd, args.agent_hours
        ),
    }
    return EXIT_OK, payload


def cmd_validate(args: argparse.Namespace) -> tuple[int, dict]:
    data, yaml_error = _read_yaml(args.blueprint)
    errors = [yaml_error] if yaml_error else validate_blueprint(data, args.blueprint.parent)
    if errors:
        return EXIT_LOGIC, {"valid": False, "errors": errors}
    return EXIT_OK, {"valid": True}


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Factory improvement loop helpers.")
    sub = parser.add_subparsers(dest="command", required=True)

    def add(name: str, handler: Callable, help_text: str) -> argparse.ArgumentParser:
        child = sub.add_parser(name, help=help_text)
        child.add_argument("--blueprint", type=Path, default=DEFAULT_BLUEPRINT)
        child.set_defaults(handler=handler)
        return child

    add("validate", cmd_validate, "Check the blueprint shape.")
    add("queue", cmd_queue, "Rank open friction issues.")
    ledger = add("ledger", cmd_ledger, "Read or append the cycle ledger.")
    ledger.add_argument("--append", metavar="FILE", help="CycleRecord JSON file to post.")
    ledger.add_argument("--dry-run", action="store_true", help="Print the comment, post nothing.")
    check = add("check-paths", cmd_check_paths, "Fail when a diff touches a protected path.")
    check.add_argument("--base", required=True, help="Base ref for the committed diff.")
    board = add("scoreboard", cmd_scoreboard, "Report loop metrics for a window.")
    board.add_argument("--days", type=int, default=None)
    board.add_argument("--cost-usd", type=float, default=None)
    board.add_argument("--agent-hours", type=float, default=None)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        code, payload = args.handler(args)
    except LoopError as exc:
        error: dict[str, Any] = {"error": exc.message}
        if exc.details:
            error["errors"] = exc.details
        _emit(error)
        print(exc.message, file=sys.stderr)
        return exc.code
    _emit(payload)
    return code


if __name__ == "__main__":
    sys.exit(main())
