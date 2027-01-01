"""A worker route may switch to medium effort only when every part of the rule holds."""

from __future__ import annotations

import json
from fractions import Fraction
from math import comb
from typing import TYPE_CHECKING

import pytest

from scripts.factory.model_frontier import ROUTER, main
from scripts.factory.model_frontier_switch import (
    MAX_RATE_DROP,
    MIN_RUNS,
    switch_table,
    switch_verdict,
)
from tests.factory.model_frontier_helpers import (
    make_pairs,
    make_route,
    make_row,
    router_root,
    table_cells,
)
from tests.lib.expectations import expect_equal, expect_in

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.factory.loop_core import Json, JsonObject

NONE = "- **Worker routes that may switch from high to medium.** None."
WORKER = "- **Worker routes that may switch from high to medium.** `worker`."
RATE = "the accepted rate drops too much"


def _runs(effort: str, usd: float, count: int = 30, **changes: Json) -> list[JsonObject]:
    row = make_row(effort=effort, **{"spend_low_usd": usd, "spend_high_usd": usd, **changes})
    return [row] * count


def _lost(effort: str, count: int = 1) -> list[JsonObject]:
    return _runs(effort, 0.01, count, merged=0, closed=1)


def _answer(*rows: JsonObject, name: str = "worker", effort: str = "high") -> tuple[str, str]:
    routes, found = [make_route(name, effort)], make_pairs(*rows)
    return switch_verdict(routes, found), table_cells(switch_table(routes, found))[0][-1].strip()


@pytest.mark.parametrize(("high", "medium"), [(20, 15), (0.36, 0.27)], ids=["plain", "float"])
def test_a_route_that_meets_every_part_is_named(high: float, medium: float) -> None:
    expect_equal(_answer(*_runs("high", high), *_runs("medium", medium)), (WORKER, "**Yes**"))


@pytest.mark.parametrize(
    ("high", "medium", "reason"),
    [
        (_runs("high", 20, 29), _runs("medium", 15), "29 of 30 runs at high"),
        (_runs("high", 20), _runs("medium", 15, 29), "29 of 30 runs at medium"),
        (_runs("high", 20), _runs("medium", 15.01), "the saving is too small"),
        (_runs("high", 20), [*_runs("medium", 5), *_lost("medium")], RATE),
        (_runs("high", 20), _lost("medium", 30), f"{RATE}; no merged PR at medium"),
        (_lost("high", 30), _runs("medium", 5), "no merged PR at high"),
        (_runs("high", 20), [], "0 of 30 runs at medium; no merged PR at medium"),
    ],
    ids=["runs at high", "runs at medium", "cost", "rate", "all lost", "no base", "no medium"],
)
def test_one_missing_part_stops_the_switch(
    high: list[JsonObject], medium: list[JsonObject], reason: str
) -> None:
    expect_equal(_answer(*high, *medium), (NONE, f"No: {reason}"))


@pytest.mark.parametrize(("lost", "text"), [(20, WORKER), (21, NONE)])
def test_a_drop_of_two_points_is_the_limit(lost: int, text: str) -> None:
    rows = [*_runs("high", 20), *_runs("medium", 5, 1000 - lost), *_lost("medium", lost)]
    expect_equal(_answer(*rows)[0], text)


def test_the_page_states_how_often_30_runs_mislead() -> None:
    def chances(rate: float) -> list[float]:
        return [
            comb(MIN_RUNS, k) * rate**k * (1 - rate) ** (MIN_RUNS - k) for k in range(MIN_RUNS + 1)
        ]

    def holds(medium: float) -> float:
        high, low = chances(0.9), chances(medium)
        pairs = ((k, m) for k in range(MIN_RUNS + 1) for m in range(MIN_RUNS + 1))
        return sum(high[k] * low[m] for k, m in pairs if Fraction(k - m, MIN_RUNS) <= MAX_RATE_DROP)

    page = " ".join((ROUTER / "FRONTIER.md").read_text(encoding="utf-8").split())
    expect_in(f"part 2 still fails {1 - holds(0.9):.0%}".replace("%", " times in 100"), page)
    expect_in(f"part 2 still holds {holds(0.8):.0%}".replace("%", " times in 100"), page)


def test_the_rate_counts_runs_and_not_prs() -> None:
    many = _runs("medium", 5, 1, merged=72)
    rows = [*_runs("high", 20), *_runs("medium", 5, 28), *many, *_lost("medium")]
    expect_equal(_answer(*rows), (NONE, f"No: {RATE}"))


@pytest.mark.parametrize(("high", "medium"), [((15, 30), (15, 15)), ((20, 20), (10, 20))])
def test_an_uncertain_price_counts_against_the_switch(
    high: tuple[int, int], medium: tuple[int, int]
) -> None:
    rows = _runs("high", high[1], spend_low_usd=high[0])
    rows += _runs("medium", medium[1], spend_low_usd=medium[0])
    expect_equal(_answer(*rows)[1], "No: the saving is too small")


@pytest.mark.parametrize(
    ("field", "value"),
    [("window", "earlier"), ("task_class", "other"), ("status", "took_over_pr")],
)
def test_only_counted_worker_runs_of_the_current_window_count(field: str, value: str) -> None:
    good = [{**row, field: value} for row in [*_runs("high", 20), *_runs("medium", 5)]]
    runs = "0 of 30 runs at high; 0 of 30 runs at medium"
    reason = f"No: {runs}; no merged PR at high; no merged PR at medium"
    expect_equal(_answer(*good), (NONE, reason))


@pytest.mark.parametrize(
    ("name", "effort", "reason"),
    [
        ("worker_harder", "high", "harder tasks stay at high"),
        ("worker_takeover", "high", "harder tasks stay at high"),
        ("worker", "medium", "not at high now"),
    ],
)
def test_a_route_outside_the_rule_is_never_named(name: str, effort: str, reason: str) -> None:
    rows = [*_runs("high", 20), *_runs("medium", 5)]
    expect_equal(_answer(*rows, name=name, effort=effort), (NONE, f"No: {reason}"))


def test_a_route_with_another_outcome_is_never_named() -> None:
    found = make_pairs(*_runs("high", 20), *_runs("medium", 5))
    expect_equal(switch_verdict([make_route(outcome="x")], found), NONE)


def test_the_verdict_names_every_route_that_passes() -> None:
    found = make_pairs(*_runs("high", 20), *_runs("medium", 5))
    text = switch_verdict([make_route(), make_route("worker_fallback")], found)
    expect_in("`worker`, `worker_fallback`.", text)


def test_the_table_shows_the_numbers_of_the_worker_routes_only() -> None:
    routes = [make_route("judge"), make_route("worker_fallback")]
    found = make_pairs(*_runs("high", 20, 50), *_runs("medium", 10, 49, merged=2), *_lost("medium"))
    row = ("`worker_fallback`, `claude-opus-5-6`", "50 and 50", "2.00", "20.00 and 5.00")
    expect_equal(table_cells(switch_table(routes, found)), [[*row, "75.00", "**Yes**"]])


def test_the_page_holds_the_rule_its_owner_and_its_limits() -> None:
    page = " ".join((ROUTER / "FRONTIER.md").read_text(encoding="utf-8").split())
    for part in (
        "- **Worker routes that may switch from high to medium.** ",
        "### Switch from high to medium ",
        "June, who owns the router policy, set this rule on 2027-01-01.",
        "has 30 or more completed runs.",
        "drops by 2 percentage points or less.",
        "drops by 25% or more.",
        "So `worker_harder` never qualifies.",
        "**A run** is a counted delivery of the class `worker`.",
        "June has not confirmed the reading yet.",
        "Nobody assigned this work at random",
        "Its section 9.5",
    ):
        expect_in(part, page)


def test_a_route_that_may_switch_keeps_its_saved_pick(tmp_path: Path) -> None:
    rows = [*_runs("high", 20), *_runs("medium", 5)]
    root = router_root(tmp_path, "\n".join(json.dumps(row) for row in rows))
    before = (root / "router.yaml").read_bytes()
    expect_equal(main(["--root", str(root)]), 0)
    expect_in(WORKER, (root / "FRONTIER.md").read_text(encoding="utf-8"))
    expect_equal((root / "router.yaml").read_bytes(), before)
