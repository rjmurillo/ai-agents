"""Print the model frontier as a dataset and as the generated parts of ``FRONTIER.md``."""

from __future__ import annotations

import csv
import io
from typing import TYPE_CHECKING

from scripts.factory.model_frontier_pairs import (
    MIN_FOR_INTERVAL,
    Pair,
    cost_interval,
    dominators,
    doubt,
    position,
)
from scripts.factory.model_frontier_rows import STATUSES, WINDOWS, Delivery, spend

if TYPE_CHECKING:
    from collections.abc import Sequence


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
    "cost_per_accepted_with_no_pr_high_usd",
    "other_runs",
    "other_spend_high_usd",
    "other_deliveries_unknown_spend",
    "mixed_delivery_runs",
    "small_sample",
    "position",
    "provisional_because",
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


def unknown(some: list[Delivery]) -> int:
    """Count the deliveries with an unknown spend.

    Returns:
        The count.
    """
    return sum(d.spend_high_usd is None for d in some)


def known_spend(some: list[Delivery]) -> str:
    """Add the known spend at the high price, and say how many deliveries it leaves out.

    Returns:
        The text for one cell.
    """
    gap = unknown(some)
    if gap == len(some):
        return "unknown"
    return money(spend(some)) + (f" and {gap} unknown" if gap else "")


def place(pair: Pair, found: list[Pair]) -> str:
    """Name the position of a pair with a merged PR, and why it is provisional.

    Returns:
        The text for one cell.
    """
    reason = doubt(pair, found)
    return position(pair, found).title() + (f", provisional: {reason}" if reason else "")


def _row(p: Pair, found: list[Pair]) -> dict[str, str | int]:
    row: dict[str, str | int] = {
        "window": p.window,
        "model": p.model,
        "thinking_level": p.effort,
        "runs": sum(d.runs for d in p.counted),
        "deliveries": len(p.counted),
        "accepted_outcomes": p.merged,
        "closed_unmerged": p.closed,
        "other_runs": sum(d.runs for d in p.rest),
        "other_deliveries_unknown_spend": unknown(p.rest),
        "mixed_delivery_runs": sum(lead.runs for lead in p.mixed),
        "small_sample": "yes" if p.small_sample else "no",
        "position": position(p, found),
    }
    if unknown(p.rest) < len(p.rest):
        row["other_spend_high_usd"] = f"{spend(p.rest):.4f}"
    if p.counted:
        low, high = p.rate_ends
        row |= {
            "success_rate": f"{p.rate:.4f}",
            "success_low": f"{low:.4f}",
            "success_high": f"{high:.4f}",
            "spend_low_usd": f"{spend(p.counted, high=False):.4f}",
            "spend_high_usd": f"{spend(p.counted):.4f}",
        }
    if p.merged:
        row |= {
            "cost_per_accepted_low_usd": f"{p.low:.4f}",
            "cost_per_accepted_high_usd": f"{p.high:.4f}",
            "cost_per_accepted_with_no_pr_high_usd": f"{p.high_with_no_pr:.4f}",
            "provisional_because": doubt(p, found),
            "dominated_by": "; ".join(o.name for o in dominators(p, found)),
        }
        if ends := cost_interval(p):
            row |= {
                "cost_ci95_low_usd": f"{ends[0]:.2f}",
                "cost_ci95_high_usd": f"{ends[1]:.2f}",
            }
    return row


def pairs_csv(found: list[Pair]) -> str:
    """Print the dataset with one row per window, model and thinking level.

    Returns:
        The CSV text. An unknown or undefined value is empty.
    """
    out = io.StringIO()
    writer = csv.DictWriter(out, COLUMNS, restval="", lineterminator="\n")
    writer.writeheader()
    writer.writerows(_row(p, found) for p in found)
    return out.getvalue()


def table(head: str, rows: Sequence[Sequence[str | int]]) -> str:
    """Print a Markdown table.

    Returns:
        The table text.
    """
    names = head.split(" | ")
    lines = [names, ["---"] * len(names), *rows]
    return "\n".join("| " + " | ".join(str(cell) for cell in line) + " |" for line in lines)


def _interval(p: Pair) -> str:
    if ends := cost_interval(p):
        return f"{ends[0]:.0f} to {ends[1]:.0f}"
    if len(p.counted) < MIN_FOR_INTERVAL:
        return "sample too small"
    return "one delivery holds every merge or all spend"


def result_table(found: list[Pair]) -> str:
    """Print the raw numbers behind each point.

    Returns:
        The Markdown table.
    """
    rows = []
    for p in (p for p in found if p.merged):
        low, high = p.rate_ends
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
                _interval(p),
                money(p.high_with_no_pr),
                place(p, found),
            )
        )
    head = (
        "Window | Model / thinking level | Runs | Deliveries | Merged of decided PRs | "
        "Success rate (95% interval) | Total spend, USD | USD per merged PR | "
        "95% interval, high price | With no-PR threads, high price | Position"
    )
    return table(head, rows)


def scope_table(found: list[Pair]) -> str:
    """Split the current pairs by repository, because their cost differs between repositories.

    Returns:
        The Markdown table.
    """
    names = {"public": "this repository", "private": "private", "mixed": "both"}
    rows = []
    for p in (p for p in found if p.merged and p.window == "current"):
        for scope, name in names.items():
            some = p._replace(counted=[d for d in p.counted if d.scope == scope])
            if some.merged:
                size = "small" if some.small_sample else "large"
                rows.append((p.name, name, len(some.counted), some.merged, money(some.high), size))
    head = "Model / thinking level | Repository | Deliveries | Merged PRs"
    return table(f"{head} | USD per merged PR | Sample", rows)


def coverage_table(deliveries: list[Delivery]) -> str:
    """Show what the comparison leaves out, and why.

    Returns:
        The Markdown table.
    """
    rows = []
    for window in WINDOWS:
        for status, reason in STATUSES.items():
            if some := [d for d in deliveries if (d.window, d.status) == (window, status)]:
                counts = (sum(numbers) for numbers in zip(*map(_counts, some), strict=True))
                rows.append((window.title(), reason, len(some), *counts, known_spend(some)))
    head = "Window | Group | Deliveries | Runs | Merged | Closed | Open | Spend, USD, high price"
    return table(head, rows)


def _counts(d: Delivery) -> tuple[int, int, int, int]:
    return d.runs, d.merged, d.closed, d.open


def no_outcome_table(found: list[Pair]) -> str:
    """List the pairs that cannot have a point on the chart.

    Returns:
        The Markdown table.
    """
    rows = []
    for p in (p for p in found if not p.merged):
        own = [*p.counted, *p.rest]
        reasons = {STATUSES[d.status] for d in p.rest}
        reasons |= {"No decided PR merged"} if p.counted else set()
        reasons |= {STATUSES["mixed_route"]} if p.mixed else set()
        rows.append(
            (
                p.window.title(),
                p.name,
                sum(d.runs for d in own),
                sum(lead.runs for lead in p.mixed),
                known_spend(own) if own else "not separable",
                "; ".join(sorted(reasons)),
            )
        )
    head = "Window | Model / thinking level | Own runs | Runs in mixed deliveries"
    return table(f"{head} | Spend of own runs, USD | Why no point", rows)
