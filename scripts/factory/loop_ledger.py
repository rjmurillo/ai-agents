"""The ``ledger`` subcommand: durable loop state in one GitHub issue.

Only comments from an owner, member, or collaborator count: cycle records, claim
markers, and the ledger issue itself. A forged comment from anyone else is ignored.
A cycle with no ready finding and no pending live check writes no record.
"""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from operator import itemgetter
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple, TypedDict, cast

from scripts.factory import loop_github as github
from scripts.factory.loop_blockers import check_blocked
from scripts.factory.loop_config import load_blueprint, schema_for
from scripts.factory.loop_core import (
    EXIT_CONFIG,
    EXIT_LOGIC,
    EXIT_OK,
    Json,
    JsonObject,
    LoopError,
    blueprint_repo_path,
    load_json_strict,
    schema_errors,
)
from scripts.factory.loop_reconcile import reconcile_state
from scripts.factory.loop_shipped import entry_errors, merged_at_errors, pending_live_checks
from scripts.factory.loop_streak import (
    active_claims,
    append_conflicts,
    orphan_summary,
    orphaned_claims,
    summarize_ledger,
)

if TYPE_CHECKING:
    import argparse
    from collections.abc import Mapping, Sequence

    from scripts.factory.loop_config import Config
    from scripts.factory.loop_core import Comment, CycleRecord, Issue
    from scripts.github_core.api import RepoInfo

RESUMED_OUTCOME = "resumed"
CYCLE_OUTCOMES = ("pr", "no-pr", "aborted", "error", RESUMED_OUTCOME)
CLAIM_MARKER = "<!-- factory-loop:claim -->"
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
        {
            "if": {"properties": {"outcome": {"const": RESUMED_OUTCOME}}, "required": ["outcome"]},
            "then": {
                "properties": {
                    "prs": {"maxItems": 0},
                    "worked": {"maxItems": 0},
                    "shipped": {"maxItems": 0},
                    "live_checked": {"maxItems": 0},
                    "blocked": {"maxItems": 0},
                }
            },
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
    record_positions: tuple[int, ...] = ()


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
        return parsed.astimezone(UTC) if parsed.tzinfo else None
    except (ValueError, OverflowError):
        return None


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

    Two runs that race can both post a record for one cycle number. Only the first in
    comment order counts. The ids of the later ones go in ``unreadable``, so they stay
    visible. ``last_record_position`` covers only the kept records: a late duplicate
    can land after the next cycle's claim, and it must not cancel that claim.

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
    valid = [(position, comment, record) for position, comment, record in cycles if record]
    first_seen = {record["cycle"]: position for position, _, record in reversed(valid)}
    kept = [item for item in valid if first_seen[item[2]["cycle"]] == item[0]]
    later = [item for item in valid if first_seen[item[2]["cycle"]] != item[0]]
    return LedgerRead(
        records=[record for _, _, record in kept],
        last_record_position=max((position for position, _, _ in kept), default=NO_POSITION),
        claims=[claim for _, claim in claims if claim],
        unreadable=[
            *(comment.get("id") for _, comment, record in cycles if not record),
            *(comment.get("id") for comment, claim in claims if not claim),
            *(comment.get("id") for _, comment, _ in later),
        ],
        untrusted=[comment.get("id") for _, comment in marked if not github.is_trusted(comment)],
        record_positions=tuple(position for position, _, _ in kept),
    )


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
        and ``error`` need an empty one; ``resumed`` needs every list empty; a
        ``shipped`` entry needs a ``merged_at`` with a timezone offset; ``cycle`` is at
        least 1; ``outcome`` is one of ``CYCLE_OUTCOMES``.
    """
    if "CycleRecord" not in types:
        return ["blueprint types.CycleRecord is missing"]
    schema: JsonObject = {"allOf": [schema_for("CycleRecord", types), RECORD_RULES]}
    return [*schema_errors(schema, record), *entry_errors(record), *merged_at_errors(record)]


def find_ledger_issue(owner: str, repo: str, config: Config) -> Issue | None:
    """Find the trusted ledger issue: the lowest-numbered match, open or closed.

    Args:
        owner: The repository owner.
        repo: The repository name.
        config: The blueprint config.

    Returns:
        The lowest-numbered trusted match, or None when there is none.

    Raises:
        LoopError: Exit 1 when that lowest-numbered match is closed, even when a
            higher-numbered open duplicate exists. The oldest ledger holds the cycle
            count and the abort streak, so a closed one is never treated as absent and
            never replaced by a newer duplicate.
    """
    issues = github.fetch_issues(owner, repo, config["ledger_label"], "all")
    matches = [
        issue
        for issue in issues
        if "pull_request" not in issue
        and issue.get("title") == config["ledger_issue_title"]
        and github.is_trusted(issue)
    ]
    ordered = sorted(matches, key=itemgetter("number"))
    if ordered and ordered[0].get("state") != "open":
        message = (
            f"the ledger issue #{ordered[0]['number']} is closed. Reopen it; the loop will not "
            "start a new ledger or use a newer one because that would reset the cycle count "
            "and the abort streak."
        )
        raise LoopError(EXIT_LOGIC, message)
    return ordered[0] if ordered else None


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
        absent["orphaned_claims"] = orphan_summary([])
        return LedgerView(repo, None, LedgerRead([], NO_POSITION, [], [], []), absent)
    comments = github.fetch_comments(repo.owner, repo.repo, issue["number"])
    read = read_ledger(comments, config["cycle_marker"])
    orphans = orphaned_claims(read, now, config["cadence_minutes"])
    state = summarize_ledger(read.records, config["abort_after_cycles_without_pr"], orphans)
    state["orphaned_claims"] = orphan_summary(orphans)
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


def post_to_ledger(view: LedgerView, config: Config, blueprint: Path, body: str) -> JsonObject:
    issue = _ensure_issue(view, config, blueprint)
    posted = github.post_comment(view.repo.owner, view.repo.repo, issue["number"], body)
    return {
        "issue": issue["number"],
        "created_issue": view.issue is None,
        "comment_url": posted.get("html_url", ""),
        "comment_id": posted.get("id"),
    }


def _ledger_after(read: LedgerRead, record: CycleRecord, config: Config) -> JsonObject:
    """Summarize the ledger as it will read once ``record`` is posted.

    Returns:
        The summary. The new record answers the claims before it, so they are not orphans.
    """
    position = max(
        [read.last_record_position, *(claim.position for claim in read.claims)], default=NO_POSITION
    )
    appended = read._replace(
        records=[*read.records, record],
        last_record_position=position + 1,
        record_positions=(*read.record_positions, position + 1),
    )
    orphans = orphaned_claims(appended, utc_now(), config["cadence_minutes"])
    return summarize_ledger(appended.records, config["abort_after_cycles_without_pr"], orphans)


def _check_ownership(
    view: LedgerView, record: CycleRecord, claim_at: datetime | None, config: Config
) -> None:
    """Read the ledger again and refuse a record that another run has overtaken.

    Raises:
        LoopError: Exit 1 when a record for this cycle exists or another run's
            claim owns the cycle (the first active claim, as ``claim`` confirms it).
    """
    if view.issue is None:
        return
    comments = github.fetch_comments(view.repo.owner, view.repo.repo, view.issue["number"])
    fresh = read_ledger(comments, config["cycle_marker"])
    conflicts = append_conflicts(
        fresh, record["cycle"], claim_at, utc_now(), config["cadence_minutes"]
    )
    if conflicts:
        raise LoopError(EXIT_LOGIC, "another run owns this cycle; do not post", conflicts)


def _check_resume(view: LedgerView, config: Config) -> None:
    """Refuse a resumed record unless the ledger read, as ``ledger`` reports it, aborts.

    Raises:
        LoopError: Exit 1 when the abort is false or deferred by an unrecorded merge.
            A recorded merge resets the streak, so the loop records it, not a resume.
    """
    repo, records = view.repo, view.read.records
    merges = reconcile_state(repo.owner, repo.repo, config["ledger_label"], records, utc_now())
    if not _defer_abort(view.state, merges)["abort"]:
        message = (
            "a resumed record needs a ledger that reports abort true "
            "(an unrecorded merge defers the abort: record the merge instead)"
        )
        raise LoopError(EXIT_LOGIC, message)


def _append_cycle(
    args: argparse.Namespace,
    record: CycleRecord,
    view: LedgerView,
    config: Config,
    claim_at: datetime | None,
) -> JsonObject:
    expected = cast("int", view.state["last_cycle"]) + 1
    if record["cycle"] != expected:
        message = f"record cycle {record['cycle']} must be last_cycle + 1 ({expected})"
        raise LoopError(EXIT_LOGIC, message)
    if record["outcome"] == RESUMED_OUTCOME:
        _check_resume(view, config)
    comment = render_cycle_comment(record, config["cycle_marker"])
    check_blocked(view.repo, record)
    if args.dry_run:
        return {"dry_run": True, "would_create_issue": view.issue is None, "comment": comment}
    _check_ownership(view, record, claim_at, config)
    after = _ledger_after(view.read, record, config)
    posted = post_to_ledger(view, config, args.blueprint, comment)
    return {"posted": True, "cycle": record["cycle"], **posted, "ledger": after}


def _claim_time(args: argparse.Namespace) -> datetime | None:
    """Read ``--claim-at``.

    Returns:
        The run's claim time, or None when the flag is absent.

    Raises:
        LoopError: Exit 2 when the flag is used without ``--append`` or is not a time
            with a timezone offset.
    """
    if not args.claim_at:
        return None
    claimed = _parse_time(args.claim_at) if args.append else None
    if claimed is None:
        message = "--claim-at needs --append and an ISO time with a timezone offset"
        raise LoopError(EXIT_CONFIG, message)
    return claimed


def _defer_abort(state: JsonObject, merges: JsonObject) -> JsonObject:
    """Hold the abort back while a merged PR waits to be recorded.

    A merged PR that cleared the gate resets the streak once a record lists it, so
    the streak read before that record is stale.

    Returns:
        The state, with ``abort`` false and ``abort_deferred`` set when it applies.
    """
    if not (state.get("abort") and merges.get("unrecorded_merges")):
        return state
    return {**state, "abort": False, "abort_deferred": "unrecorded_merges"}


def cmd_ledger(args: argparse.Namespace) -> tuple[int, JsonObject]:
    if args.dry_run and not args.append:
        raise LoopError(EXIT_CONFIG, "--dry-run needs --append")
    claim_at = _claim_time(args)
    blueprint = load_blueprint(args.blueprint)
    config = blueprint["config"]
    if not args.append:
        now = utc_now()
        view = open_ledger(config, now)
        merges = reconcile_state(
            view.repo.owner, view.repo.repo, config["ledger_label"], view.read.records, now
        )
        return EXIT_OK, {**_defer_abort(view.state, merges), **merges}
    loaded = _read_record_file(Path(args.append))
    errors = validate_cycle_record(loaded, blueprint["types"])
    if errors:
        raise LoopError(EXIT_LOGIC, "the cycle record is invalid", errors)
    view = open_ledger(config, utc_now())
    return EXIT_OK, _append_cycle(args, cast("CycleRecord", loaded), view, config, claim_at)
