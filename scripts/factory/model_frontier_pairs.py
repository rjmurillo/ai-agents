"""Decide which model and thinking level pairs are on the cost and merge rate frontier."""

from __future__ import annotations

import math
from typing import NamedTuple

from scripts.factory.model_frontier_rows import WINDOWS, Delivery, spend

# Below either floor, one more delivery can change the order, so the cell is provisional.
MIN_DECIDED = 30
MIN_DELIVERIES = 10
MIN_FOR_INTERVAL = 5
Z95 = 1.959964


class Pair(NamedTuple):
    """One model and thinking level in one window."""

    window: str
    model: str
    effort: str
    counted: list[Delivery]
    rest: list[Delivery]

    @property
    def merged(self) -> int:
        """Count the accepted outcomes."""
        return sum(d.merged for d in self.counted)

    @property
    def closed(self) -> int:
        """Count the PRs that closed without a merge."""
        return sum(d.closed for d in self.counted)

    @property
    def decided(self) -> int:
        """Count the PRs with a final state."""
        return self.merged + self.closed

    @property
    def rate(self) -> float:
        """Divide the merged PRs by the decided PRs."""
        return self.merged / self.decided

    @property
    def low(self) -> float:
        """Price one merged PR at the lowest price that fits the log."""
        return spend(self.counted, high=False) / self.merged

    @property
    def high(self) -> float:
        """Price one merged PR at the highest price that fits the log."""
        return spend(self.counted) / self.merged

    @property
    def provisional(self) -> bool:
        """Tell if the sample is too small for a firm position."""
        return self.decided < MIN_DECIDED or len(self.counted) < MIN_DELIVERIES

    @property
    def name(self) -> str:
        """Name the pair for a reader."""
        return label(self.model, self.effort)


def label(model: str, effort: str) -> str:
    """Shorten a model ID and add the thinking level.

    Returns:
        A name such as ``Opus 5.6 / high``.
    """
    family, _, version = model.removeprefix("claude-").partition("-")
    if model.startswith("claude-"):
        return f"{family.title()} {version.replace('-', '.')} / {effort}"
    return f"{model.replace('gpt', 'GPT')} / {effort}"


def pairs(deliveries: list[Delivery]) -> list[Pair]:
    """Group the deliveries of one route by window, model and thinking level.

    Returns:
        The pairs, with the ones that have an accepted outcome first in each window.
    """
    groups: dict[tuple[str, str, str], Pair] = {}
    for d in deliveries:
        if d.status == "mixed_route":
            continue
        key = (d.window, d.model, d.effort)
        pair = groups.setdefault(key, Pair(*key, [], []))
        (pair.counted if d.status == "counted" else pair.rest).append(d)
    windows = list(WINDOWS)
    return sorted(
        groups.values(),
        key=lambda p: (
            windows.index(p.window),
            not p.merged,
            p.high if p.merged else 0,
            p.model,
            p.effort,
        ),
    )


def dominates(a: Pair, b: Pair) -> bool:
    """Tell if a pair is no worse on both axes and better on one.

    The full price range must be on one side, so an uncertain price never decides.

    Returns:
        True when ``a`` dominates ``b``.
    """
    no_worse = a.rate >= b.rate and a.high <= b.low
    return no_worse and (a.rate > b.rate or a.low < b.high)


def dominators(pair: Pair, others: list[Pair]) -> list[Pair]:
    """List the pairs of the same window that dominate a pair.

    Returns:
        The pairs, or an empty list for a pair on the frontier.
    """
    return [o for o in others if o.window == pair.window and o.merged and dominates(o, pair)]


def firm(pair: Pair, others: list[Pair]) -> bool:
    """Tell if the samples are large enough to act on the position of a pair.

    A small sample cannot show that a large one is dominated.

    Returns:
        True when the pair, and one pair that dominates it if there is one, are large samples.
    """
    better = dominators(pair, others)
    return not pair.provisional and (not better or any(not o.provisional for o in better))


def wilson(good: int, total: int) -> tuple[float, float]:
    """Give the 95% interval of a rate, as if each PR were independent.

    Returns:
        The low and the high end.
    """
    rate, z2 = good / total, Z95**2
    middle = (rate + z2 / (2 * total)) / (1 + z2 / total)
    half = Z95 / (1 + z2 / total) * math.sqrt(rate * (1 - rate) / total + z2 / (4 * total**2))
    return max(0.0, middle - half), min(1.0, middle + half)


def cost_interval(pair: Pair) -> tuple[float, float] | None:
    """Leave out one delivery at a time, because the PRs of one delivery are not independent.

    This is the jackknife of the log price, so the low end cannot go below zero.

    Returns:
        The 95% interval of the high price per merged PR, or None for a small sample.
    """
    count = len(pair.counted)
    rests = [pair.counted[:n] + pair.counted[n + 1 :] for n in range(count)]
    merged = [sum(d.merged for d in rest) for rest in rests]
    if count < MIN_FOR_INTERVAL or not all(merged) or not all(map(spend, rests)):
        return None
    logs = [math.log(spend(rest) / prs) for rest, prs in zip(rests, merged, strict=True)]
    mean = sum(logs) / count
    error = math.sqrt((count - 1) / count * sum((log - mean) ** 2 for log in logs))
    return pair.high * math.exp(-Z95 * error), pair.high * math.exp(Z95 * error)


def position(pair: Pair, others: list[Pair]) -> str:
    """Name the place of a pair in its window.

    Returns:
        ``frontier``, ``dominated``, or ``no outcome`` for a pair without a merged PR.
    """
    if not pair.merged:
        return "no outcome"
    return "dominated" if dominators(pair, others) else "frontier"
