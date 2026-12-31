"""The abort streak: counted cycles, plus claims that expired as a stall."""

from __future__ import annotations

import itertools
from datetime import timedelta
from operator import itemgetter
from typing import TYPE_CHECKING, NamedTuple

from scripts.factory.loop_shipped import is_blocked_only, is_live_check_only

if TYPE_CHECKING:
    from collections.abc import Sequence
    from datetime import datetime

    from scripts.factory.loop_core import CycleRecord, JsonObject
    from scripts.factory.loop_ledger import Claim, LedgerRead

CLAIM_WINDOW_FACTOR = 2
ERROR_OUTCOME = "error"
NO_PR_OUTCOMES = ("no-pr", ERROR_OUTCOME)
RECORD_ORDER = 1
ORPHAN_ORDER = 2


class Orphan(NamedTuple):
    """An expired claim that no cycle record answered."""

    claim: Claim
    after_cycle: int


def summarize_ledger(
    records: Sequence[CycleRecord],
    abort_after: int,
    orphans: Sequence[Orphan] = (),
) -> JsonObject:
    """Compute the last cycle, the no-PR streak, and the abort flag.

    Args:
        records: The trusted cycle records.
        abort_after: ``config.abort_after_cycles_without_pr``.
        orphans: The expired claims no record answered, from ``orphaned_claims``.

    Returns:
        ``last_cycle``, ``streak_without_pr``, and ``abort``. The walk goes newest first.
        ``no-pr`` and ``error`` cycles count, except a live-check-only cycle and a
        blocked-only cycle (a prerequisite was linked, verified when the record was
        appended), which are skipped. An
        ``error`` cycle produced no PR, so it counts like ``no-pr``. An orphaned claim
        counts as one ``error`` cycle, placed after the newest record that was posted
        before it. The walk stops at the first ``pr``, ``aborted``, or ``resumed``. A
        ``resumed`` record ends an abort: it is newer than the ``aborted`` record or the
        streak that set it.
        ``abort`` is true when the streak reaches ``abort_after`` or the newest cycle record
        is ``aborted``. An orphaned claim after an ``aborted`` record does not clear it.
        ``last_cycle`` comes from the records only.
    """
    ordered = sorted(
        [
            ((record["cycle"], RECORD_ORDER, index), record["outcome"], record)
            for index, record in enumerate(records)
        ]
        + [
            ((orphan.after_cycle, ORPHAN_ORDER, orphan.claim.position), ERROR_OUTCOME, None)
            for orphan in orphans
        ],
        key=itemgetter(0),
        reverse=True,
    )
    counted = [
        outcome
        for _, outcome, record in ordered
        if record is None or not (is_live_check_only(record) or is_blocked_only(record))
    ]
    streak = len(list(itertools.takewhile(lambda outcome: outcome in NO_PR_OUTCOMES, counted)))
    newest_record = next((outcome for _, outcome, record in ordered if record is not None), None)
    newest_aborted = newest_record == "aborted"
    return {
        "last_cycle": max((record["cycle"] for record in records), default=0),
        "streak_without_pr": streak,
        "abort": streak >= abort_after or newest_aborted,
    }


def _cycle_before(read: LedgerRead, position: int) -> int:
    return max(
        (
            record["cycle"]
            for record, posted in zip(read.records, read.record_positions, strict=False)
            if posted < position
        ),
        default=0,
    )


def _is_orphaned(read: LedgerRead, claim: Claim, window: timedelta, now: datetime) -> bool:
    """Say whether an expired claim has no record before its successor claim.

    A later claim is a successor only when it started a full window after this one, so
    two runs that raced for the same cycle share the one record that follows them.

    Returns:
        True when the claim expired and no record answered it.
    """
    if now - claim.started_at < window:
        return False
    successor = min(
        (
            other.position
            for other in read.claims
            if other.position > claim.position and other.started_at - claim.started_at >= window
        ),
        default=None,
    )
    return not any(
        claim.position < posted and (successor is None or posted < successor)
        for posted in read.record_positions
    )


def orphaned_claims(read: LedgerRead, now: datetime, cadence_minutes: int) -> list[Orphan]:
    """List the expired trusted claims that count as a stall: no cycle record answered them.

    Args:
        read: The ledger read.
        now: The current time.
        cadence_minutes: ``config.cadence_minutes``.

    Returns:
        The orphans, first posted first. A claim is orphaned when it is older than
        ``CLAIM_WINDOW_FACTOR * cadence_minutes`` and no record follows it before the
        next successor claim. A cycle that claims and then stalls leaves one. Claims
        posted within one window of the first claim of a group, with no record
        between them, raced for one cycle and count as one orphan. A claim in
        ``read.waited`` is left out: a loop PR waited for a ruling on a dispute from its window.
    """
    window = timedelta(minutes=CLAIM_WINDOW_FACTOR * cadence_minutes)
    unanswered = [
        Orphan(claim, _cycle_before(read, claim.position))
        for claim in sorted(read.claims, key=lambda item: item.position)
        if _is_orphaned(read, claim, window, now)
    ]
    return [
        orphan
        for orphan in _one_per_race(unanswered, window)
        if orphan.claim.position not in read.waited
    ]


def _one_per_race(orphans: Sequence[Orphan], window: timedelta) -> list[Orphan]:
    """Keep the first orphan of each group of claims that started within one window.

    Returns:
        One orphan per racing group, first posted first.
    """

    def pick(anchor: Orphan, orphan: Orphan) -> Orphan:
        raced = orphan.claim.started_at - anchor.claim.started_at < window
        return anchor if raced else orphan

    anchors = itertools.accumulate(orphans, pick)
    return [orphan for orphan, anchor in zip(orphans, anchors, strict=True) if orphan is anchor]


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


def append_conflicts(
    fresh: LedgerRead, cycle: int, claim_at: datetime | None, now: datetime, cadence_minutes: int
) -> list[str]:
    """Name what makes a record unsafe to post, from a ledger read just before the post.

    Args:
        fresh: The ledger read taken just before posting.
        cycle: The cycle number of the record.
        claim_at: The run's own claim time from ``claim``. None skips the claim check.
        now: The current time.
        cadence_minutes: ``config.cadence_minutes``.

    Returns:
        One message per conflict: a record for this cycle number already exists, or
        another run's claim owns the cycle. The owner is the first active claim after
        the newest record, the same rule ``claim`` uses to confirm. A later claim that
        lost the race does not block the owner. With no active claim, nothing blocks.
    """
    duplicate = [
        f"a record for cycle {cycle} already exists"
        for rec in fresh.records
        if rec["cycle"] == cycle
    ]
    owners = active_claims(fresh, now, cadence_minutes)[:1]
    other = [
        f"the claim from {claim.started_at.isoformat()} owns the cycle"
        for claim in owners
        if claim_at is not None and claim.started_at != claim_at
    ]
    return [*duplicate[:1], *other]


def orphan_summary(orphans: Sequence[Orphan]) -> JsonObject:
    """Describe the orphans for the ledger output.

    Returns:
        ``count`` and ``claimed_at`` (ISO UTC times, first posted first).
    """
    return {
        "count": len(orphans),
        "claimed_at": [orphan.claim.started_at.isoformat() for orphan in orphans],
    }
