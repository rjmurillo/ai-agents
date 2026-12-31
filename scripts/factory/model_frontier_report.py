"""Print the model frontier as a dataset and as the tables of ``FRONTIER.md``."""

from __future__ import annotations

import csv
import io
from typing import TYPE_CHECKING, cast

from scripts.factory.model_frontier_pairs import (
    Pair,
    cost_interval,
    dominators,
    firm,
    label,
    position,
    wilson,
)
from scripts.factory.model_frontier_rows import STATUSES, WINDOWS, Delivery, spend

if TYPE_CHECKING:
    from collections.abc import Sequence

    from scripts.factory.loop_core import JsonObject

MERGE_OUTCOME = "verified_merge_at_delivered_head"
COLUMNS = (
    "window",
    "model",
    "thinking_level",
    "runs",
    "deliveries",
    "accepted_outcomes",
    "closed_unmerged",
    "success_rate",
    "success_low",
    "success_high",
    "spend_low_usd",
    "spend_high_usd",
    "cost_per_accepted_low_usd",
    "cost_per_accepted_high_usd",
    "cost_ci95_low_usd",
    "cost_ci95_high_usd",
    "other_runs",
    "other_spend_high_usd",
    "other_deliveries_unknown_spend",
    "small_sample",
    "position",
    "position_is_provisional",
    "dominated_by",
)


def money(value: float) -> str:
    """Format a price.

    Returns:
        The price with cents.
    """
    return f"{value:,.2f}"


def span(low: float, high: float) -> str:
    """Format a price range.

    Returns:
        One price when both ends are the same.
    """
    return money(high) if money(low) == money(high) else f"{money(low)} to {money(high)}"


def pairs_csv(found: list[Pair]) -> str:
    """Print the dataset with one row per window, model and thinking level.

    Returns:
        The CSV text.
    """
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(COLUMNS)
    for p in found:
        rates = [f"{v:.4f}" for v in (p.rate, *wilson(p.merged, p.decided))] if p.decided else []
        costs = [f"{v:.4f}" for v in (p.low, p.high)] if p.merged else []
        ci = [f"{v:.2f}" for v in cost_interval(p) or ()] if p.merged else []
        known = p.counted or any(d.spend_high_usd is not None for d in p.rest)
        writer.writerow(
            [
                *(p.window, p.model, p.effort, sum(d.runs for d in p.counted), len(p.counted)),
                *(p.merged, p.closed),
                *(rates or [""] * 3),
                *(
                    [f"{spend(p.counted, high=high):.4f}" for high in (False, True)]
                    if p.counted
                    else [""] * 2
                ),
                *(costs or [""] * 2),
                *(ci or [""] * 2),
                sum(d.runs for d in p.rest),
                f"{spend(p.rest):.4f}" if known else "",
                sum(d.spend_high_usd is None for d in p.rest),
                "yes" if p.provisional else "no",
                position(p, found),
                ("no" if firm(p, found) else "yes") if p.merged else "",
                "; ".join(o.name for o in dominators(p, found)) if p.merged else "",
            ]
        )
    return out.getvalue()


def table(head: str, rows: Sequence[Sequence[str | int]]) -> str:
    """Print a Markdown table.

    Returns:
        The table text.
    """
    names = head.split(" | ")
    lines = [names, ["---"] * len(names), *rows]
    return "\n".join("| " + " | ".join(str(cell) for cell in line) + " |" for line in lines)


def result_table(found: list[Pair]) -> str:
    """Print the raw numbers behind each point.

    Returns:
        The Markdown table.
    """
    rows = []
    for p in (p for p in found if p.merged):
        low, high = wilson(p.merged, p.decided)
        ci = cost_interval(p)
        no_pr = [d for d in p.rest if d.status == "no_pr"]
        rows.append(
            (
                p.window.title(),
                p.name,
                sum(d.runs for d in p.counted),
                len(p.counted),
                f"{p.merged} of {p.decided}",
                f"{p.rate:.0%} ({low:.0%} to {high:.0%})",
                span(spend(p.counted, high=False), spend(p.counted)),
                f"**{span(p.low, p.high)}**",
                f"{ci[0]:.0f} to {ci[1]:.0f}" if ci else "sample too small",
                money((spend(p.counted) + spend(no_pr)) / p.merged),
                position(p, found).title() + ("" if firm(p, found) else ", provisional"),
            )
        )
    head = (
        "Window | Model / thinking level | Runs | Deliveries | Merged of decided PRs | "
        "Success rate (95% interval) | Total spend, USD | USD per merged PR | "
        "95% interval, USD | USD per merged PR with no-PR threads | Position"
    )
    return table(head, rows)


def scope_table(found: list[Pair]) -> str:
    """Split the current pairs by repository, the largest known difference between them.

    Returns:
        The Markdown table.
    """
    rows = []
    for p in (p for p in found if p.merged and p.window == "current"):
        for scope in ("public", "private", "mixed"):
            some = [d for d in p.counted if d.scope == scope]
            if merged := sum(d.merged for d in some):
                name = {"public": "this repository", "mixed": "both"}.get(scope, "private")
                rows.append((p.name, name, len(some), merged, money(spend(some) / merged)))
    head = "Model / thinking level | Repository | Deliveries | Merged PRs | USD per merged PR"
    return table(head, rows)


def coverage_table(deliveries: list[Delivery]) -> str:
    """Show what the comparison leaves out, and why.

    Returns:
        The Markdown table.
    """
    rows = []
    for window in WINDOWS:
        for status, reason in STATUSES.items():
            some = [d for d in deliveries if (d.window, d.status) == (window, status)]
            if not some:
                continue
            unknown = sum(d.spend_high_usd is None for d in some)
            gap = f" and {unknown} unknown" if unknown else ""
            cost = money(spend(some)) + gap if unknown < len(some) else "unknown"
            counts = (len(some), sum(d.merged for d in some), sum(d.closed for d in some))
            rows.append((window.title(), reason, *counts, cost))
    return table("Window | Group | Deliveries | Merged | Closed | Spend, USD, high price", rows)


def no_outcome_table(found: list[Pair]) -> str:
    """List the pairs that cannot have a point on the chart.

    Returns:
        The Markdown table.
    """
    rows = []
    for p in (p for p in found if not p.merged):
        unknown = sum(d.spend_high_usd is None for d in p.rest)
        cost = money(spend(p.rest)) if unknown < len(p.rest) else "unknown"
        reasons = sorted({STATUSES[d.status] for d in p.rest})
        rows.append(
            (p.window.title(), p.name, sum(d.runs for d in p.rest), cost, "; ".join(reasons))
        )
    return table("Window | Model / thinking level | Runs | Known spend, USD | Why no point", rows)


def route_verdict(route: JsonObject, found: list[Pair]) -> str:
    """Say what the data shows about one route of ``router.yaml``.

    Returns:
        One sentence.
    """
    if route["acceptable_outcome"] != MERGE_OUTCOME:
        return f"Not measured. Its outcome is `{route['acceptable_outcome']}`, not a merged PR."
    key = (route["model"], route["effort"])
    match = [p for p in found if (p.model, p.effort) == key and p.merged]
    if not match:
        return "Not measured. No counted delivery used it."
    pair = match[0]
    better = dominators(pair, found)
    size = f"{pair.merged} merged PRs in the {pair.window} window"
    if not better:
        return f"On the frontier, {size}" + (", provisional." if pair.provisional else ".")
    names = ", ".join(f"{o.name} ({o.merged} merged)" for o in better)
    doubt = "" if firm(pair, found) else ", provisional"
    return f"Dominated{doubt}, {size}. Cheaper: {names}."


def route_table(config: JsonObject, found: list[Pair]) -> str:
    """Give one verdict per current factory route.

    Returns:
        The Markdown table.
    """
    routes = cast("dict[str, JsonObject]", config["routes"])
    rows = [
        (f"`{name}`", label(str(r["model"]), str(r["effort"])), route_verdict(r, found))
        for name, r in routes.items()
    ]
    return table("Route | Model / thinking level | Verdict", rows)
