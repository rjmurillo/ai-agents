"""Apply June's rule for a switch of a worker route from high to medium thinking effort."""

from __future__ import annotations

from fractions import Fraction
from typing import TYPE_CHECKING, NamedTuple

from scripts.factory.model_frontier_report import span, table, unknown
from scripts.factory.model_frontier_routes import MERGE_OUTCOME, Route
from scripts.factory.model_frontier_rows import WINDOWS, Delivery, spend

if TYPE_CHECKING:
    from scripts.factory.model_frontier_pairs import Pair

# June, owner of the router policy, set these on 2027-01-01. All three must hold.
MIN_RUNS = 30
MAX_RATE_DROP = Fraction(2, 100)
MIN_COST_DROP = 0.25
WORKER = "worker"
#: June's rule keeps harder tasks at high, so a new worker route stays out until someone adds it.
MAY_SWITCH = ("worker", "worker_fallback")


class Level(NamedTuple):
    """The worker runs of one model at one thinking level. A run is one counted delivery."""

    name: str
    runs: list[Delivery]

    @property
    def merged(self) -> int:
        """Count the merged PRs."""
        return sum(run.merged for run in self.runs)

    @property
    def rate(self) -> Fraction:
        """Divide the runs with a merged PR by all runs."""
        return Fraction(sum(1 for run in self.runs if run.merged), len(self.runs))

    @property
    def prices(self) -> tuple[float, float]:
        """Price one merged PR at the lowest and at the highest price that fits the log."""
        return spend(self.runs, high=False) / self.merged, spend(self.runs) / self.merged


class Switch(NamedTuple):
    """Both thinking levels of one worker route, measured in the same window."""

    high: Level
    medium: Level

    @property
    def rate_drop(self) -> Fraction | None:
        """Subtract the accepted rate at medium from the rate at high. None without runs."""
        return self.high.rate - self.medium.rate if self.high.runs and self.medium.runs else None

    @property
    def unpriced(self) -> int:
        """Count the runs with an unknown spend. ``spend`` adds nothing for them."""
        return sum(unknown(level.runs) for level in self)

    @property
    def saving(self) -> float | None:
        """Give the smallest saving that fits the log, as a part of the cost at high.

        None when a level has no merged PR, or when the spend of a run is unknown. The rounding
        keeps a saving of exactly 25% at 25%.
        """
        if self.unpriced or not (self.high.merged and self.medium.merged):
            return None
        return round(1 - self.medium.prices[1] / self.high.prices[0], 9)

    @property
    def missing(self) -> list[str]:
        """Name each part of the rule that does not hold."""
        found = [
            f"{len(level.runs)} of {MIN_RUNS} runs at {level.name}"
            for level in self
            if len(level.runs) < MIN_RUNS
        ]
        if self.rate_drop is not None and self.rate_drop > MAX_RATE_DROP:
            found.append("the accepted rate drops too much")
        found += [f"no merged PR at {level.name}" for level in self if not level.merged]
        found += [
            f"the spend is unknown for {count} of {len(level.runs)} runs at {level.name}"
            for level in self
            if (count := unknown(level.runs))
        ]
        if self.saving is not None and self.saving < MIN_COST_DROP:
            found.append("the saving is too small")
        return found


def _read_level(name: str, route: Route, found: list[Pair]) -> Level:
    key = (next(iter(WINDOWS)), route.model, name)
    counted = [pair.counted for pair in found if (pair.window, pair.model, pair.effort) == key]
    return Level(name, [run for runs in counted for run in runs if run.task_class == WORKER])


def read_switch(route: Route, found: list[Pair]) -> Switch:
    """Collect the worker runs of the model of a route in the current window.

    Returns:
        Both thinking levels. A level without a run is empty.
    """
    return Switch(_read_level("high", route, found), _read_level("medium", route, found))


def _blocked(route: Route) -> str:
    if route.name not in MAY_SWITCH:
        return "harder tasks stay at high"
    if route.effort != "high":
        return "not at high now"
    return "" if route.outcome == MERGE_OUTCOME else "its outcome is not a merged PR"


def _workers(routes: list[Route]) -> list[Route]:
    return [route for route in routes if route.name.partition("_")[0] == WORKER]


def percent(part: Fraction | float | None) -> str:
    """Format a part of 1 as a percentage without its sign.

    Returns:
        The number, or an empty text for None.
    """
    if part is None:
        return ""
    return f"{float(part) * 100:.2f}"


def _row(route: Route, found: list[Pair]) -> tuple[str, ...]:
    name = f"`{route.name}`, `{route.model}`"
    if reason := _blocked(route):
        return (name, "", "", "", "", f"No: {reason}")
    switch = read_switch(route, found)
    return (
        name,
        " and ".join(str(len(level.runs)) for level in switch),
        percent(switch.rate_drop),
        " and ".join(span(*level.prices) if level.merged else "none" for level in switch),
        percent(switch.saving),
        f"No: {'; '.join(switch.missing)}" if switch.missing else "**Yes**",
    )


def switch_table(routes: list[Route], found: list[Pair]) -> str:
    """Compare high with medium for each worker route.

    Returns:
        The Markdown table.
    """
    head = (
        "Route and model | Worker runs at high and medium | Drop of the accepted rate, points | "
        "USD per merged PR at high and medium | Saving, % | Meets the rule"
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
        if not _blocked(route) and not read_switch(route, found).missing
    ]
    return f"- **Worker routes that may switch from high to medium.** {', '.join(ready) or 'None'}."
