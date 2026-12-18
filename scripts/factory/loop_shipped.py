"""Shipped findings and their pending live checks, read from the cycle records.

A cycle ends at ship. Each merged fix is listed in the record's ``shipped`` list. A
later cycle measures it and lists the result in ``live_checked``. An entry stays
pending until a later record lists the same ``(friction_key, pr)`` pair.
"""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, NamedTuple, TypedDict, cast

from scripts.factory.loop_core import Json, JsonObject, schema_errors

if TYPE_CHECKING:
    from collections.abc import Collection, Sequence

    from scripts.factory.loop_core import CycleRecord

SHIPPED_SCHEMA: JsonObject = {
    "type": "object",
    "required": ["issue", "friction_key", "pr", "pre_count", "merged_at"],
    "properties": {
        "issue": {"type": "integer"},
        "friction_key": {"type": "string"},
        "pr": {"type": "string", "minLength": 1},
        "pre_count": {"type": "integer", "minimum": 0},
        "merged_at": {"type": "string", "minLength": 1},
    },
}
LIVE_CHECKED_SCHEMA: JsonObject = {
    "type": "object",
    "required": ["friction_key", "pr", "post_count", "moved"],
    "properties": {
        "friction_key": {"type": "string"},
        "pr": {"type": "string", "minLength": 1},
        "post_count": {"type": "integer", "minimum": 0},
        "moved": {"type": "boolean"},
    },
}


class ShippedEntry(TypedDict):
    """A merged fix. ``friction_key`` is empty for a finding that had no judge key."""

    issue: int
    friction_key: str
    pr: str
    pre_count: int
    merged_at: str


class ShippedState(NamedTuple):
    entries: list[ShippedEntry]
    pending: list[ShippedEntry]


class LiveCheckedEntry(TypedDict):
    friction_key: str
    pr: str
    post_count: int
    moved: bool


def _ordered(records: Sequence[CycleRecord]) -> list[CycleRecord]:
    return [
        record
        for _, record in sorted(enumerate(records), key=lambda pair: (pair[1]["cycle"], pair[0]))
    ]


def _list_items(value: Json | list[JsonObject]) -> list[Json]:
    """Return the value when it is a list, else nothing. A hand-edited record may hold anything.

    Returns:
        The list items, or an empty list.
    """
    return list(value) if isinstance(value, list) else []


def shipped_entries(record: CycleRecord) -> list[ShippedEntry]:
    """Return the well-formed ``shipped`` entries of a record. Malformed ones are dropped.

    Returns:
        The entries in the record's order.
    """
    return [
        cast("ShippedEntry", item)
        for item in _list_items(record.get("shipped"))
        if not schema_errors(SHIPPED_SCHEMA, item)
    ]


def live_checked_entries(record: CycleRecord) -> list[LiveCheckedEntry]:
    """Return the well-formed ``live_checked`` entries of a record.

    Returns:
        The entries in the record's order.
    """
    return [
        cast("LiveCheckedEntry", item)
        for item in _list_items(record.get("live_checked"))
        if not schema_errors(LIVE_CHECKED_SCHEMA, item)
    ]


def pending_live_checks(records: Sequence[CycleRecord]) -> list[ShippedEntry]:
    """List the shipped entries that no later record has live-checked.

    Args:
        records: The trusted cycle records.

    Returns:
        Entries oldest first. An entry is pending when its ``(friction_key, pr)`` pair is
        absent from the ``live_checked`` list of every later record (by cycle number,
        then ledger order).
    """
    ordered = _ordered(records)
    pending: list[ShippedEntry] = []
    for index, record in enumerate(ordered):
        done = {
            (entry["friction_key"], entry["pr"])
            for later in ordered[index + 1 :]
            for entry in live_checked_entries(later)
        }
        pending.extend(
            entry
            for entry in shipped_entries(record)
            if (entry["friction_key"], entry["pr"]) not in done
        )
    return pending


def shipped_state(records: Sequence[CycleRecord]) -> ShippedState:
    """Collect every shipped entry and the ones still waiting for a live check.

    Returns:
        All entries, pending or checked, and the pending ones.
    """
    entries = [entry for record in _ordered(records) for entry in shipped_entries(record)]
    return ShippedState(entries, pending_live_checks(records))


def aware_time(text: str) -> datetime | None:
    """Parse an ISO 8601 time that carries an offset, like ``loop_ledger`` does.

    Returns:
        The time, or None when it is unreadable or naive.
    """
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    return parsed if parsed.tzinfo else None


def _before(created_at: str, merged_at: str) -> bool:
    created, merged = aware_time(created_at), aware_time(merged_at)
    return bool(created and merged and created < merged)


def _naive_merged_at(entry: Json) -> bool:
    merged = entry.get("merged_at") if isinstance(entry, dict) else None
    return isinstance(merged, str) and aware_time(merged) is None


def merged_at_errors(record: Json) -> list[str]:
    """Name each shipped entry whose ``merged_at`` has no timezone offset.

    A naive time cannot be compared with a GitHub ``created_at``, so the ledger
    refuses it at append time.

    Args:
        record: The parsed cycle record.

    Returns:
        One message per bad entry. Empty when the record has none.
    """
    shipped = record.get("shipped") if isinstance(record, dict) else None
    entries = shipped if isinstance(shipped, list) else []
    return [
        f"shipped.{index}.merged_at needs a timezone offset"
        for index, entry in enumerate(entries)
        if _naive_merged_at(entry)
    ]


def entry_errors(record: Json) -> list[str]:
    """Check each ``shipped`` and ``live_checked`` entry against the schemas the reader uses.

    ``shipped_entries`` and ``live_checked_entries`` drop an entry that fails these
    schemas, so an entry the writer let through would vanish and its fix would never be
    live-checked. The ledger refuses it at append time instead.

    Args:
        record: The parsed cycle record.

    Returns:
        One ``<list>.<index>: <message>`` line per violation. Empty when the record has none.
    """
    checks = (("shipped", SHIPPED_SCHEMA), ("live_checked", LIVE_CHECKED_SCHEMA))
    return [
        f"{name}.{index}: {message}"
        for name, schema in checks
        for index, entry in enumerate(
            _list_items(record.get(name) if isinstance(record, dict) else None)
        )
        for message in schema_errors(schema, entry)
    ]


def is_shipped(state: ShippedState, number: int, key: str, created_at: str) -> bool:
    """Say whether an issue is the one a shipped fix addressed.

    An issue matches by number: a finding without a friction key ships under its own
    number. A keyed issue also matches a pending entry with the same key when the issue
    was created before the merge. A newer issue for the key, after a completed live
    check, is new evidence and does not match.

    Args:
        state: The shipped entries from the ledger.
        number: The issue number.
        key: The issue's friction key, empty when it has none.
        created_at: The issue creation time, ISO 8601.

    Returns:
        True when the issue counts as shipped.
    """
    by_number = any(entry["issue"] == number for entry in state.entries)
    by_key = bool(key) and any(
        entry["friction_key"] == key and _before(created_at, entry["merged_at"])
        for entry in state.pending
    )
    return by_number or by_key


def is_live_check_only(record: CycleRecord) -> bool:
    """Say whether a ``no-pr`` record worked no finding and only measured shipped ones.

    Such a cycle is no failed attempt, so it must not count toward the abort streak.

    Returns:
        True for a ``no-pr`` record with no worked issue and a non-empty ``live_checked``.
    """
    return (
        record["outcome"] == "no-pr"
        and not record.get("worked")
        and bool(live_checked_entries(record))
    )


def is_blocked_only(record: CycleRecord, open_blocked: Collection[int] = ()) -> bool:
    """Say whether a ``no-pr`` record only found a blocker and worked no finding.

    The cycle filed or reused a prerequisite and linked it with a blocked-by dependency.
    That is a missing prerequisite, no failed attempt, so it must not count toward the
    abort streak. It holds only while every listed finding still has an open blocker.

    Args:
        record: The cycle record.
        open_blocked: The findings that GitHub reports with an open blocked-by now. The
            default is empty, so a record counts toward the streak unless the caller
            proves every blocker is still open.

    Returns:
        True for a ``no-pr`` record with no worked issue and a non-empty ``blocked`` list
        whose findings all have an open blocker.
    """
    blocked = record.get("blocked") or []
    return (
        record["outcome"] == "no-pr"
        and not record.get("worked")
        and bool(blocked)
        and all(number in open_blocked for number in blocked)
    )
