"""Apply June's rule for a switch of a worker route from high to medium thinking effort."""

from __future__ import annotations

from fractions import Fraction
from typing import TYPE_CHECKING, NamedTuple

from scripts.factory.model_frontier_report import span, table
from scripts.factory.model_frontier_rows import WINDOWS

if TYPE_CHECKING:
    from scripts.factory.model_frontier_pairs import Pair
    from scripts.factory.model_frontier_routes import Route

# June, owner of the router policy, set these on 2027-01-01. All three must hold.
MIN_RUNS = 30
MAX_RATE_DROP = Fraction(2, 100)
MIN_COST_DROP = 0.25
#: P0 and P1 issues, repeat attempts and takeovers. June's rule keeps them at high.
KEEPS_HIGH = "worker_harder"


class Switch(NamedTuple):
    """Both thinking levels of one worker route, measured in the same window."""

    high: Pair
    medium: Pair

    @property
    def rate_drop(self) -> Fraction:
        """Subtract the accepted rate at medium from the rate at high."""
        high, medium = self.high, self.medium
        return Fraction(high.merged, high.decided) - Fraction(medium.merged, medium.decided)

    @property
    def cost_drop(self) -> float:
        """Give the smallest saving that fits the log, as a part of the cost at high."""
        return 1 - self.medium.high / self.high.low

    @property
    def missing(self) -> list[str]:
        """Name each part of the rule that does not hold."""
        runs = {"high": len(self.high.counted), "medium": len(self.medium.counted)}
        found = [f"{n} of {MIN_RUNS} runs at {name}" for name, n in runs.items() if n < MIN_RUNS]
        if self.rate_drop > MAX_RATE_DROP:
            found.append("the accepted rate drops too much")
        if self.cost_drop < MIN_COST_DROP:
            found.append("the saving is too small")
        return found


def find_switch(route: Route, found: list[Pair]) -> Switch | None:
    """Find the newest window that measured the model of a route at both thinking levels.

    Returns:
        Both pairs, or None when no window has a merged PR at each level.
    """
    measured = {(p.window, p.effort): p for p in found if p.model == route.model and p.merged}
    both = (
        Switch(measured[window, "high"], measured[window, "medium"])
        for window in WINDOWS
        if {(window, "high"), (window, "medium")} <= measured.keys()
    )
    return next(both, None)


def _can_switch(route: Route) -> bool:
    return route.effort == "high" and route.name != KEEPS_HIGH


def _workers(routes: list[Route]) -> list[Route]:
    return [route for route in routes if route.name.partition("_")[0] == "worker"]


def _row(route: Route, found: list[Pair]) -> tuple[str, ...]:
    name = f"`{route.name}`, `{route.model}`"
    if not _can_switch(route):
        reason = "harder tasks stay at high" if route.effort == "high" else "not at high now"
        return (name, "", "", "", "", "", f"No: {reason}")
    switch = find_switch(route, found)
    if switch is None:
        return (name, "", "", "", "", "", "No: one level has no merged PR")
    high, medium = switch
    return (
        name,
        high.window,
        f"{len(high.counted)} and {len(medium.counted)}",
        f"{float(switch.rate_drop) * 100:.1f} points",
        f"{span(high.low, high.high)} and {span(medium.low, medium.high)}",
        f"{switch.cost_drop:.0%}",
        f"No: {'; '.join(switch.missing)}" if switch.missing else "**Yes**",
    )


def switch_table(routes: list[Route], found: list[Pair]) -> str:
    """Compare high with medium for each worker route.

    Returns:
        The Markdown table.
    """
    head = (
        "Route and model | Window | Runs at high and medium | Drop of the accepted rate | "
        "USD per merged PR at high and medium | Saving | Meets the rule"
    )
    return table(head, [_row(route, found) for route in _workers(routes)])


def switch_verdict(routes: list[Route], found: list[Pair]) -> str:
    """Name the worker routes that may switch to medium.

    Returns:
        One Markdown list item.
    """
    ready = [
        f"`{route.name}`"
        for route in _workers(routes)
        if _can_switch(route) and (switch := find_switch(route, found)) and not switch.missing
    ]
    return f"- **Worker routes that may switch from high to medium.** {', '.join(ready) or 'None'}."
