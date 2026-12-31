"""The frontier names a pair as better only when its deliveries show it."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from scripts.factory.model_frontier import points
from scripts.factory.model_frontier_chart import draw
from scripts.factory.model_frontier_pairs import Pair, cost_interval, dominates, doubt
from tests.factory.model_frontier_helpers import WINDOWS, large_sample, make_pairs, make_row
from tests.lib.expectations import expect, expect_equal, expect_in, expect_not_in

if TYPE_CHECKING:
    from scripts.factory.loop_core import JsonObject


def _failed(cost: float) -> JsonObject:
    prices: JsonObject = {"spend_low_usd": cost, "spend_high_usd": cost}
    return make_row(merged=2, closed=1, effort="low", **prices)


def test_a_pair_adds_its_deliveries_and_divides_by_the_merged_prs() -> None:
    (pair,) = make_pairs(
        make_row(merged=3, closed=1, spend_low_usd=20, spend_high_usd=40),
        make_row(merged=1, spend_low_usd=20, spend_high_usd=40),
    )
    expect_equal((pair.merged, pair.decided, pair.rate), (4, 5, 0.8))
    expect_equal((pair.low, pair.high), (10.0, 20.0))


def test_windows_do_not_share_a_pair_or_a_frontier() -> None:
    cheap = make_row(window="earlier", spend_low_usd=1, spend_high_usd=1)
    expect_equal([p.frontier for p in points(make_pairs(make_row(), cheap))], [True, True])


@pytest.mark.parametrize(
    ("a", "b", "expected"),
    [
        ((10, 10, 0), (20, 20, 0), True),
        ((20, 20, 0), (10, 10, 0), False),
        ((10, 10, 0), (10, 10, 0), False),
        ((10, 10, 0), (10, 10, 1), True),
        ((10, 10, 1), (20, 20, 0), False),
        ((5, 15, 0), (14, 30, 0), False),
        ((5, 15, 0), (15, 30, 0), True),
    ],
    ids=["cheaper", "dearer", "tie", "better rate", "trade-off", "ranges overlap", "ranges touch"],
)
def test_dominance_needs_the_full_price_range(
    a: tuple[float, float, int], b: tuple[float, float, int], *, expected: bool
) -> None:
    def pair(low: float, high: float, closed: int) -> Pair:
        return make_pairs(make_row(spend_low_usd=low, spend_high_usd=high, closed=closed))[0]

    expect_equal(dominates(pair(*a), pair(*b)), expected)


@pytest.mark.parametrize(
    ("rows", "small"),
    [
        (large_sample(1), False),
        ([*large_sample(1)[:9], make_row(merged=2)], True),
        ([make_row(merged=4) for _ in range(9)], True),
        ([make_row(merged=10, closed=20)] * 10, False),
    ],
    ids=["30 PRs in 10", "29 PRs in 10", "36 PRs in 9", "closed PRs count"],
)
def test_a_sample_is_small_below_either_floor(rows: list[JsonObject], *, small: bool) -> None:
    expect_equal(make_pairs(*rows)[0].small_sample, small)


@pytest.mark.parametrize(
    ("rows", "reason"),
    [
        ([make_row()], "small sample"),
        (large_sample(20), "no other large sample"),
        (
            [*large_sample(20), make_row(effort="low", spend_low_usd=1, spend_high_usd=1)],
            "only small",
        ),
        ([*large_sample(20), *large_sample(1, "low")], ""),
        (
            [*large_sample(20, spread=0.5), *large_sample(19, "low", spread=0.5)],
            "cost intervals overlap",
        ),
        (
            [
                *large_sample(20, spread=0.5),
                *large_sample(19, "low", spread=0.5),
                *large_sample(1, "medium"),
            ],
            "",
        ),
        (
            [*large_sample(19, spread=0.5), *large_sample(20, "low", spread=0.5)],
            "cost and rate intervals",
        ),
        ([*large_sample(1), *large_sample(20, "low")], ""),
        (
            [*large_sample(20), *[{**row, "window": "earlier"} for row in large_sample(20)]],
            "no other",
        ),
        ([*large_sample(20), *large_sample(1, "low")[1:], _failed(1)], "cost and rate intervals"),
        ([*large_sample(20), *[_failed(1)] * 10], ""),
    ],
    ids=[
        "small",
        "alone",
        "a small pair is better",
        "a large pair is far better",
        "a large pair is a little better",
        "one of two better large pairs is far better",
        "a little better than a large pair",
        "far better than a large pair",
        "another window does not count",
        "one closed PR decides the rate",
        "a far better rate",
    ],
)
def test_a_position_is_firm_only_when_large_samples_are_apart(
    rows: list[JsonObject], reason: str
) -> None:
    found = make_pairs(*rows)
    pair = next(p for p in found if p.effort == "high")
    got = doubt(pair, found)
    expect(got.startswith(reason) and bool(got) == bool(reason), f"{got!r} is not {reason!r}")


def test_the_cost_interval_needs_five_deliveries_and_grows_with_their_spread() -> None:
    def pair(*costs: float) -> Pair:
        return make_pairs(*(make_row(spend_low_usd=c, spend_high_usd=c) for c in costs))[0]

    expect_equal(cost_interval(pair(1, 2, 3, 4)), None)
    expect_equal(cost_interval(pair(2, 2, 2, 2, 2)), (2.0, 2.0))
    spread = cost_interval(pair(1, 2, 3, 4, 5)) or ()
    expect_equal([round(end, 2) for end in spread], [1.88, 4.78])


def test_the_chart_says_why_a_large_sample_is_provisional() -> None:
    thin = make_pairs(
        *large_sample(20), make_row(effort="medium", spend_low_usd=1, spend_high_usd=1)
    )
    large = make_pairs(*large_sample(20), *large_sample(1, effort="medium"))
    expect_in("$20.00 (only small samples dominate it)", draw(points(thin), WINDOWS))
    expect_in("$1.00 (provisional)", draw(points(thin), WINDOWS))
    expect_not_in("(provisional)", draw(points(large), WINDOWS))
