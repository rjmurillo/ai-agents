"""Find merged loop PRs that no ledger record lists as shipped.

A cycle can merge a fix and then lose its record: the run stops, or ``ledger --append``
fails. Every loop fix PR carries the ``factory-loop`` label and a marker in its body, so
the merge itself is the durable handoff. ``ledger`` lists the merges that no record
covers, and the next cycle records them as ``shipped`` entries before any new work.

The marker is ``<!-- factory-loop:ship {"issue": N, "friction_key": "...", "pre_count": N} -->``.
"""

from __future__ import annotations

import re
from datetime import timedelta
from typing import TYPE_CHECKING, cast

from scripts.factory import loop_github as github
from scripts.factory.loop_core import Json, JsonObject, load_json_strict, schema_errors
from scripts.factory.loop_shipped import shipped_entries

if TYPE_CHECKING:
    from collections.abc import Sequence
    from datetime import datetime

    from scripts.factory.loop_core import CycleRecord, Issue

WINDOW_DAYS = 30
BASE_BRANCH = "main"
SHIP_MARKER_RE = re.compile(r"<!--\s*factory-loop:ship\s+(\{.*?\})\s*-->", re.DOTALL)
SHIP_MARKER_SCHEMA: JsonObject = {
    "type": "object",
    "required": ["issue", "friction_key", "pre_count"],
    "properties": {
        "issue": {"type": "integer"},
        "friction_key": {"type": "string"},
        "pre_count": {"type": "integer", "minimum": 0},
    },
    "additionalProperties": False,
}


def parse_ship_marker(body: str | None) -> JsonObject | None:
    """Read the first ``factory-loop:ship`` marker of a PR body.

    Args:
        body: The PR body.

    Returns:
        The marker fields, or None when the marker is missing, is not JSON, or does not
        match ``SHIP_MARKER_SCHEMA``.
    """
    match = SHIP_MARKER_RE.search(body or "")
    if match is None:
        return None
    try:
        data = load_json_strict(match[1])
    except ValueError:
        return None
    return None if schema_errors(SHIP_MARKER_SCHEMA, data) else cast("JsonObject", data)


def _merged_at(item: JsonObject) -> str:
    pull = item.get("pull_request")
    merged = pull.get("merged_at") if isinstance(pull, dict) else None
    closed = item.get("closed_at")
    return str(merged or closed or "")


def _entry(item: JsonObject, marker: JsonObject) -> JsonObject:
    return {
        "pr": item["html_url"],
        "issue": marker["issue"],
        "friction_key": marker["friction_key"],
        "pre_count": marker["pre_count"],
        "merged_at": _merged_at(item),
    }


def unrecorded_merges(
    items: Sequence[JsonObject], records: Sequence[CycleRecord]
) -> tuple[list[JsonObject], list[str]]:
    """Split the merged loop PRs that no record lists into ready entries and unmarked ones.

    Args:
        items: The merged PRs from the search.
        records: The trusted cycle records.

    Returns:
        The entries, each shaped like a ``shipped`` entry so the cycle can append it as
        it is, and the URLs of PRs that cannot become an entry (no valid marker or no merge
        time). Only a trusted author counts, and a PR any record lists is skipped.
    """
    recorded = {entry["pr"] for record in records for entry in shipped_entries(record)}
    pending = [
        item
        for item in items
        if github.is_trusted(cast("Issue", item)) and item.get("html_url") not in recorded
    ]
    marked = [(item, parse_ship_marker(cast("str | None", item.get("body")))) for item in pending]
    ready = [_entry(item, marker) for item, marker in marked if marker and _merged_at(item)]
    unmarked = [
        str(item["html_url"]) for item, marker in marked if not marker or not _merged_at(item)
    ]
    return ready, unmarked


def reconcile_state(
    owner: str, repo: str, label: str, records: Sequence[CycleRecord], now: datetime
) -> JsonObject:
    """Search the last ``WINDOW_DAYS`` days of merged loop PRs and list the unrecorded ones.

    The search reads only PRs merged into ``BASE_BRANCH``: ship accepts a fix only when
    its merge commit is on ``main``, and recovery needs the same landing proof.

    Returns:
        ``unrecorded_merges`` (entries) and ``unmarked_merges`` (URLs).
    """
    since = (now - timedelta(days=WINDOW_DAYS)).date()
    found = github.fetch_merged_prs(owner, repo, since, label=label, base=BASE_BRANCH)
    ready, unmarked = unrecorded_merges(found.items, records)
    return {"unrecorded_merges": cast("Json", ready), "unmarked_merges": cast("Json", unmarked)}
