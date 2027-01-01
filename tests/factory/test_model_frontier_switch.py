"""A worker route may switch to medium effort only when every part of the rule holds."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from scripts.factory.model_frontier import ROUTER
from scripts.factory.model_frontier_switch import switch_table, switch_verdict
from tests.factory.model_frontier_helpers import make_pairs, make_route, make_row, table_cells
from tests.lib.expectations import expect_equal, expect_in

if TYPE_CHECKING:
    from scripts.factory.loop_core import JsonObject

NONE = "- **Worker routes that may switch from high to medium.** None."
WORKER = "- **Worker routes that may switch from high to medium.** `worker`."


def _runs(effort: str, usd: float, count: int = 30, **changes: int | str) -> list[JsonObject]:
    row = make_row(effort=effort, spend_low_usd=usd, spend_high_usd=usd, **changes)
    return [row] * count


def _answer(*rows: JsonObject, name: str = "worker", effort: str = "high") -> tuple[str, str]:
    routes, found = [make_route(name, effort)], make_pairs(*rows)
    return switch_verdict(routes, found), table_cells(switch_table(routes, found))[0][-1].strip()


def test_a_route_that_meets_every_part_is_named() -> None:
    expect_equal(_answer(*_runs("high", 20), *_runs("medium", 15)), (WORKER, "**Yes**"))


@pytest.mark.parametrize(
    ("high", "medium", "reason"),
    [
        (_runs("high", 20, 29), _runs("medium", 15), "29 of 30 runs at high"),
        (_runs("high", 20), _runs("medium", 15, 29), "29 of 30 runs at medium"),
        (_runs("high", 20), _runs("medium", 15.1), "the saving is too small"),
        (
            _runs("high", 20),
            [*_runs("medium", 5), *_runs("medium", 5, 1, merged=0, closed=1)],
            "the accepted rate drops too much",
        ),
    ],
    ids=["runs at high", "runs at medium", "cost", "rate"],
)
def test_one_missing_part_stops_the_switch(
    high: list[JsonObject], medium: list[JsonObject], reason: str
) -> None:
    expect_equal(_answer(*high, *medium), (NONE, f"No: {reason}"))


@pytest.mark.parametrize(("merged", "text"), [(49, WORKER), (48, NONE)])
def test_a_drop_of_two_points_is_the_limit(merged: int, text: str) -> None:
    lost = _runs("medium", 5, 50 - merged, merged=0, closed=1)
    expect_equal(_answer(*_runs("high", 20, 50), *_runs("medium", 5, merged), *lost)[0], text)


def test_an_uncertain_price_counts_against_the_switch() -> None:
    wide = [{**row, "spend_low_usd": 15.0} for row in _runs("high", 30)]
    expect_equal(_answer(*wide, *_runs("medium", 15))[1], "No: the saving is too small")


def test_the_two_levels_must_share_a_window() -> None:
    earlier = _runs("medium", 5, window="earlier")
    expect_equal(_answer(*_runs("high", 20), *earlier), (NONE, "No: one level has no merged PR"))


@pytest.mark.parametrize(
    ("name", "effort", "reason"),
    [
        ("worker_harder", "high", "harder tasks stay at high"),
        ("worker", "medium", "not at high now"),
    ],
)
def test_a_route_outside_the_rule_is_never_named(name: str, effort: str, reason: str) -> None:
    rows = [*_runs("high", 20), *_runs("medium", 5)]
    expect_equal(_answer(*rows, name=name, effort=effort), (NONE, f"No: {reason}"))


def test_only_worker_routes_are_in_the_table() -> None:
    routes = [make_route("judge"), make_route("worker_fallback")]
    rows = table_cells(switch_table(routes, make_pairs(make_row())))
    expect_equal([row[0] for row in rows], ["`worker_fallback`, `claude-opus-5-6`"])


def test_the_page_holds_the_rule() -> None:
    page = (ROUTER / "FRONTIER.md").read_text(encoding="utf-8")
    expect_in("- **Worker routes that may switch from high to medium.** ", page)
    expect_in("### Switch from high to medium\n", page)
