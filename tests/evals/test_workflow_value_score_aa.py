"""Tests for evals/workflow_value/wv_score.py: the same-arm resampling that sets the A/A band.

Expected values are worked by hand in each test, not read back from the module.
"""

from __future__ import annotations

import hashlib

import pytest

from evals.workflow_value import wv_resample as wr
from evals.workflow_value import wv_score as ws
from tests.evals.workflow_value_score_support import row
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

BAND = ws.Band(0.8, 1.25)
MIXED_DRAWS = 400
SPREAD_REJECTED_REP = 2
NOISY_DRAWS = 300
WIDE_DRAWS = 400
POOL_SIZE, DRAW_COUNT = 5, 200


def test_aa_spread_identical_accepted_runs_give_ratio_one():
    runs = [row(track="t1", tokens=200, accepted=True) for _ in range(4)]
    cell = wr.aa_spread(runs, size=3, draws=50, seed=1, acceptance="judged")["t1"]
    verify_equal(cell["pool"], 4)
    verify_equal(cell["accepted"], 4)
    verify_equal(cell["no_quotient"], 0)
    verify_equal(cell["ratios"], [1.0] * 50)


def test_aa_spread_zero_accepted_gives_no_quotient_for_every_draw():
    runs = [row(track="t1", tokens=200, accepted=False) for _ in range(3)]
    cell = wr.aa_spread(runs, size=2, draws=20, seed=1, acceptance="judged")["t1"]
    verify_equal(cell["ratios"], [])
    verify_equal(cell["no_quotient"], 20)


def test_aa_spread_mixed_pool_counts_every_draw_once():
    # Groups of one run: a quotient exists only when both draws are the accepted
    # run, and then both groups cost 100, so each ratio is exactly 1.0.
    runs = [row(tokens=100, accepted=True), row(rep=2, tokens=300, accepted=False)]
    cell = wr.aa_spread(runs, size=1, draws=MIXED_DRAWS, seed=7, acceptance="judged")["t1"]
    verify_equal(set(cell["ratios"]), {1.0})
    verify_equal(len(cell["ratios"]) + cell["no_quotient"], MIXED_DRAWS)
    verify(0 < cell["no_quotient"] < MIXED_DRAWS)


def test_aa_spread_keeps_runs_without_usage_and_splits_tracks():
    runs = [
        row(track="a", tokens=None, accepted=True),
        row(track="a", rep=2, tokens=50, accepted=True),
        row(track="b", tokens=70, accepted=True),
    ]
    spread = wr.aa_spread(runs, size=2, draws=5, seed=3, acceptance="judged")
    verify_equal(sorted(spread), ["a", "b"])
    verify_equal(spread["a"]["pool"], 2)
    verify_equal(spread["b"]["pool"], 1)


def test_aa_spread_is_sorted_and_repeats_for_one_seed():
    runs = [row(rep=i, tokens=100 * i, accepted=i != SPREAD_REJECTED_REP) for i in range(1, 6)]
    first = wr.aa_spread(runs, size=4, draws=200, seed=11, acceptance="judged")["t1"]
    again = wr.aa_spread(runs, size=4, draws=200, seed=11, acceptance="judged")["t1"]
    other = wr.aa_spread(runs, size=4, draws=200, seed=12, acceptance="judged")["t1"]
    verify_equal(first, again)
    verify_equal(first["ratios"], sorted(first["ratios"]))
    verify(first["ratios"] != other["ratios"])
    verify(first["ratios"][0] < 1.0 < first["ratios"][-1])


def test_aa_spread_empty_input_gives_no_track():
    verify_equal(wr.aa_spread([], size=3, draws=10, seed=1, acceptance="judged"), {})


@pytest.mark.parametrize(
    ("q", "expected"), [(0.0, 1.0), (0.25, 2.0), (0.5, 3.0), (1.0, 5.0), (1.7, 5.0), (-1.0, 1.0)]
)
def test_quantile_nearest_rank(q: float, expected: float):
    verify_equal(wr.quantile([1.0, 2.0, 3.0, 4.0, 5.0], q), expected)


def test_quantile_empty_is_none():
    verify(wr.quantile([], 0.5) is None)


def test_aa_hold_identical_runs_always_tie():
    runs = [row(track=t, rep=i, tokens=200, accepted=True) for t in ("a", "b") for i in (1, 2)]
    held = wr.aa_hold(runs, 3, 40, 1, ws.Rule(BAND, "judged"))
    verify_equal(held["draws"], 40)
    verify_equal(held["all_tie"], 40)
    verify_equal(
        held["tracks"],
        {
            "a": {"wins": 0, "ties": 40, "no reading": 0, "loses": 0},
            "b": {"wins": 0, "ties": 40, "no reading": 0, "loses": 0},
        },
    )


def test_aa_hold_zero_accepted_on_both_sides_is_no_reading_and_inside():
    runs = [row(rep=i, tokens=200, accepted=False) for i in (1, 2)]
    held = wr.aa_hold(runs, 2, 25, 1, ws.Rule(BAND, "judged"))
    verify_equal(held["all_tie"], 25)
    verify_equal(held["tracks"]["t1"]["no reading"], 25)


def test_aa_hold_does_not_count_a_one_sided_zero_in_a_small_group_as_a_failed_control():
    # Groups of one run from a pool with one accepted and one rejected run. A group with zero
    # accepted outcomes against one accepted outcome gives a Fisher p of 1, so the count rule
    # reads no reading: (A, A) ties, (B, B), (A, B) and (B, A) have no reading.
    runs = [row(tokens=100, accepted=True), row(rep=2, tokens=100, accepted=False)]
    held = wr.aa_hold(runs, 1, 600, 3, ws.Rule(BAND, "judged"))
    counts = held["tracks"]["t1"]
    verify_equal((counts["wins"], counts["loses"]), (0, 0))
    verify_equal(sum(counts.values()), 600)
    verify(counts["no reading"] > 0)
    verify_equal(held["all_tie"], 600)


def test_aa_hold_one_noisy_track_lowers_the_all_tie_count_only():
    steady = [row(track="steady", rep=i, tokens=100) for i in (1, 2, 3)]
    noisy = [row(track="noisy", rep=i, tokens=t) for i, t in enumerate((10, 1000, 100_000), 1)]
    held = wr.aa_hold(steady + noisy, 2, NOISY_DRAWS, 9, ws.Rule(BAND, "judged"))
    verify_equal(held["tracks"]["steady"]["ties"], NOISY_DRAWS)
    verify(held["tracks"]["noisy"]["ties"] < NOISY_DRAWS)
    verify_equal(held["all_tie"], held["tracks"]["noisy"]["ties"])


def test_aa_hold_wider_band_never_passes_less_and_empty_input_never_passes():
    runs = [row(rep=i, tokens=t) for i, t in enumerate((80, 100, 120, 150), 1)]
    narrow = wr.aa_hold(runs, 3, WIDE_DRAWS, 5, ws.Rule(ws.Band(0.95, 1.05), "judged"))
    wide = wr.aa_hold(runs, 3, WIDE_DRAWS, 5, ws.Rule(ws.Band(0.5, 2.0), "judged"))
    verify(narrow["all_tie"] < wide["all_tie"] == WIDE_DRAWS)
    verify_equal(wr.aa_hold([], 3, 10, 1, ws.Rule(BAND, "judged"))["all_tie"], 0)


def test_draws_repeat_for_one_seed_and_differ_between_seeds():
    first, again, other = wr.Draws(11), wr.Draws(11), wr.Draws(12)
    same = [first.index(POOL_SIZE) for _ in range(DRAW_COUNT)]
    verify_equal([again.index(POOL_SIZE) for _ in range(DRAW_COUNT)], same)
    verify(same != [other.index(POOL_SIZE) for _ in range(DRAW_COUNT)], "two seeds gave one stream")
    verify_equal(set(same), set(range(POOL_SIZE)))


def test_draws_follow_the_documented_hash_rule():
    digest = hashlib.sha256(b"7:0").digest()
    verify_equal(wr.Draws(7).index(POOL_SIZE), int.from_bytes(digest[:8], "big") % POOL_SIZE)
    draws = wr.Draws(7)
    draws.index(POOL_SIZE)
    second = hashlib.sha256(b"7:1").digest()
    verify_equal(draws.index(POOL_SIZE), int.from_bytes(second[:8], "big") % POOL_SIZE)


def test_draws_choices_take_k_entries_of_the_pool_in_draw_order():
    pool = [(100, True), (200, False), (300, True)]
    picks = wr.Draws(3).choices(pool, k=DRAW_COUNT)
    indexes = wr.Draws(3)
    verify_equal(picks, [pool[indexes.index(len(pool))] for _ in range(DRAW_COUNT)])
    verify_equal(wr.Draws(3).choices(pool, k=0), [])
