"""Shipped findings and their pending live checks, read from the cycle records.

A cycle ends at ship. Each merged fix is listed in the record's ``shipped`` list. A
later cycle measures it and lists the result in ``live_checked``. An entry stays
pending until a later record lists the same ``(friction_key, pr)`` pair.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, TypedDict, cast

from scripts.factory.loop_core import JsonObject, schema_errors

if TYPE_CHECKING:
    from collections.abc import Sequence

    from scripts.factory.loop_core import CycleRecord

SHIPPED_SCHEMA: JsonObject = {
    "type": "object",
    "required": ["issue", "friction_key", "pr", "pre_count"],
    "properties": {
        "issue": {"type": "integer"},
        "friction_key": {"type": "string", "minLength": 1},
        "pr": {"type": "string", "minLength": 1},
        "pre_count": {"type": "integer", "minimum": 0},
    },
}
LIVE_CHECKED_SCHEMA: JsonObject = {
    "type": "object",
    "required": ["friction_key", "pr", "post_count", "moved"],
    "properties": {
        "friction_key": {"type": "string", "minLength": 1},
        "pr": {"type": "string", "minLength": 1},
        "post_count": {"type": "integer", "minimum": 0},
        "moved": {"type": "boolean"},
    },
}


class ShippedEntry(TypedDict):
    issue: int
    friction_key: str
    pr: str
    pre_count: int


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


def shipped_entries(record: CycleRecord) -> list[ShippedEntry]:
    """Return the well-formed ``shipped`` entries of a record. Malformed ones are dropped.

    Returns:
        The entries in the record's order.
    """
    items = record.get("shipped") or []
    return [cast("ShippedEntry", item) for item in items if not schema_errors(SHIPPED_SCHEMA, item)]


def live_checked_entries(record: CycleRecord) -> list[LiveCheckedEntry]:
    """Return the well-formed ``live_checked`` entries of a record.

    Returns:
        The entries in the record's order.
    """
    items = record.get("live_checked") or []
    return [
        cast("LiveCheckedEntry", item)
        for item in items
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


def shipped_keys(records: Sequence[CycleRecord]) -> frozenset[str]:
    """Return every friction key a record lists as shipped, pending or checked.

    Returns:
        The keys.
    """
    return frozenset(
        entry["friction_key"] for record in records for entry in shipped_entries(record)
    )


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
