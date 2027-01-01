"""The tables show every number, and an unknown value stays unknown."""

from __future__ import annotations

import csv
import io
import json
from typing import TYPE_CHECKING

from scripts.factory.model_frontier import points
from scripts.factory.model_frontier_report import (
    COLUMNS,
    coverage_table,
    no_outcome_table,
    pairs_csv,
    result_table,
    scope_table,
)
from scripts.factory.model_frontier_rows import load
from tests.factory.model_frontier_helpers import (
    NO_SPEND,
    OPUS,
    large_sample,
    make_pairs,
    make_row,
    table_cells,
)
from tests.lib.expectations import expect, expect_equal, expect_in

if TYPE_CHECKING:
    from scripts.factory.loop_core import Json


def test_spend_with_no_pr_stays_out_of_the_cost_and_in_its_own_column() -> None:
    found = make_pairs(
        make_row(), make_row(status="no_pr", merged=0, spend_low_usd=5, spend_high_usd=5)
    )
    expect_equal((found[0].high, found[0].rate), (10.0, 1.0))
    expect_in("| **10.00** | sample too small | 15.00 |", result_table(found))


def test_a_missing_interval_gives_its_own_reason() -> None:
    closed = [make_row(merged=0, closed=9) for _ in range(9)]
    found = make_pairs(make_row(merged=30), *closed)
    expect(not found[0].small_sample, "the sample must be large")
    expect_in("| one delivery holds every merge or all spend |", result_table(found))


def test_a_mixed_route_gives_its_pairs_their_runs_but_no_result() -> None:
    leads: Json = [[OPUS, "high", 3], ["gpt-6.3-astra", "low", 1]]
    mixed = make_row(model="mixed", effort="mixed", status="mixed_route", runs=4, led_by=leads)
    found = make_pairs(make_row(), mixed)
    expect_equal(
        [(p.effort, p.merged, len(p.mixed)) for p in found], [("high", 1, 1), ("low", 0, 1)]
    )
    expect_equal(
        table_cells(no_outcome_table(found)),
        [
            [
                "Current",
                "GPT-6.3-astra / low",
                "0",
                "1",
                "not separable",
                "More than one model or thinking level led the work",
            ]
        ],
    )


def test_a_pair_with_zero_merged_prs_has_no_price_and_no_point() -> None:
    found = make_pairs(make_row(merged=0, closed=2))
    expect_equal(
        (points(found), table_cells(result_table(found)), table_cells(scope_table(found))),
        ([], [], []),
    )
    expect_equal(
        table_cells(no_outcome_table(found)),
        [["Current", "Opus 5.6 / high", "2", "0", "10.00", "No decided PR merged"]],
    )


def test_an_unknown_spend_shows_beside_the_known_spend() -> None:
    known = make_row(status="no_pr", merged=0)
    gap = make_row(status="partial_usage", merged=0, **NO_SPEND)
    for rows, cell in (((known, gap), "10.00 and 1 unknown"), ((gap,), "unknown")):
        expect_equal(table_cells(no_outcome_table(make_pairs(*rows)))[0][4], cell)


def test_the_coverage_adds_every_count_by_window_and_group() -> None:
    rows = [
        make_row(closed=2, open=3),
        make_row(),
        make_row(window="earlier", status="partial_usage", **NO_SPEND),
    ]
    first, second = table_cells(coverage_table(load("\n".join(map(json.dumps, rows)))))
    expect_equal((first[0], first[2:]), ("Current", ["2", "4", "2", "2", "3", "20.00"]))
    expect_equal((second[0], second[2:]), ("Earlier", ["1", "2", "1", "0", "0", "unknown"]))


def test_the_repository_table_splits_a_pair_and_marks_a_small_part() -> None:
    both = make_row(scope="mixed", public_prs=[8], merged=2, closed=1)
    found = make_pairs(*large_sample(20), both, make_row(window="earlier"))
    expect_equal(
        [row[1:] for row in table_cells(scope_table(found))],
        [["private", "10", "30", "20.00", "large"], ["both", "1", "2", "5.00", "small"]],
    )


def test_the_dataset_leaves_an_unknown_value_empty() -> None:
    text = pairs_csv(
        make_pairs(
            make_row(merged=0, closed=2),
            make_row(effort="low", status="partial_usage", merged=0, **NO_SPEND),
        )
    )
    rows = {row["thinking_level"]: row for row in csv.DictReader(io.StringIO(text))}
    expect_equal(tuple(rows["high"]), COLUMNS)
    closed, partial = rows["high"], rows["low"]
    expect_equal((closed["success_rate"], closed["cost_per_accepted_high_usd"]), ("0.0000", ""))
    expect_equal((closed["spend_high_usd"], closed["position"]), ("10.0000", "no outcome"))
    expect_equal((partial["success_rate"], partial["other_spend_high_usd"]), ("", ""))
    expect_equal(partial["other_deliveries_unknown_spend"], "1")
