"""The ``ledger`` and ``claim`` subcommands: durable loop state in one GitHub issue.

Only comments from an owner, member, or collaborator count: cycle records, claim
markers, and the ledger issue itself. A forged comment from anyone else is ignored.
A cycle with no ready finding and no pending live check writes no record.
"""

from __future__ import annotations

import itertools
import json
import re
from datetime import UTC, datetime, timedelta
from operator import itemgetter
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple, TypedDict, cast

from scripts.factory import loop_github as github
from scripts.factory.loop_config import load_blueprint, schema_for
from scripts.factory.loop_core import (
    EXIT_CONFIG,
    EXIT_EXTERNAL,
    EXIT_LOGIC,
    EXIT_OK,
    Json,
    JsonObject,
    LoopError,
    blueprint_repo_path,
    load_json_strict,
    schema_errors,
)
from scripts.factory.loop_shipped import is_live_check_only, merged_at_errors, pending_live_checks

if TYPE_CHECKING:
    import argparse
    from collections.abc import Mapping, Sequence

    from scripts.factory.loop_config import Config
    from scripts.factory.loop_core import Comment, CycleRecord, Issue
    from scripts.github_core.api import RepoInfo

CYCLE_OUTCOMES = ("pr", "no-pr", "aborted", "error")
ERROR_OUTCOME = "error"
CLAIM_MARKER = "<!-- factory-loop:claim -->"
CLAIM_WINDOW_FACTOR = 2
NO_POSITION = -1

_BLOCK = r"\s*```json[ \t]*\r?\n(.*?)\r?\n[ \t]*```"

RECORD_HEAD_SCHEMA: JsonObject = {
    "type": "object",
    "required": ["cycle", "outcome"],
    "properties": {"cycle": {"type": "integer"}, "outcome": {"enum": list(CYCLE_OUTCOMES)}},
}
CLAIM_SCHEMA: JsonObject = {
    "type": "object",
    "required": ["started_at"],
    "properties": {"started_at": {"type": "string"}},
}
RECORD_RULES: JsonObject = {
    "properties": {"cycle": {"minimum": 1}, "outcome": {"enum": list(CYCLE_OUTCOMES)}},
    "allOf": [
        {
            "if": {"properties": {"outcome": {"const": "pr"}}, "required": ["outcome"]},
            "then": {
                "required": ["prs", "shipped"],
                "properties": {"prs": {"minItems": 1}, "shipped": {"minItems": 1}},
            },
        },
        {
            "if": {
                "properties": {"outcome": {"enum": ["no-pr", "error"]}},
                "required": ["outcome"],
            },
            "then": {"properties": {"prs": {"maxItems": 0}}},
        },
    ],
}


class ClaimData(TypedDict):
    started_at: str


class Claim(NamedTuple):
    started_at: datetime
    position: int
    comment_id: int | None


class LedgerRead(NamedTuple):
    records: list[CycleRecord]
    last_record_position: int
    claims: list[Claim]
    unreadable: list[int | None]
    untrusted: list[int | None]


class LedgerView(NamedTuple):
    repo: RepoInfo
    issue: Issue | None
    read: LedgerRead
    state: JsonObject


def utc_now() -> datetime:
    return datetime.now(UTC)


def _body(comment: Comment) -> str:
    return comment.get("body") or ""


def _load_block(body: str, marker: str) -> Json:
    match = re.search(re.escape(marker) + _BLOCK, body, re.DOTALL)
    if match is None:
        return None
    try:
        return load_json_strict(match[1])
    except ValueError:
        return None


def parse_record(body: str, marker: str) -> CycleRecord | None:
    """Read the CycleRecord json block that follows ``marker``, or None when unreadable.

    Returns:
        The parsed record, or None.
    """
    data = _load_block(body, marker)
    return None if schema_errors(RECORD_HEAD_SCHEMA, data) else cast("CycleRecord", data)


def _parse_time(text: str) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    return parsed.astimezone(UTC) if parsed.tzinfo else None


def parse_claim(body: str, position: int, comment_id: int | None) -> Claim | None:
    """Read the claim json block, or None when it is missing, malformed, or has no timezone.

    Returns:
        The parsed claim, or None.
    """
    data = _load_block(body, CLAIM_MARKER)
    if schema_errors(CLAIM_SCHEMA, data):
        return None
    started = _parse_time(cast("ClaimData", data)["started_at"])
    return Claim(started, position, comment_id) if started else None


def read_ledger(comments: Sequence[Comment], cycle_marker: str) -> LedgerRead:
    """Read cycle records and claims from trusted comments. Others are listed, not used.

    Returns:
        The trusted records and claims, plus the ids that were skipped.
    """
    marked = [
        (position, comment)
        for position, comment in enumerate(comments)
        if cycle_marker in _body(comment) or CLAIM_MARKER in _body(comment)
    ]
    trusted = [(position, comment) for position, comment in marked if github.is_trusted(comment)]
    cycles = [
        (position, comment, parse_record(_body(comment), cycle_marker))
        for position, comment in trusted
        if cycle_marker in _body(comment)
    ]
    claims = [
        (comment, parse_claim(_body(comment), position, comment.get("id")))
        for position, comment in trusted
        if cycle_marker not in _body(comment)
    ]
    return LedgerRead(
        records=[record for _, _, record in cycles if record],
        last_record_position=max(
            (position for position, _, record in cycles if record), default=NO_POSITION
        ),
        claims=[claim for _, claim in claims if claim],
        unreadable=[
            *(comment.get("id") for _, comment, record in cycles if not record),
            *(comment.get("id") for comment, claim in claims if not claim),
        ],
        untrusted=[comment.get("id") for _, comment in marked if not github.is_trusted(comment)],
    )


def summarize_ledger(records: Sequence[CycleRecord], abort_after: int) -> JsonObject:
    """Compute the last cycle, the no-PR streak, and the abort flag.

    Args:
        records: The trusted cycle records.
        abort_after: ``config.abort_after_cycles_without_pr``.

    Returns:
        ``last_cycle``, ``streak_without_pr``, and ``abort``. The walk goes newest first.
        ``no-pr`` cycles count, except a live-check-only cycle, which is skipped; an
        ``error`` cycle (the ship step hit a usage or git failure) is skipped too. It stops
        at the first ``pr`` or ``aborted``. ``abort`` is
        true when the streak reaches ``abort_after`` or the newest record is ``aborted``.
    """
    ordered = [
        record
        for _, record in sorted(
            enumerate(records), key=lambda pair: (pair[1]["cycle"], pair[0]), reverse=True
        )
    ]
    counted = [
        record
        for record in ordered
        if record["outcome"] != ERROR_OUTCOME and not is_live_check_only(record)
    ]
    streak = len(list(itertools.takewhile(lambda record: record["outcome"] == "no-pr", counted)))
    newest_aborted = bool(ordered) and ordered[0]["outcome"] == "aborted"
    return {
        "last_cycle": ordered[0]["cycle"] if ordered else 0,
        "streak_without_pr": streak,
        "abort": streak >= abort_after or newest_aborted,
    }


def active_claims(read: LedgerRead, now: datetime, cadence_minutes: int) -> list[Claim]:
    """List the claims that hold the cycle, first posted first.

    Args:
        read: The ledger read.
        now: The current time.
        cadence_minutes: ``config.cadence_minutes``.

    Returns:
        The trusted claims posted after the newest cycle record (comment order, not
        clock time) and younger than ``CLAIM_WINDOW_FACTOR * cadence_minutes``. The
        first one owns the cycle.
    """
    window = timedelta(minutes=CLAIM_WINDOW_FACTOR * cadence_minutes)
    live = [
        claim
        for claim in read.claims
        if claim.position > read.last_record_position and now - claim.started_at < window
    ]
    return sorted(live, key=lambda claim: claim.position)


def claim_state(read: LedgerRead, now: datetime, cadence_minutes: int) -> JsonObject:
    """Report ``claimed_at`` and ``claim_active`` from the claim that owns the cycle.

    Args:
        read: The ledger read.
        now: The current time.
        cadence_minutes: ``config.cadence_minutes``.

    Returns:
        ``claimed_at`` (ISO UTC or None) and ``claim_active``. The owner is the first
        active claim. With none active, ``claimed_at`` is the newest claim seen.
    """
    if not read.claims:
        return {"claimed_at": None, "claim_active": False}
    active = active_claims(read, now, cadence_minutes)
    shown = active[0] if active else max(read.claims, key=lambda claim: claim.position)
    return {"claimed_at": shown.started_at.isoformat(), "claim_active": bool(active)}


def validate_cycle_record(record: Json, types: Mapping[str, Mapping[str, str]]) -> list[str]:
    """Check a record against ``types.CycleRecord`` plus the outcome rules.

    Args:
        record: The parsed record.
        types: The blueprint ``types`` section.

    Returns:
        The violations. Empty means valid. ``pr`` needs a non-empty ``prs``; ``no-pr``
        and ``error`` need an empty one; a ``shipped`` entry needs a ``merged_at`` with a
        timezone offset; ``cycle`` is at least 1; ``outcome`` is one of ``CYCLE_OUTCOMES``.
    """
    if "CycleRecord" not in types:
        return ["blueprint types.CycleRecord is missing"]
    schema: JsonObject = {"allOf": [schema_for("CycleRecord", types), RECORD_RULES]}
    return [*schema_errors(schema, record), *merged_at_errors(record)]


def find_ledger_issue(owner: str, repo: str, config: Config) -> Issue | None:
    """Find the open, trusted ledger issue.

    Args:
        owner: The repository owner.
        repo: The repository name.
        config: The blueprint config.

    Returns:
        The lowest-numbered open match, or None when there is none.

    Raises:
        LoopError: Exit 1 when only a closed ledger matches. A closed ledger is never
            treated as absent: that would reset the cycle count and the abort streak.
    """
    issues = github.fetch_issues(owner, repo, config["ledger_label"], "all")
    matches = [
        issue
        for issue in issues
        if "pull_request" not in issue
        and issue.get("title") == config["ledger_issue_title"]
        and github.is_trusted(issue)
    ]
    open_matches = sorted(
        (issue for issue in matches if issue.get("state") == "open"), key=itemgetter("number")
    )
    if matches and not open_matches:
        numbers = ", ".join(f"#{issue['number']}" for issue in matches)
        message = (
            f"the ledger issue {numbers} is closed. Reopen it; the loop will not start a new "
            "ledger because that would reset the cycle count and the abort streak."
        )
        raise LoopError(EXIT_LOGIC, message)
    return open_matches[0] if open_matches else None


def render_cycle_comment(record: CycleRecord, marker: str) -> str:
    return f"{marker}\n```json\n{json.dumps(record, indent=2)}\n```"


def render_claim_comment(started_at: datetime) -> str:
    payload = json.dumps({"started_at": started_at.astimezone(UTC).isoformat(timespec="seconds")})
    return f"{CLAIM_MARKER}\n```json\n{payload}\n```"


def open_ledger(config: Config, now: datetime) -> LedgerView:
    """Find and read the ledger.

    Args:
        config: The blueprint config.
        now: The current time, for the claim check.

    Returns:
        The repo, the issue (None when absent), the read, and the reported state.
    """
    repo = github.current_repo()
    issue = find_ledger_issue(repo.owner, repo.repo, config)
    if issue is None:
        absent: JsonObject = {"exists": False, "last_cycle": 0, "streak_without_pr": 0}
        absent.update({"abort": False, "claimed_at": None, "claim_active": False})
        absent["pending_live_checks"] = []
        return LedgerView(repo, None, LedgerRead([], NO_POSITION, [], [], []), absent)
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
            "pending_live_checks": cast("Json", pending_live_checks(read.records)),
            "unreadable_comments": list(read.unreadable),
            "untrusted_comments": list(read.untrusted),
        }
    )
    return LedgerView(repo, issue, read, state)


def _ensure_issue(view: LedgerView, config: Config, blueprint: Path) -> Issue:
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


def _read_record_file(path: Path) -> Json:
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise LoopError(EXIT_CONFIG, "cannot read the record file") from exc
    try:
        return load_json_strict(text)
    except ValueError as exc:
        raise LoopError(EXIT_LOGIC, "the record file is not valid JSON") from exc


def _post(view: LedgerView, config: Config, blueprint: Path, body: str) -> JsonObject:
    issue = _ensure_issue(view, config, blueprint)
    posted = github.post_comment(view.repo.owner, view.repo.repo, issue["number"], body)
    return {
        "issue": issue["number"],
        "created_issue": view.issue is None,
        "comment_url": posted.get("html_url", ""),
        "comment_id": posted.get("id"),
    }


def _append_cycle(
    args: argparse.Namespace, record: CycleRecord, view: LedgerView, config: Config
) -> JsonObject:
    expected = cast("int", view.state["last_cycle"]) + 1
    if record["cycle"] != expected:
        message = f"record cycle {record['cycle']} must be last_cycle + 1 ({expected})"
        raise LoopError(EXIT_LOGIC, message)
    comment = render_cycle_comment(record, config["cycle_marker"])
    if args.dry_run:
        return {"dry_run": True, "would_create_issue": view.issue is None, "comment": comment}
    after = summarize_ledger([*view.read.records, record], config["abort_after_cycles_without_pr"])
    posted = _post(view, config, args.blueprint, comment)
    return {"posted": True, "cycle": record["cycle"], **posted, "ledger": after}


def cmd_ledger(args: argparse.Namespace) -> tuple[int, JsonObject]:
    if args.dry_run and not args.append:
        raise LoopError(EXIT_CONFIG, "--dry-run needs --append")
    blueprint = load_blueprint(args.blueprint)
    config = blueprint["config"]
    if not args.append:
        return EXIT_OK, open_ledger(config, utc_now()).state
    loaded = _read_record_file(Path(args.append))
    errors = validate_cycle_record(loaded, blueprint["types"])
    if errors:
        raise LoopError(EXIT_LOGIC, "the cycle record is invalid", errors)
    view = open_ledger(config, utc_now())
    return EXIT_OK, _append_cycle(args, cast("CycleRecord", loaded), view, config)


def _confirm_claim(view: LedgerView, config: Config, now: datetime, posted: JsonObject) -> None:
    """Refetch the ledger and keep the claim only when this run's comment owns the cycle.

    Raises:
        LoopError: Exit 3 when GitHub returned no comment id, exit 1 when another
            run's claim came first.
    """
    if not posted["comment_id"]:
        raise LoopError(EXIT_EXTERNAL, "GitHub did not return the id of the claim comment")
    owner, repo = view.repo.owner, view.repo.repo
    comments = github.fetch_comments(owner, repo, cast("int", posted["issue"]))
    read = read_ledger(comments, config["cycle_marker"])
    first = active_claims(read, now, config["cadence_minutes"])[:1]
    if not first or first[0].comment_id != posted["comment_id"]:
        message = "another run claimed this cycle first; skip this cycle"
        raise LoopError(EXIT_LOGIC, message)


def _confirm_ledger_issue(view: LedgerView, config: Config, posted: JsonObject) -> None:
    """After a run created the ledger issue, check that its issue is the one runs will read.

    Two first runs can each create a ledger issue. ``find_ledger_issue`` reads the
    lowest-numbered open one, so the run whose issue is not that one lost the race.

    Raises:
        LoopError: Exit 1 when the ledger issue the runs will read is not this run's.
    """
    if not posted["created_issue"]:
        return
    owner, repo = view.repo.owner, view.repo.repo
    winner = find_ledger_issue(owner, repo, config)
    if not winner or winner["number"] != posted["issue"]:
        message = "another run created the ledger issue first; skip this cycle"
        raise LoopError(EXIT_LOGIC, message)


def cmd_claim(args: argparse.Namespace) -> tuple[int, JsonObject]:
    config = load_blueprint(args.blueprint)["config"]
    now = utc_now()
    view = open_ledger(config, now)
    if view.state["claim_active"]:
        message = f"a claim from {view.state['claimed_at']} is still active; skip this cycle"
        raise LoopError(EXIT_LOGIC, message)
    comment = render_claim_comment(now)
    if args.dry_run:
        return EXIT_OK, {
            "dry_run": True,
            "would_create_issue": view.issue is None,
            "comment": comment,
        }
    posted = _post(view, config, args.blueprint, comment)
    _confirm_ledger_issue(view, config, posted)
    _confirm_claim(view, config, now, posted)
    return EXIT_OK, {"claimed": True, "started_at": now.isoformat(timespec="seconds"), **posted}
