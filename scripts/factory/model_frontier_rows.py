"""Read the deliveries behind the model frontier, and refuse a row that does not fit."""

from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING, NamedTuple, cast

from scripts.factory.dispatch_rules import InputError, is_count

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

    from scripts.factory.loop_core import Json, JsonObject

WINDOWS = {
    "current": "2026-12-21 to 2026-12-31",
    "earlier": "2026-11-10 to 2026-12-19",
}
STATUSES = {
    "counted": "One route, complete usage, a merged or closed PR",
    "no_pr": "No PR linked",
    "open_pr": "Only open PRs",
    "took_over_pr": "Continued work that existed before the first run",
    "mixed_route": "More than one model or thinking level led the work",
    "partial_usage": "The hub log misses a part of the usage",
    "no_price": "No list price for a model",
}
SCOPES = ("public", "private", "mixed", "none")
CLASSES = ("worker", "loop", "orchestrator", "judge", "verify", "other", "unknown", "mixed")
EFFORTS = ("low", "medium", "high", "xhigh", "max", "unknown", "mixed")
MODEL = re.compile(r"(claude|gemini|gpt|grok|muse)-[a-z0-9.-]+|mixed")


class Lead(NamedTuple):
    """A model and thinking level that led some runs of a mixed delivery."""

    model: str
    effort: str
    runs: int


class Delivery(NamedTuple):
    """The threads that share PRs, so their spend cannot be split by PR.

    ``merge_tokens.py`` uses the word for one PR and its tokens. Here one delivery can hold many.
    """

    window: str
    model: str
    effort: str
    status: str
    scope: str
    task_class: str
    led_by: tuple[Lead, ...]
    runs: int
    merged: int
    closed: int
    open: int
    spend_low_usd: float | None
    spend_high_usd: float | None


def _one_of(names: Iterable[str]) -> tuple[Callable[[Json], bool], str]:
    allowed = tuple(names)
    return (lambda value: value in allowed), f"one of {allowed}"


def _model(value: Json) -> bool:
    return isinstance(value, str) and MODEL.fullmatch(value) is not None


def _count(value: Json) -> bool:
    return is_count(value, 0)


def _price(value: Json) -> bool:
    # True, a negative number, NaN and infinity do not print with a digit first.
    return value is None or (isinstance(value, (int, float)) and repr(value)[0].isdigit())


def _prs(value: Json) -> bool:
    return isinstance(value, list) and all(is_count(pr, 1) for pr in value)


def _leads(value: Json) -> bool:
    return isinstance(value, list) and all(
        isinstance(lead, list)
        and len(lead) == len(Lead._fields)
        and _model(lead[0])
        and lead[1] in EFFORTS
        and is_count(lead[2], 1)
        for lead in value
    )


# The input file is public. A field that is not here is an error, and no field takes free text, so
# a thread ID or the name of a private repository does not fit. PR numbers need a public scope.
FIELDS: dict[str, tuple[Callable[[Json], bool], str]] = {
    "window": _one_of(WINDOWS),
    "model": (_model, "a public model ID"),
    "effort": _one_of(EFFORTS),
    "status": _one_of(STATUSES),
    "scope": _one_of(SCOPES),
    "task_class": _one_of(CLASSES),
    "led_by": (_leads, "a list of [model, effort, runs]"),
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


def _conflicts(row: Delivery, public_prs: Json) -> list[str]:
    ends = (row.spend_low_usd, row.spend_high_usd)
    prices = [end for end in ends if end is not None]
    mixed, public = row.status == "mixed_route", row.scope in {"public", "mixed"}
    rules = (
        (
            len(prices) != 1 and prices == sorted(prices),
            f"spend_low_usd and spend_high_usd {ends} are not a range",
        ),
        (
            row.status != "counted" or (sum(prices) > 0 and row.merged + row.closed > 0),
            "a counted row needs a spend and a merged or closed PR",
        ),
        (row.status != "no_pr" or bool(prices), "a no_pr row needs a spend"),
        (
            sum(lead.runs for lead in row.led_by) == (row.runs if mixed else 0),
            "led_by must split the runs of a mixed_route row, and be empty on other rows",
        ),
        (public or not public_prs, "public_prs needs the scope public or mixed"),
    )
    return [message for held, message in rules if not held]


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
    leads = tuple(Lead._make(lead) for lead in cast("list[list[Json]]", fields["led_by"]))
    typed = {**fields, "led_by": leads}
    delivery = Delivery._make(typed[name] for name in Delivery._fields)
    conflicts = _conflicts(delivery, fields["public_prs"])
    InputError.unless(not conflicts, "; ".join(conflicts))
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
