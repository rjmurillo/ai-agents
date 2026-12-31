"""Read the deliveries behind the model frontier, and refuse a row that does not fit."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, NamedTuple, cast

from scripts.factory.dispatch_rules import InputError, is_count

if TYPE_CHECKING:
    from collections.abc import Callable

    from scripts.factory.loop_core import Json, JsonObject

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
SCOPES = ("public", "private", "mixed", "none")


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
    spend_low_usd: float | None
    spend_high_usd: float | None


def _text(value: Json) -> bool:
    return isinstance(value, str) and bool(value)


def _count(value: Json) -> bool:
    return is_count(value, 0)


def _price(value: Json) -> bool:
    # True, a negative number, NaN and infinity do not print with a digit first.
    return value is None or (isinstance(value, (int, float)) and repr(value)[0].isdigit())


def _prs(value: Json) -> bool:
    return isinstance(value, list) and all(is_count(pr, 1) for pr in value)


# A field that is not here is an error, so a private identifier cannot enter the public file.
FIELDS: dict[str, tuple[Callable[[Json], bool], str]] = {
    "window": (lambda value: value in tuple(WINDOWS), f"one of {tuple(WINDOWS)}"),
    "model": (_text, "text"),
    "effort": (_text, "text"),
    "status": (lambda value: value in tuple(STATUSES), f"one of {tuple(STATUSES)}"),
    "scope": (lambda value: value in SCOPES, f"one of {SCOPES}"),
    "threads": (_count, "a count"),
    "runs": (_count, "a count"),
    "merged": (_count, "a count"),
    "closed": (_count, "a count"),
    "open": (_count, "a count"),
    "public_prs": (_prs, "a list of PR numbers"),
    "spend_low_usd": (_price, "null or a price of 0 or more"),
    "spend_high_usd": (_price, "null or a price of 0 or more"),
    "advisor_usd": (_price, "null or a price of 0 or more"),
    "codex_usd": (_price, "null or a price of 0 or more"),
}


def parse_row(row: Json) -> Delivery:
    """Check one input row. ``InputError`` names the part that does not fit.

    Returns:
        The delivery.
    """
    InputError.unless(isinstance(row, dict), "the row is not an object")
    fields = cast("JsonObject", row)
    odd = sorted(fields.keys() ^ FIELDS.keys())
    InputError.unless(not odd, f"fields that do not fit: {odd}")
    for name, (fits, meaning) in FIELDS.items():
        InputError.unless(fits(fields[name]), f"{name} must be {meaning}, not {fields[name]!r}")
    # The checks above make sure that each value has the type of its field.
    delivery = Delivery._make(fields[name] for name in Delivery._fields)
    ends = (delivery.spend_low_usd, delivery.spend_high_usd)
    prices = [end for end in ends if end is not None]
    ordered = len(prices) != 1 and prices == sorted(prices)
    InputError.unless(ordered, f"spend_low_usd and spend_high_usd {ends} are not a range")
    complete = bool(prices) and delivery.merged + delivery.closed > 0
    message = "a counted row needs a spend and a merged or closed PR"
    InputError.unless(complete or delivery.status != "counted", message)
    return delivery


def _add_row(line: str, number: int, seen: dict[tuple[str, int], int]) -> Delivery:
    row = json.loads(line)
    delivery = parse_row(row)
    for pr in row["public_prs"]:
        first = seen.setdefault((delivery.window, pr), number)
        InputError.unless(first == number, f"PR {pr} is also on line {first}")
    return delivery


def load(text: str) -> list[Delivery]:
    """Read the delivery rows.

    Returns:
        The deliveries.

    Raises:
        InputError: With the line number, when a row does not fit or a PR is in two rows.
    """
    found: list[Delivery] = []
    seen: dict[tuple[str, int], int] = {}
    for number, line in enumerate(text.splitlines(), 1):
        try:
            found.append(_add_row(line, number, seen))
        except ValueError as exc:
            message = f"line {number}: {exc}"
            raise InputError(message) from exc
    InputError.unless(bool(found), "no rows")
    return found


def spend(deliveries: list[Delivery], *, high: bool = True) -> float:
    """Add the known spend of some deliveries, at the high or the low price.

    Returns:
        The sum in USD. An unknown spend adds nothing, so callers must report it apart.
    """
    return sum((d.spend_high_usd if high else d.spend_low_usd) or 0.0 for d in deliveries)
