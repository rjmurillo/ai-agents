"""Tests for the count rule (rule 2) in evals/workflow_value/wv_score.py.

The rule applies to a cell where exactly one arm is below the floor. A two-sided Fisher exact
test must give a p-value under `count_alpha`. Then the low arm loses when it has zero accepted
outcomes or when the ratio is outside the band against it. Every other case is `no reading`.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import wv_score as ws
from tests.evals.workflow_value_score_support import tc
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from evals.workflow_value.wv_types import Doc

FLOOR20 = ws.Band(0.8, 1.25, min_accepted=20)
TRACKS = ["t1", "t2"]


# ------------------------------------------------------------- fisher_exact


@pytest.mark.parametrize(
    ("first", "second", "expected"),
    [
        ((1, 9), (11, 3), 0.002759),
        ((0, 50), (20, 30), 1.76e-07),
        ((15, 35), (30, 20), 0.004635),
        ((19, 31), (21, 29), 0.838),
    ],
)
def test_fisher_exact_reference_values(
    first: tuple[int, int], second: tuple[int, int], expected: float
) -> None:
    verify_equal(ws.fisher_exact(first, second), pytest.approx(expected, rel=2e-2))
    verify_equal(ws.fisher_exact(first, second), ws.fisher_exact(second, first))


def test_fisher_exact_is_the_same_when_the_pairs_swap_places() -> None:
    verify_equal(ws.fisher_exact((3, 17), (9, 11)), ws.fisher_exact((9, 11), (3, 17)))


@pytest.mark.parametrize(
    ("first", "second"), [((0, 0), (3, 4)), ((5, 0), (3, 0)), ((0, 5), (0, 3)), ((2, 3), (0, 0))]
)
def test_fisher_exact_with_a_zero_margin_is_one(
    first: tuple[int, int], second: tuple[int, int]
) -> None:
    verify_equal(ws.fisher_exact(first, second), 1.0)


# ------------------------------------------------------------- the count rule


def _read(arm: ws.TrackCost, base: ws.TrackCost, band: ws.Band = FLOOR20) -> ws.Reading:
    return ws.read_pair(arm, base, band, "judged")


def test_a_low_arm_with_a_large_gap_in_counts_and_a_ratio_against_it_loses() -> None:
    # 10 of 150 against 140 of 150 with the same tokens per run: the ratio is 14.
    reading = _read(tc(10, 15000, runs=150), tc(140, 15000, runs=150))
    verify_equal(reading.verdict, ws.LOSES)
    verify(reading.note.startswith("count rule:"), reading.note)
    verify_equal(reading.ratio, pytest.approx(14.0))


def test_a_low_base_with_a_large_gap_in_counts_and_a_ratio_against_it_makes_the_arm_win() -> None:
    # 45 of 50 against 10 of 50 with the same total tokens: arm CPAO is 2000 / 45, base is 200.
    reading = _read(tc(45, 9000, runs=50), tc(10, 9000, runs=50))
    verify_equal(reading.verdict, ws.WINS)
    verify(reading.note.startswith("count rule:"), reading.note)
    verify_equal(reading.ratio, pytest.approx(10 / 45))


def test_a_gap_in_counts_without_a_ratio_outside_the_band_is_no_reading() -> None:
    # 45 of 50 against 10 of 50, and the arm costs 5 times more in total: the ratio is about 1.1.
    reading = _read(tc(45, 45000, runs=50), tc(10, 9000, runs=50))
    verify_equal(reading.verdict, ws.NO_READING)
    verify(reading.ratio is None)


def test_the_verdict_cannot_favor_the_arm_with_fewer_accepted_outcomes() -> None:
    # 10 of 50 with a small cost against 40 of 50 with a large cost: the ratio is under lo.
    arm, base = tc(10, 1000, runs=50), tc(40, 400000, runs=50)
    verify(FLOOR20.lo > 1000 / 10 / (400000 / 40))
    verify_equal(_read(arm, base).verdict, ws.NO_READING)
    verify_equal(_read(base, arm).verdict, ws.NO_READING)


def test_the_count_rule_needs_a_p_value_under_count_alpha() -> None:
    # 15 of 50 against 30 of 50 has p of about 0.0046: not under 0.001, under 0.01.
    arm, base = tc(15, 150000, runs=50), tc(30, 3000, runs=50)
    verify_equal(_read(arm, base).verdict, ws.NO_READING)
    loose = ws.Band(0.8, 1.25, min_accepted=20, count_alpha=0.01)
    reading = _read(arm, base, loose)
    verify_equal(reading.verdict, ws.LOSES)
    verify(reading.note.startswith("count rule:"), reading.note)


def test_both_arms_below_the_floor_are_no_reading() -> None:
    reading = _read(tc(10, 1000, runs=50), tc(5, 5000, runs=50))
    verify_equal(reading.verdict, ws.NO_READING)
    verify(reading.ratio is None)


def test_both_arms_at_the_floor_read_the_plain_ratio() -> None:
    reading = _read(tc(20, 4000, runs=50), tc(20, 20000, runs=50))
    verify_equal(reading.verdict, ws.WINS)
    verify_equal(reading.ratio, pytest.approx(0.2))
    verify_equal(_read(tc(20, 20000, runs=50), tc(20, 20000, runs=50)).verdict, ws.TIES)


# ------------------------------------------------------------- Band and band_of


@pytest.mark.parametrize("alpha", [0, 0.0, 1, 1.0])
def test_band_refuses_a_count_alpha_of_zero_and_of_one(alpha: float) -> None:
    with pytest.raises(ValueError, match="count_alpha"):
        ws.Band(0.8, 1.25, 1, alpha)


def test_band_count_alpha_defaults_to_one_in_a_thousand() -> None:
    verify_equal(ws.Band(0.8, 1.25).count_alpha, 0.001)


def test_band_of_reads_count_alpha_and_needs_it() -> None:
    band = ws.band_of({"band": {"lo": 0.6, "hi": 1.667, "min_accepted": 20, "count_alpha": 0.01}})
    verify_equal((band.min_accepted, band.count_alpha), (20, 0.01))
    with pytest.raises(KeyError):
        ws.band_of({"band": {"lo": 0.6, "hi": 1.667, "min_accepted": 20}})


# ------------------------------------------------------------- A/A control


def test_aa_control_does_not_hold_when_a_track_reads_loses_by_the_count_rule() -> None:
    costs: dict[ws.Key, ws.TrackCost] = {
        ("claude", "base", "t1"): tc(20, 2000, runs=50),
        ("claude", "aa", "t1"): tc(20, 2000, runs=50),
        ("claude", "base", "t2"): tc(20, 2000, runs=50),
        ("claude", "aa", "t2"): tc(0, 100, runs=50),
    }
    result: Doc = ws.aa_control(costs, "claude", ("aa", "base"), ws.Rule(FLOOR20, "judged"), TRACKS)
    verify_equal(result["holds"], expected=False)
    verify_equal(result["outside"], ["t2"])
    verify_equal(result["readings"]["t2"].verdict, ws.LOSES)
    note = result["readings"]["t2"].note
    verify_equal(note, "count rule: accepted 0 against base 20, floor 20, no quotient")


# ------------------------------------------------------------- the ratio that stands

WIDE20 = ws.Band(0.6, 1.667, min_accepted=20)


def test_count_rule_verdict_carries_the_ratio_of_the_usage_reading_that_gave_it() -> None:
    # 5 of 50 against 40 of 50. Recorded usage: 1400 / 1000 = 1.4, inside the band, no reading.
    # Arm usage high: 1800 / 1000 = 1.8, outside the band against the low arm: loses.
    reading = ws.read_pair(tc(5, 7000, 9000, 1, runs=50), tc(40, 40000, runs=50), WIDE20, "judged")
    verify_equal((reading.verdict, reading.flagged), (ws.LOSES, True))
    verify_equal(reading.ratio, pytest.approx(1.8))
    usage = "runs without a usage record change the reading; the less favorable one stands"
    verify_equal(reading.note, f"count rule: accepted 5 against base 40, floor 20; {usage}")


def test_count_rule_verdict_under_every_usage_reading_keeps_the_recorded_ratio() -> None:
    reading = ws.read_pair(tc(5, 9000, 9500, 1, runs=50), tc(40, 40000, runs=50), WIDE20, "judged")
    verify_equal((reading.verdict, reading.flagged), (ws.LOSES, False))
    verify_equal(reading.ratio, pytest.approx(1.8))
    verify_equal(reading.note, "count rule: accepted 5 against base 40, floor 20")


def test_both_arms_below_the_floor_give_no_reading_when_the_counts_differ_beyond_noise() -> None:
    # 0 of 50 against 19 of 50: the Fisher p is far under count_alpha. Rule 1 comes first.
    verify(ws.fisher_exact((0, 50), (19, 31)) < WIDE20.count_alpha)
    for arm, base in (
        (tc(0, 10, runs=50), tc(19, 1900, runs=50)),
        (tc(19, 10, runs=50), tc(0, 9, runs=50)),
    ):
        reading = ws.read_pair(arm, base, WIDE20, "judged")
        verify_equal((reading.verdict, reading.ratio), (ws.NO_READING, None))
