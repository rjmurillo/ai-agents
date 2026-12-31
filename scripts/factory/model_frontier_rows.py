"""Read the deliveries behind the model frontier, and refuse a row that does not fit."""

from __future__ import annotations

import json
import math
from typing import Any, NamedTuple

WINDOWS = {
    "current": "2026-12-21 to 2026-12-31",
    "earlier": "2026-11-10 to 2026-12-19",
}
STATUSES = {
    "counted": "One route, complete usage, a merged or closed PR",
    "no_pr": "No PR linked",
    "open_pr": "Only open PRs",
    "took_over_pr": "Continued a PR that existed before the first run",
    "mixed_route": "More than one model or thinking level led the work",
    "partial_usage": "The hub log misses a part of the usage",
    "no_price": "No list price for a model",
}
SCOPES = {"public", "private", "mixed", "none"}
TEXT_FIELDS = ("window", "model", "effort", "status", "scope")
COUNT_FIELDS = ("threads", "runs", "merged", "closed", "open")
SPEND_FIELDS = ("spend_low_usd", "spend_high_usd", "advisor_usd", "codex_usd")
FIELDS = {*TEXT_FIELDS, *COUNT_FIELDS, *SPEND_FIELDS, "public_prs"}


class Delivery(NamedTuple):
    """The threads that share PRs, so their spend cannot be split by PR."""

    window: str
    model: str
    effort: str
    status: str
    scope: str
    runs: int
    merged: int
    closed: int
    open: int
    low: float | None
    high: float | None


def check_fields(row: dict[str, Any]) -> None:
    """Check the name and the type of each field.

    Raises:
        ValueError: When a field is missing, unknown, or has a value that does not fit.
    """
    if row.keys() != FIELDS:
        raise ValueError(f"fields that do not fit: {sorted(row.keys() ^ FIELDS)}")
    for name in TEXT_FIELDS:
        if not isinstance(row[name], str) or not row[name]:
            raise ValueError(f"{name} must be text, not {row[name]!r}")
    for name, known in (("window", WINDOWS), ("status", STATUSES), ("scope", SCOPES)):
        if row[name] not in known:
            raise ValueError(f"{name} {row[name]!r} is not one of {sorted(known)}")
    for name in COUNT_FIELDS:
        if type(row[name]) is not int or row[name] < 0:
            raise ValueError(f"{name} must be a count, not {row[name]!r}")
    prs = row["public_prs"]
    if not isinstance(prs, list) or any(type(pr) is not int for pr in prs):
        raise ValueError(f"public_prs must be a list of PR numbers, not {prs!r}")


def check_spend(row: dict[str, Any]) -> None:
    """Check that each price is known and possible, or null.

    Raises:
        ValueError: When a price does not fit, or a counted row has no spend or no outcome.
    """
    for name in SPEND_FIELDS:
        value = row[name]
        fits = value is None or (type(value) in {int, float} and 0 <= value < math.inf)
        if not fits:
            raise ValueError(f"{name} must be null or a price of 0 or more, not {value!r}")
    low, high = row["spend_low_usd"], row["spend_high_usd"]
    if (low is None) != (high is None) or (low is not None and low > high):
        raise ValueError(f"spend_low_usd {low!r} and spend_high_usd {high!r} are not a range")
    if row["status"] == "counted" and (low is None or not row["merged"] + row["closed"]):
        raise ValueError("a counted row needs a spend and a merged or closed PR")


def parse_row(row: dict[str, Any]) -> Delivery:
    """Check one input row.

    Returns:
        The delivery.
    """
    check_fields(row)
    check_spend(row)
    kept = {name: row[name] for name in (*TEXT_FIELDS, *COUNT_FIELDS) if name != "threads"}
    return Delivery(**kept, low=row["spend_low_usd"], high=row["spend_high_usd"])


def load(text: str) -> list[Delivery]:
    """Read the delivery rows.

    Returns:
        The deliveries.

    Raises:
        ValueError: With the line number, when a row does not fit or a PR is in two rows.
    """
    found: list[Delivery] = []
    seen: dict[tuple[str, int], int] = {}
    for number, line in enumerate(text.splitlines(), 1):
        try:
            row = json.loads(line)
            if not isinstance(row, dict):
                raise ValueError("the row is not an object")
            found.append(parse_row(row))
            for pr in row["public_prs"]:
                if first := seen.get((row["window"], pr)):
                    raise ValueError(f"PR {pr} is also on line {first}")
                seen[row["window"], pr] = number
        except ValueError as exc:
            raise ValueError(f"line {number}: {exc}") from exc
    if not found:
        raise ValueError("no rows")
    return found


def spend(deliveries: list[Delivery], side: str) -> float:
    """Add the known spend of some deliveries.

    Returns:
        The sum in USD. An unknown spend adds nothing, so callers must report it apart.
    """
    return sum(getattr(d, side) or 0.0 for d in deliveries)
