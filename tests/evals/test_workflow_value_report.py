"""Tests for evals/workflow_value/wv_report.py: table cells, CSV, render, main."""

from __future__ import annotations

from typing import TYPE_CHECKING

from evals.workflow_value import wv_report_cost as wco
from evals.workflow_value import wv_report_tables as wt
from evals.workflow_value import wv_score as score
from tests.evals.workflow_value_report_support import (
    HARNESSES,
    body,
    cells,
    gcells,
    row,
    tcost,
    tt,
)
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from evals.workflow_value.wv_types import Json


def test_cpao_cell_shows_total_accepted_and_quotient_with_separators():
    verify_equal(wco.cpao_cell(tcost(2, 1_234_566)), "1,234,566 / 2 = 617,283")


def test_cpao_cell_zero_accepted_says_no_quotient_and_divides_nothing():
    cell = wco.cpao_cell(tcost(0, 10_000))
    verify_equal(cell, "10,000 tokens, 0 accepted: no quotient")
    verify("/" not in cell)
    verify("=" not in cell)


def test_dollar_cell_variants():
    verify_equal(wco.dollar_cell(tcost(4, 1, dollars=1.5)), "$1.50 / 4 = $0.375")
    verify_equal(wco.dollar_cell(tcost(0, 1, dollars=2.0)), "$2.00, 0 accepted: no quotient")
    verify_equal(wco.dollar_cell(tcost(1, 1, dollars=None)), "NOT MEASURED")


def test_num_and_table_helpers():
    verify_equal(wt.num(None), "n/a")
    verify_equal(wt.num(1234567), "1,234,567")
    verify_equal(wt.num(2.5, 1), "2.5")
    verify_equal(wt.table(["A", "B"], [["1", "2"]]), "| A | B |\n|---|---|\n| 1 | 2 |")


def test_track_table_rows_ratio_and_verdict():
    rows = [row(), row(arm="toolkit", tokens=500, cost_usd=0.4)]
    costs = score.track_costs(rows, "judged")
    text = wco.track_table(gcells(costs), "claude", ["base", "toolkit", "lean"])
    data = body(text)
    verify_equal(len(data), 2)  # lean has no runs, so no row
    verify_equal(data[0], [
        "t1", "base", "1", "1", "1,000 / 1 = 1,000", "1.000", "baseline", "n/a",
        "$1.00 / 1 = $1.000", "1.000", "0 of 1", "0", "10", "0",
    ])  # fmt: skip
    verify_equal(data[1][:10], [
        "t1", "toolkit", "1", "1", "500 / 1 = 500", "0.500", "wins", "n/a", "$0.40 / 1 = $0.400",
        "0.400",
    ])  # fmt: skip
    verify("Ratio to base" in text.splitlines()[0])


def test_dollar_ratio_needs_a_quotient_on_both_sides():
    verify_equal(wco.dollar_ratio(tcost(2, 1, dollars=3.0), tcost(1, 1, dollars=1.0)), "1.500")
    verify_equal(wco.dollar_ratio(tcost(2, 1, dollars=3.0), None), "n/a")
    verify_equal(wco.dollar_ratio(tcost(0, 1, dollars=3.0), tcost(1, 1, dollars=1.0)), "n/a")
    verify_equal(wco.dollar_ratio(tcost(2, 1, dollars=3.0), tcost(0, 1, dollars=1.0)), "n/a")
    verify_equal(wco.dollar_ratio(tcost(2, 1, dollars=None), tcost(1, 1, dollars=1.0)), "n/a")
    verify_equal(wco.dollar_ratio(tcost(2, 1, dollars=3.0), tcost(1, 1, dollars=0.0)), "n/a")


def test_track_table_zero_accepted_arm_has_no_ratio():
    rows = [row(), row(arm="toolkit", tokens=50, cost_usd=0.4, accepted=False)]
    data = tt(rows, ["base", "toolkit"])
    verify_equal(
        data[1][4:9],
        [
            "50 tokens, 0 accepted: no quotient",
            "n/a",
            "no reading",
            "n/a",
            "$0.40, 0 accepted: no quotient",
        ],
    )


def test_track_table_flags_reading_that_depends_on_missing_usage():
    rows = [
        row(),
        row(arm="toolkit", rep=1, tokens=700),
        row(arm="toolkit", rep=2, tokens=None, accepted=False),
    ]
    data = tt(rows, ["base", "toolkit"])
    verify_equal(data[1][5:7], ["0.700", "loses (flagged)"])
    verify_equal(data[1][-1], "1")


def test_track_table_only_lists_the_named_harness():
    rows = [row(), row(harness="codex", tokens=5)]
    data = tt(rows, ["base"], "codex")
    verify_equal([r[4] for r in data], ["5 / 1 = 5"])


def _two_harness_costs() -> Json:
    rows = [
        row(),
        row(arm="toolkit", tokens=500),
        row(arm="lean", tokens=2000, accepted=False),
        row(track="t2"),
        row(track="t2", arm="toolkit", tokens=1000),
        row(harness="codex"),
        row(harness="codex", arm="toolkit", tokens=1500),
    ]
    return score.track_costs(rows, "judged")


def test_verdict_table_one_column_per_harness_with_not_run():
    text = wco.verdict_table(gcells(_two_harness_costs(), ("t1", "t2")), HARNESSES, "toolkit")
    lines = text.splitlines()
    verify_equal(cells(lines[0]), ["Track", "claude", "codex"])
    verify_equal(cells(lines[2]), [
        "t1", "toolkit wins (ratio 0.500)", "toolkit loses (ratio 1.500)",
    ])  # fmt: skip
    verify_equal(cells(lines[3]), ["t2", "toolkit ties (ratio 1.000)", "not run"])


def test_verdict_table_harness_without_arm_is_not_a_column():
    text = wco.verdict_table(gcells(_two_harness_costs(), ("t1", "t2")), HARNESSES, "lean")
    verify_equal(cells(text.splitlines()[0]), ["Track", "claude"])
    verify("codex" not in text)
    verify_equal(
        cells(text.splitlines()[2])[1],
        "lean no reading (no quotient) no reading: accepted 0 against base 1, floor 1",
    )


def test_aa_table_inside_band_holds():
    rows = [row(), row(arm="aa", tokens=1100)]
    cell = gcells(score.track_costs(rows, "judged"))
    text = wco.aa_table(cell, "claude")
    verify_equal(cell.aa["claude"]["holds"], expected=True)
    verify_equal(body(text), [["t1", "1,000 / 1 = 1,000", "1,100 / 1 = 1,100", "1.100", "inside"]])
    verify("band 0.8, 1.25" in text.splitlines()[0])


def test_aa_table_outside_band_does_not_hold():
    rows = [row(), row(arm="aa", tokens=2000), row(track="t2"), row(track="t2", arm="aa")]
    cell = gcells(score.track_costs(rows, "judged"), ("t1", "t2"))
    text = wco.aa_table(cell, "claude")
    verify_equal(cell.aa["claude"]["holds"], expected=False)
    verify_equal(
        [(r[0], r[3], r[4]) for r in body(text)],
        [("t1", "2.000", "outside"), ("t2", "1.000", "inside")],
    )


def test_aa_table_zero_accepted_reads_no_reading():
    rows = [row(accepted=False), row(arm="aa", accepted=False)]
    cell = gcells(score.track_costs(rows, "judged"))
    text = wco.aa_table(cell, "claude")
    verify_equal(
        body(text)[0][3:], ["no quotient", "no reading: accepted 0 against base 0, floor 1"]
    )
    verify_equal(cell.aa["claude"]["no_reading"], ["t1"])
