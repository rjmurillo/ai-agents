"""The ``ledger`` and ``claim`` subcommands: durable loop state in one GitHub issue.

Only comments from an owner, member, or collaborator count: cycle records, claim
markers, and the ledger issue itself. A forged comment from anyone else is ignored.
"""

from __future__ import annotations

import argparse
import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from scripts.factory import loop_github as github
from scripts.factory.loop_config import load_blueprint, value_matches
from scripts.factory.loop_core import (
    EXIT_CONFIG,
    EXIT_LOGIC,
    EXIT_OK,
    JsonObject,
    LoopError,
    blueprint_repo_path,
    is_int,
    load_json_strict,
)
from scripts.github_core.api import RepoInfo

CYCLE_OUTCOMES = ("pr", "no-pr", "aborted")
CLAIM_MARKER = "<!-- factory-loop:claim -->"
CLAIM_WINDOW_FACTOR = 2

_BLOCK = r"\s*```json[ \t]*\r?\n(.*?)\r?\n[ \t]*```"


def utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass
class Claim:
    started_at: datetime
    position: int


@dataclass
class LedgerRead:
    """Everything the ledger comments say, in comment order."""

    records: list[JsonObject] = field(default_factory=list)
    claims: list[Claim] = field(default_factory=list)
    unreadable: list[object] = field(default_factory=list)
    untrusted: list[object] = field(default_factory=list)
    last_record_position: int = -1


def _load_block(body: str, marker: str) -> object:
    match = re.search(re.escape(marker) + _BLOCK, body, re.DOTALL)
    if not match:
        return None
    try:
        return load_json_strict(match.group(1))
    except ValueError:
        return None


def _valid_record(record: object) -> bool:
    return (
        isinstance(record, dict)
        and is_int(record.get("cycle"))
        and record.get("outcome") in CYCLE_OUTCOMES
    )


def _parse_claim(data: object, position: int) -> Claim | None:
    if not isinstance(data, dict) or not isinstance(data.get("started_at"), str):
        return None
    try:
        started = datetime.fromisoformat(data["started_at"])
    except ValueError:
        return None
    if started.tzinfo is None:
        return None
    return Claim(started.astimezone(UTC), position)


def read_ledger(comments: Sequence[Mapping[str, Any]], cycle_marker: str) -> LedgerRead:
    """Read cycle records and claims from trusted comments. Others are reported, not used."""
    result = LedgerRead()
    for position, comment in enumerate(comments):
        body = comment.get("body") or ""
        is_cycle = cycle_marker in body
        is_claim = CLAIM_MARKER in body
        if not (is_cycle or is_claim):
            continue
        if not github.is_trusted(comment):
            result.untrusted.append(comment.get("id"))
        elif is_cycle:
            record = _load_block(body, cycle_marker)
            if _valid_record(record) and isinstance(record, dict):
                result.records.append(record)
                result.last_record_position = position
            else:
                result.unreadable.append(comment.get("id"))
        else:
            claim = _parse_claim(_load_block(body, CLAIM_MARKER), position)
            if claim is None:
                result.unreadable.append(comment.get("id"))
            else:
                result.claims.append(claim)
    return result


def summarize_ledger(records: Sequence[Mapping[str, Any]], abort_after: int) -> JsonObject:
    """Compute last cycle, the no-PR streak, and the abort flag.

    Walk newest first. ``no-pr`` cycles count. The walk stops at the first ``pr`` and
    at an ``aborted`` record. ``abort`` is true when the streak reaches ``abort_after``
    or the newest record is ``aborted``. A cycle with no ready finding writes no record.
    """
    ordered = [r for _, r in sorted(enumerate(records), key=lambda p: (p[1]["cycle"], p[0]))]
    ordered.reverse()
    streak = 0
    for record in ordered:
        if record["outcome"] != "no-pr":
            break
        streak += 1
    newest_aborted = bool(ordered) and ordered[0]["outcome"] == "aborted"
    return {
        "last_cycle": ordered[0]["cycle"] if ordered else 0,
        "streak_without_pr": streak,
        "abort": streak >= abort_after or newest_aborted,
    }


def claim_state(read: LedgerRead, now: datetime, cadence_minutes: int) -> JsonObject:
    """``claimed_at`` and ``claim_active`` from the newest trusted claim.

    A claim is active when it was posted after the newest cycle record (comment order,
    not clock time) and is younger than ``CLAIM_WINDOW_FACTOR * cadence_minutes``.
    """
    if not read.claims:
        return {"claimed_at": None, "claim_active": False}
    newest = max(read.claims, key=lambda claim: claim.position)
    window = timedelta(minutes=CLAIM_WINDOW_FACTOR * cadence_minutes)
    active = newest.position > read.last_record_position and now - newest.started_at < window
    return {"claimed_at": newest.started_at.isoformat(), "claim_active": active}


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
    return errors + _check_record_rules(record)


def _check_record_rules(record: Mapping[str, Any]) -> list[str]:
    errors: list[str] = []
    cycle = record.get("cycle")
    if isinstance(cycle, int) and not isinstance(cycle, bool) and cycle < 1:
        errors.append("field 'cycle' must be at least 1")
    outcome = record.get("outcome")
    if isinstance(outcome, str) and outcome not in CYCLE_OUTCOMES:
        errors.append(f"field 'outcome' must be one of {', '.join(CYCLE_OUTCOMES)}")
    prs = record.get("prs")
    if isinstance(prs, list) and outcome == "pr" and not prs:
        errors.append("outcome 'pr' needs a non-empty 'prs'")
    if isinstance(prs, list) and outcome == "no-pr" and prs:
        errors.append("outcome 'no-pr' needs an empty 'prs'")
    return errors


def find_ledger_issue(owner: str, repo: str, config: Mapping[str, Any]) -> JsonObject | None:
    """The open, trusted ledger issue, or None. A closed ledger raises exit 1.

    A closed match is never treated as absent: that would silently reset the cycle
    count and the abort streak.
    """
    issues = github.fetch_issues(owner, repo, config["ledger_label"], "all")
    matches = [
        issue
        for issue in issues
        if "pull_request" not in issue
        and issue.get("title") == config["ledger_issue_title"]
        and github.is_trusted(issue)
    ]
    open_matches = sorted((i for i in matches if i.get("state") == "open"), key=_number)
    if open_matches:
        return open_matches[0]
    if matches:
        numbers = ", ".join(f"#{_number(i)}" for i in matches)
        raise LoopError(
            EXIT_LOGIC,
            f"the ledger issue {numbers} is closed. Reopen it; the loop will not start a new "
            "ledger because that would reset the cycle count and the abort streak.",
        )
    return None


def _number(issue: Mapping[str, Any]) -> int:
    number = issue.get("number")
    return number if isinstance(number, int) else 0


def render_cycle_comment(record: Mapping[str, Any], marker: str) -> str:
    return f"{marker}\n```json\n{json.dumps(record, indent=2)}\n```"


def render_claim_comment(started_at: datetime) -> str:
    payload = json.dumps({"started_at": started_at.astimezone(UTC).isoformat(timespec="seconds")})
    return f"{CLAIM_MARKER}\n```json\n{payload}\n```"


@dataclass
class LedgerView:
    repo: RepoInfo
    issue: JsonObject | None
    read: LedgerRead
    state: JsonObject


def open_ledger(config: Mapping[str, Any], now: datetime) -> LedgerView:
    repo = github.resolve_repo_params()
    issue = find_ledger_issue(repo.owner, repo.repo, config)
    if issue is None:
        empty: JsonObject = {"exists": False, "last_cycle": 0, "streak_without_pr": 0}
        empty.update({"abort": False, "claimed_at": None, "claim_active": False})
        return LedgerView(repo, None, LedgerRead(), empty)
    comments = github.fetch_comments(repo.owner, repo.repo, issue["number"])
    read = read_ledger(comments, config["cycle_marker"])
    state = summarize_ledger(read.records, config["abort_after_cycles_without_pr"])
    state.update(claim_state(read, now, config["cadence_minutes"]))
    state.update(
        {
            "exists": True,
            "issue": issue["number"],
            "url": issue.get("html_url", ""),
            "cycles": len(read.records),
            "unreadable_comments": read.unreadable,
            "untrusted_comments": read.untrusted,
        }
    )
    return LedgerView(repo, issue, read, state)


def _ensure_issue(view: LedgerView, config: Mapping[str, Any], blueprint: Path) -> JsonObject:
    if view.issue is not None:
        return view.issue
    owner, repo = view.repo.owner, view.repo.repo
    github.ensure_label(owner, repo, config["ledger_label"])
    body = (
        "Durable state for the factory improvement loop. Each cycle posts one comment: the "
        "cycle marker, then a json block holding a CycleRecord. A claim comment marks a "
        f"running cycle. Definition: `{blueprint_repo_path(blueprint)}`."
    )
    return github.create_issue(
        owner, repo, config["ledger_issue_title"], body, config["ledger_label"]
    )


def _read_record_file(path: Path) -> object:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise LoopError(EXIT_CONFIG, f"cannot read record file {path}: {exc}") from exc
    try:
        return load_json_strict(text)
    except ValueError as exc:
        raise LoopError(EXIT_LOGIC, f"record file {path} is not valid JSON: {exc}") from exc


def _post(view: LedgerView, config: Mapping[str, Any], blueprint: Path, body: str) -> JsonObject:
    issue = _ensure_issue(view, config, blueprint)
    posted = github.create_issue_comment(view.repo.owner, view.repo.repo, issue["number"], body)
    return {
        "issue": issue["number"],
        "created_issue": view.issue is None,
        "comment_url": posted.get("html_url", ""),
    }


def _append_cycle(
    args: argparse.Namespace, record: JsonObject, view: LedgerView, config: Mapping[str, Any]
) -> JsonObject:
    expected = view.state["last_cycle"] + 1
    if record["cycle"] != expected:
        raise LoopError(
            EXIT_LOGIC, f"record cycle {record['cycle']} must be last_cycle + 1 ({expected})"
        )
    comment = render_cycle_comment(record, config["cycle_marker"])
    if args.dry_run:
        return {"dry_run": True, "would_create_issue": view.issue is None, "comment": comment}
    after = summarize_ledger([*view.read.records, record], config["abort_after_cycles_without_pr"])
    posted = _post(view, config, args.blueprint, comment)
    return {"posted": True, "cycle": record["cycle"], **posted, "ledger": after}


def cmd_ledger(args: argparse.Namespace) -> tuple[int, JsonObject]:
    if args.dry_run and not args.append:
        raise LoopError(EXIT_LOGIC, "--dry-run needs --append")
    bp = load_blueprint(args.blueprint)
    record: JsonObject | None = None
    if args.append:
        loaded = _read_record_file(Path(args.append))
        errors = validate_cycle_record(loaded, bp["types"])
        if errors or not isinstance(loaded, dict):
            raise LoopError(EXIT_LOGIC, "cycle record is invalid", errors)
        record = loaded
    view = open_ledger(bp["config"], utc_now())
    if record is None:
        return EXIT_OK, view.state
    return EXIT_OK, _append_cycle(args, record, view, bp["config"])


def cmd_claim(args: argparse.Namespace) -> tuple[int, JsonObject]:
    """Post a claim comment so an overlapping run can see this cycle is in progress."""
    config = load_blueprint(args.blueprint)["config"]
    now = utc_now()
    view = open_ledger(config, now)
    if view.state["claim_active"]:
        raise LoopError(
            EXIT_LOGIC, f"a claim from {view.state['claimed_at']} is still active; skip this cycle"
        )
    comment = render_claim_comment(now)
    if args.dry_run:
        return EXIT_OK, {
            "dry_run": True,
            "would_create_issue": view.issue is None,
            "comment": comment,
        }
    posted = _post(view, config, args.blueprint, comment)
    return EXIT_OK, {"claimed": True, "started_at": now.isoformat(timespec="seconds"), **posted}
