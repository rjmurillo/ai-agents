"""Each factory route gets the position that the data supports."""

from __future__ import annotations

import pytest
import yaml

from scripts.factory.model_frontier import ROUTER
from scripts.factory.model_frontier_routes import (
    Route,
    read_routes,
    route_row,
    route_table,
    verdict,
)
from tests.factory.model_frontier_helpers import (
    MEDIUM,
    large_sample,
    make_pairs,
    make_route,
    make_row,
)
from tests.lib.expectations import expect_equal, expect_in


def test_a_route_row_gives_the_position_the_class_and_the_better_pairs() -> None:
    other = make_row(effort="medium", task_class="other", spend_low_usd=1, spend_high_usd=1)
    found = make_pairs(*large_sample(20), {**large_sample(20)[0], "task_class": "other"}, other)
    row = route_row(make_route("worker_harder"), found)
    expect_equal(
        row[2:],
        (
            "Dominated, provisional: only small samples dominate it",
            "33 of 33, current",
            30,
            "20.00",
            "5",
            f"{MEDIUM} (1 merged)",
        ),
    )
    text = verdict(
        [make_route(), make_route("worker_harder"), make_route("judge", outcome="x")], found
    )
    dominated = f"current window, by {MEDIUM} (provisional: only small samples dominate it)."
    expect_in(f"routes.**\n  - `worker`, Opus 5.6 / high, {dominated}\n  - `worker_harder`, ", text)
    expect_in("- **Frontier, earlier window.** None.", text)
    expect_in("- **Routes not measured.** `judge`.", text)


@pytest.mark.parametrize(
    ("route", "position", "cost"),
    [
        (make_route(), "No accepted outcome", "undefined"),
        (make_route(effort="low"), "Not measured: no counted delivery used it", ""),
        (make_route(outcome="x"), "Not measured: `x` is not a merged PR", ""),
    ],
    ids=["zero merges", "no PR", "other outcome"],
)
def test_a_route_row_says_what_is_missing(route: Route, position: str, cost: str) -> None:
    found = make_pairs(
        make_row(merged=0, closed=2), make_row(effort="low", status="no_pr", merged=0)
    )
    row = route_row(route, found)
    expect_equal((row[2], row[5]), (position, cost))
    expect_in("- **Dominated current routes.** None.", verdict([route], found))


def test_every_current_route_gets_one_row() -> None:
    config = yaml.safe_load((ROUTER / "router.yaml").read_text(encoding="utf-8"))
    document = (ROUTER / "FRONTIER.md").read_text(encoding="utf-8")
    for name in config["routes"]:
        expect_equal(document.count(f"| `{name}` |"), 1)
    expect_equal(route_table(read_routes(config), []).count("Not measured"), len(config["routes"]))
