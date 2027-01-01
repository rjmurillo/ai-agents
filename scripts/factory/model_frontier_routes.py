"""Compare each current factory route with the measured pairs, and write the verdict."""

from __future__ import annotations

from typing import TYPE_CHECKING, NamedTuple, cast

from scripts.factory.model_frontier_pairs import Pair, dominators, doubt, label, position
from scripts.factory.model_frontier_report import place, span, table
from scripts.factory.model_frontier_rows import WINDOWS

if TYPE_CHECKING:
    from collections.abc import Mapping

    from scripts.factory.loop_core import JsonObject

MERGE_OUTCOME = "verified_merge_at_delivered_head"


class Route(NamedTuple):
    """The parts of one ``router.yaml`` route that the comparison reads."""

    name: str
    model: str
    effort: str
    outcome: str
    cap: str


def read_routes(config: JsonObject) -> list[Route]:
    """Read the routes of ``router.yaml``.

    Returns:
        The routes, in file order. A missing key or a wrong shape raises the plain Python error.
    """
    tiers = cast("dict[str, dict[str, JsonObject]]", config["policy"])["tiers"]
    return [
        Route(
            name,
            str(route["model"]),
            str(route["effort"]),
            str(route["acceptable_outcome"]),
            str(tiers[str(route["target_tier"])]["proposed_max_usd_per_success"]),
        )
        for name, route in cast("Mapping[str, JsonObject]", config["routes"]).items()
    ]


def route_pair(route: Route, found: list[Pair]) -> Pair | None:
    """Find the measured pair of a route, in the current window when it has one.

    Returns:
        The pair, or None when the data does not measure the outcome of the route.
    """
    key = (route.model, route.effort)
    match = [p for p in found if (p.model, p.effort) == key and p.decided]
    return match[0] if match and route.outcome == MERGE_OUTCOME else None


def route_row(route: Route, found: list[Pair]) -> tuple[str | int, ...]:
    """Say what the data shows about one route of ``router.yaml``.

    Returns:
        The cells of its table row.
    """
    start = (f"`{route.name}`", label(route.model, route.effort))
    pair = route_pair(route, found)
    if pair is None:
        why = f"`{route.outcome}` is not a merged PR"
        reason = "no counted delivery used it" if route.outcome == MERGE_OUTCOME else why
        return (*start, f"Not measured: {reason}", "", "", "", route.cap, "")
    # A route such as worker_harder takes tasks of the class worker.
    own = sum(d.merged for d in pair.counted if d.task_class == route.name.partition("_")[0])
    counts = (f"{pair.merged} of {pair.decided}, {pair.window}", own)
    if not pair.merged:
        return (*start, "No accepted outcome", *counts, "undefined", route.cap, "")
    better = ", ".join(f"{o.name} ({o.merged} merged)" for o in dominators(pair, found))
    cost = span(pair.low, pair.high)
    return (*start, place(pair, found), *counts, cost, route.cap, better)


def route_table(routes: list[Route], found: list[Pair]) -> str:
    """Give one verdict per current factory route.

    Returns:
        The Markdown table.
    """
    head = (
        "Route | Model / thinking level | Position of the pair | Merged of decided PRs | "
        "Merged PRs from tasks of its class | USD per merged PR | Proposed cap, USD | Dominated by"
    )
    return table(head, [route_row(route, found) for route in routes])


def _brief(p: Pair, found: list[Pair]) -> str:
    cost = f"{p.merged} of {p.decided} decided PRs merged, {span(p.low, p.high)} USD each"
    return f"{p.name} ({cost}; {_firmness(p, found)})"


def _firmness(p: Pair, found: list[Pair]) -> str:
    reason = doubt(p, found)
    return f"provisional: {reason}" if reason else "firm"


def verdict(routes: list[Route], found: list[Pair]) -> str:
    """Name the frontier, the dominated routes and the routes without a measurement.

    Returns:
        The Markdown list.
    """
    merged = [p for p in found if p.merged]
    items = [("Large samples", [_brief(p, found) for p in merged if not p.small_sample])]
    for window in WINDOWS:
        best = [p for p in merged if p.window == window and position(p, found) == "frontier"]
        items.append((f"Frontier, {window} window", [_brief(p, found) for p in best]))
    dominated, absent = [], []
    for route in routes:
        pair = route_pair(route, found)
        if pair is None:
            absent.append(f"`{route.name}`")
        elif pair.merged and (better := dominators(pair, found)):
            by = f"by {' and '.join(o.name for o in better)} ({_firmness(pair, found)})"
            dominated.append(f"`{route.name}`, {pair.name}, {pair.window} window, {by}")
    lines = [f"- **{title}.** {'; '.join(names) or 'None'}." for title, names in items]
    nested = "".join(f"\n  - {entry}." for entry in dominated) or " None."
    lines.append(f"- **Dominated current routes.**{nested}")
    return "\n".join([*lines, f"- **Routes not measured.** {'; '.join(absent) or 'None'}."])
