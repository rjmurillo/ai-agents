"""Tests for the registered rules in evals/workflow_value/wv_score.py.

R-VERDICT (floor, no reading), the A/A control, R-COVERAGE slots, R-COST discarded
attempts, and the one-rule resampling. Expected values are worked by hand.
"""

from __future__ import annotations

import pytest

from evals.workflow_value import wv_resample as wr
from evals.workflow_value import wv_score as ws
from tests.evals.workflow_value_score_support import BAND, row, tc
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

FLOOR5 = ws.Band(0.8, 1.25, min_accepted=5)
DRAWS = 40


def _verdict(arm: ws.TrackCost, base: ws.TrackCost, band: ws.Band = BAND) -> str:
    return ws.read_pair(arm, base, band, "judged").verdict


# ------------------------------------------------------------- Band


def test_band_min_accepted_defaults_to_one_and_must_be_positive() -> None:
    verify_equal(ws.Band(0.8, 1.25).min_accepted, 1)
    verify_equal(ws.Band(0.8, 1.25, 5).min_accepted, 5)
    with pytest.raises(ValueError, match="min_accepted"):
        ws.Band(0.8, 1.25, 0)


# ------------------------------------------------------------- R-VERDICT


def test_rule1_both_below_the_floor_is_no_reading_and_the_note_names_the_counts() -> None:
    reading = ws.read_pair(tc(3, 300), tc(4, 400), FLOOR5, "judged")
    verify_equal(reading.verdict, ws.NO_READING)
    verify(reading.ratio is None)
    verify("accepted 3 against base 4" in reading.note, reading.note)
    verify("floor 5" in reading.note, reading.note)


def test_rule1_floor_one_makes_two_zero_cells_no_reading() -> None:
    reading = ws.read_pair(tc(0, 10), tc(0, 20), BAND, "judged")
    verify_equal(reading.verdict, ws.NO_READING)
    verify("accepted 0 against base 0" in reading.note, reading.note)


def test_rule2_arm_zero_loses_when_base_reaches_the_floor_and_the_counts_differ() -> None:
    verify_equal(_verdict(tc(0, 10, runs=50), tc(20, 1000, runs=50), FLOOR5), ws.LOSES)
    verify_equal(_verdict(tc(0, 10, runs=50), tc(20, 1000, runs=50), BAND), ws.LOSES)


def test_rule2_arm_zero_in_a_small_cell_is_no_reading() -> None:
    # 0 of 5 against 5 of 5 with floor 1: the Fisher p is about 0.008.
    verify_equal(_verdict(tc(0, 10, runs=5), tc(5, 1000, runs=5), BAND), ws.NO_READING)


def test_rule2_arm_zero_with_base_just_under_the_floor_is_no_reading() -> None:
    verify_equal(_verdict(tc(0, 10), tc(4, 1000), FLOOR5), ws.NO_READING)


def test_rule3_base_zero_wins_when_arm_reaches_the_floor_and_the_counts_differ() -> None:
    verify_equal(_verdict(tc(20, 10, runs=50), tc(0, 1000, runs=50), FLOOR5), ws.WINS)
    verify_equal(_verdict(tc(20, 10, runs=50), tc(0, 1000, runs=50), BAND), ws.WINS)


def test_rule3_base_zero_in_a_small_cell_is_no_reading() -> None:
    verify_equal(_verdict(tc(5, 10, runs=5), tc(0, 1000, runs=5), BAND), ws.NO_READING)


def test_rule3_base_zero_with_arm_just_under_the_floor_is_no_reading() -> None:
    verify_equal(_verdict(tc(4, 10), tc(0, 1000), FLOOR5), ws.NO_READING)


@pytest.mark.parametrize(
    ("arm", "base"),
    [
        (tc(1, 0), tc(1, 1000)),
        (tc(1, 1000), tc(1, 0)),
        (tc(1, 0), tc(1, 0)),
        (tc(2, 0, missing=2), tc(1, 1000)),
    ],
)
def test_rule4_a_cost_of_zero_with_accepted_outcomes_is_no_reading(
    arm: ws.TrackCost, base: ws.TrackCost
) -> None:
    reading = ws.read_pair(arm, base, BAND, "judged")
    verify_equal(reading.verdict, ws.NO_READING)
    verify(reading.ratio is None)
    verify("cost of zero" in reading.note, reading.note)


def test_rule4_comes_after_the_count_rule() -> None:
    verify_equal(_verdict(tc(0, 0, runs=50), tc(20, 1000, runs=50)), ws.LOSES)
    verify_equal(_verdict(tc(20, 1000, runs=50), tc(0, 0, runs=50)), ws.WINS)


@pytest.mark.parametrize(
    ("arm_tokens", "verdict"),
    [(800, ws.WINS), (801, ws.TIES), (1249, ws.TIES), (1250, ws.LOSES)],
)
@pytest.mark.parametrize("band", [BAND, FLOOR5])
def test_rule5_ratio_on_each_band_edge(arm_tokens: int, verdict: str, band: ws.Band) -> None:
    accepted = 5
    arm = tc(accepted, arm_tokens * accepted)
    base = tc(accepted, 1000 * accepted)
    verify_equal(_verdict(arm, base, band), verdict)


def test_rule5_floor_one_reads_two_accepted_and_floor_five_does_not() -> None:
    verify_equal(_verdict(tc(2, 1000), tc(2, 1000), BAND), ws.TIES)
    verify_equal(_verdict(tc(2, 1000), tc(2, 1000), FLOOR5), ws.NO_READING)


@pytest.mark.parametrize(
    ("arm", "base"),
    [((3, 1500), (6, 6000)), ((6, 6000), (3, 1500)), ((4, 9000), (5, 1000))],
)
def test_rule4_one_arm_below_the_floor_reads_no_ratio(
    arm: tuple[int, int], base: tuple[int, int]
) -> None:
    reading = ws.read_pair(tc(*arm), tc(*base), FLOOR5, "judged")
    verify_equal(reading.verdict, ws.NO_READING)
    verify_equal(reading.ratio, None)
    verify("floor 5" in reading.note, reading.note)


def test_rule6_both_arms_at_the_floor_read_a_ratio() -> None:
    reading = ws.read_pair(tc(5, 2500), tc(5, 5000), FLOOR5, "judged")
    verify_equal(reading.verdict, ws.WINS)
    verify_equal(reading.ratio, pytest.approx(0.5))


def test_zero_accepted_against_an_arm_below_the_floor_is_no_reading() -> None:
    verify_equal(ws.read_pair(tc(0, 900), tc(4, 900), FLOOR5, "judged").verdict, ws.NO_READING)
    verify_equal(ws.read_pair(tc(4, 900), tc(0, 900), FLOOR5, "judged").verdict, ws.NO_READING)
    arm_zero = ws.read_pair(tc(0, 900, runs=50), tc(20, 900, runs=50), FLOOR5, "judged")
    base_zero = ws.read_pair(tc(20, 900, runs=50), tc(0, 900, runs=50), FLOOR5, "judged")
    verify_equal((arm_zero.verdict, base_zero.verdict), (ws.LOSES, ws.WINS))


def test_no_reading_ranks_below_a_tie_when_usage_readings_differ() -> None:
    # low reading: arm cost 0 reads no reading; imputed high reading: ratio 1.0 ties.
    reading = ws.read_pair(tc(1, 0, high=1000, missing=1), tc(1, 1000), BAND, "judged")
    verify_equal(reading.verdict, ws.NO_READING)
    verify_equal(reading.flagged, expected=True)
    verify("runs without a usage record" in reading.note, reading.note)


def test_loses_stays_the_worst_reading_over_no_reading() -> None:
    reading = ws.read_pair(tc(1, 0, high=2000, missing=1), tc(1, 1000), BAND, "judged")
    verify_equal(reading.verdict, ws.LOSES)


# ------------------------------------------------------------- resampling
POOL = [
    row(rep=1, tokens=100, accepted=True),
    row(rep=2, tokens=300, accepted=True),
    row(rep=3, tokens=None, accepted=True),
    row(rep=4, tokens=200, accepted=False),
    row(rep=5, tokens=50, accepted=True, void="provider error"),
]


def _by_hand(seed: int, size: int) -> list[ws.Reading]:
    """Build each draw with the public Draws, total it with track_costs, read it.

    Returns:
        One reading per draw.
    """
    rng = wr.Draws(seed)
    pool = [(r["tokens"], r["accepted"], bool(r["void"])) for r in POOL]
    out = []
    for _ in range(DRAWS):
        sides = []
        for arm in ("left", "right"):
            group = rng.choices(pool, k=size)
            sides.append(
                [
                    row(arm=arm, rep=i, tokens=t, accepted=a, void=v)
                    for i, (t, a, v) in enumerate(group)
                ]
            )
        costs = ws.track_costs([*sides[0], *sides[1]], "judged")
        out.append(
            ws.read_pair(
                costs["claude", "left", "t1"], costs["claude", "right", "t1"], BAND, "judged"
            )
        )
    return out


def test_aa_spread_ratios_equal_read_pair_on_the_same_draws() -> None:
    hand = _by_hand(seed=5, size=3)
    cell = wr.aa_spread(POOL, size=3, draws=DRAWS, seed=5, acceptance="judged")["t1"]
    ratios = sorted(r.ratio for r in hand if r.ratio is not None)
    verify_equal(cell["ratios"], ratios)
    verify_equal(cell["no_quotient"], DRAWS - len(ratios))
    verify_equal(cell["pool"], len(POOL))
    verify_equal(cell["accepted"], 3)


def test_aa_hold_verdicts_equal_read_pair_on_the_same_draws() -> None:
    hand = _by_hand(seed=5, size=3)
    held = wr.aa_hold(POOL, 3, DRAWS, 5, ws.Rule(BAND, "judged"))
    counts = held["tracks"]["t1"]
    for verdict in (ws.WINS, ws.TIES, ws.NO_READING, ws.LOSES):
        verify_equal(counts[verdict], sum(1 for r in hand if r.verdict == verdict))
    inside = sum(1 for r in hand if r.verdict in {ws.TIES, ws.NO_READING})
    verify_equal(held["all_tie"], inside)


def test_aa_passes_counts_ties_and_no_reading_as_inside() -> None:
    verify_equal(ws.aa_passes([ws.TIES, ws.NO_READING]), expected=True)
    verify_equal(ws.aa_passes([ws.TIES, ws.WINS]), expected=False)
    verify_equal(ws.aa_passes([ws.LOSES]), expected=False)
    verify_equal(ws.aa_passes([]), expected=False)


def test_aa_hold_floor_turns_small_cells_into_no_reading() -> None:
    runs = [row(rep=i, tokens=100, accepted=True) for i in range(1, 4)]
    held = wr.aa_hold(runs, 2, DRAWS, 1, ws.Rule(FLOOR5, "judged"))
    verify_equal(held["tracks"]["t1"][ws.NO_READING], DRAWS)
    verify_equal(held["all_tie"], DRAWS)


def test_removed_helpers_are_gone() -> None:
    for name in ("pooled", "pair_tasks", "_one_verdict"):
        verify(not hasattr(ws, name), name)
