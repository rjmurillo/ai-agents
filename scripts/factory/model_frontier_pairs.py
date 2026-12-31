"""Decide which model and thinking level pairs are on the cost and merge rate frontier."""

from __future__ import annotations

import math
from typing import NamedTuple

from scripts.factory.model_frontier_rows import WINDOWS, Delivery, Lead, spend
from scripts.oneshot_cases.rules import wilson

# A judgment call, not a statistical test: below either floor, a cell counts as thin data.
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
    mixed: list[Lead]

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
    def rate_ends(self) -> tuple[float, float]:
        """Give the 95% interval of the rate."""
        return wilson(self.merged, self.decided)

    @property
    def low(self) -> float:
        """Price one merged PR at the lowest price that fits the log."""
        return spend(self.counted, high=False) / self.merged

    @property
    def high(self) -> float:
        """Price one merged PR at the highest price that fits the log."""
        return spend(self.counted) / self.merged

    @property
    def high_with_no_pr(self) -> float:
        """Price one merged PR when the threads with no PR count as its cost too."""
        no_pr = [d for d in self.rest if d.status == "no_pr"]
        return spend([*self.counted, *no_pr]) / self.merged

    @property
    def small_sample(self) -> bool:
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
    """Group the deliveries by window, model and thinking level.

    A mixed delivery gives its leading pairs their runs only. Its PRs and spend cannot be split.

    Returns:
        The pairs, with the ones that have an accepted outcome first in each window.
    """
    groups: dict[tuple[str, str, str], Pair] = {}

    def group(*key: str) -> Pair:
        window, model, effort = key
        return groups.setdefault((window, model, effort), Pair(window, model, effort, [], [], []))

    for d in deliveries:
        for lead in d.led_by:
            pair = group(d.window, lead.model, lead.effort)
            pair.mixed.append(lead)
        if d.status != "mixed_route":
            pair = group(d.window, d.model, d.effort)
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


def cost_interval(pair: Pair) -> tuple[float, float] | None:
    """Leave out one delivery at a time, because the PRs of one delivery are not independent.

    This is the jackknife of the log price, so the low end cannot go below zero.

    Returns:
        The 95% interval of the high price per merged PR. None below ``MIN_FOR_INTERVAL``
        deliveries, or when one delivery holds every merged PR or all the spend.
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


def cheaper(a: Pair, b: Pair) -> bool:
    """Tell if the whole cost interval of one pair is below the interval of the other.

    Returns:
        False when the intervals overlap, or when one pair has none.
    """
    first, second = cost_interval(a), cost_interval(b)
    return bool(first and second and first[1] < second[0])


def doubt(pair: Pair, others: list[Pair]) -> str:
    """Say why the position of a pair with a merged PR is provisional.

    Returns:
        The reason, or an empty text for a firm position.
    """
    if pair.small_sample:
        return "small sample"
    better = dominators(pair, others)
    window = [o for o in others if o.window == pair.window and o != pair]
    large = [o for o in better or window if o.merged and not o.small_sample]
    if not large:
        return "only small samples dominate it" if better else "no other large sample"
    if better:
        return "" if any(cheaper(o, pair) for o in large) else "cost intervals overlap"
    apart = all(cheaper(pair, o) or pair.rate_ends[0] > o.rate_ends[1] for o in large)
    return "" if apart else "cost and rate intervals overlap"
