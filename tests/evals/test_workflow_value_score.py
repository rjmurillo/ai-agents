"""Tests for evals/workflow_value/wv_score.py: scoring, slots, totals, verdicts, A/A, pairing.

Expected values are worked by hand in each test, not read back from the module.
"""

from __future__ import annotations

import operator

import pytest

from evals.workflow_value import wv_score as ws
from tests.evals.workflow_value_score_support import row, tc
from tests.require_support import require, require_equal

BAND = ws.Band(0.8, 1.25)


# ---------------------------------------------------------------- score_run


RUBRIC = ["r1", "r2"]


@pytest.mark.parametrize(
    ("checks", "judge", "accepted", "rework"),
    [
        ({"a": True, "b": True}, {"r1": True, "r2": True}, True, 0),
        ({"a": True, "b": False}, {"r1": True, "r2": True}, False, 1),
        ({"a": True}, None, False, 2),
        ({"a": True}, {}, False, 2),
        ({}, {"r1": True, "r2": True}, False, 0),
        ({}, None, False, 2),
        ({"a": False, "b": False, "c": True}, {"r1": True, "r2": False}, False, 3),
        ({"a": True}, {"r1": True}, False, 1),
        ({"a": True}, {"r1": True, "r2": True, "extra": False}, True, 0),
    ],
    ids=[
        "all-pass",
        "one-check-fails",
        "judge-none",
        "judge-empty",
        "empty-checks-never-accepted",
        "empty-checks-no-judge",
        "rework-sums-checks-and-rubric",
        "rubric-id-missing-fails",
        "extra-judge-key-ignored",
    ],
)
def test_score_run(checks, judge, accepted, rework):
    require_equal(ws.score_run(checks, judge, RUBRIC), (accepted, rework))


def test_score_run_no_rubric_items_needs_only_checks():
    require_equal(ws.score_run({"a": True}, None, []), (True, 0))
    require_equal(ws.score_run({"a": False}, None, []), (False, 1))


# -------------------------------------------------------------- scored_runs


def test_void_attempt_replaced_by_clean_rerun():
    void = row(attempt=1, void=True, accepted=False, tokens=50)
    clean = row(attempt=2, tokens=70)
    require_equal(ws.scored_runs([void, clean]), [clean])
    require_equal(ws.scored_runs([clean, void]), [clean])


def test_slot_with_void_last_attempt_stays_and_is_not_accepted():
    first = row(attempt=1, void=True, tokens=50)
    last = row(attempt=2, void=True, accepted=True, tokens=60)
    require_equal(ws.scored_runs([first, last]), [last])
    cost = ws.track_costs([first, last])["claude", "base", "t1"]
    require_equal((cost.runs, cost.accepted, cost.tokens_low), (1, 0, 60))


def test_attempts_of_different_reps_do_not_replace_each_other():
    r1 = row(rep=1, attempt=2, tokens=10)
    r2 = row(rep=2, attempt=1, tokens=20)
    r3 = row(rep=2, attempt=1, fixture="f2", tokens=30)
    require_equal(
        ws.scored_runs([r2, r1, r3]),
        sorted([r1, r2, r3], key=operator.itemgetter("fixture", "rep")),
    )
    require_equal(len(ws.scored_runs([r1, r2, r3])), 3)


def test_scored_runs_empty():
    require_equal(ws.scored_runs([]), [])


# -------------------------------------------------------------- track_costs


def test_track_costs_hand_computed_totals():
    rows = [
        row(rep=1, tokens=100, cost_usd=0.10, accepted=True, rework_items=0, started_skills=["s"]),
        row(rep=2, tokens=300, cost_usd=0.30, accepted=False, rework_items=2, elapsed_s=2.5),
        row(rep=3, tokens=None, cost_usd=0.20, accepted=False, rework_items=1),
        row(rep=4, tokens=200, cost_usd=0.40, accepted=True, rework_items=0, elapsed_s=None),
    ]
    cost = ws.track_costs(rows)["claude", "base", "t1"]
    # known tokens 100 + 300 + 200 = 600; one missing run imputed at the max known, 300
    require_equal(cost.runs, 4)
    require_equal(cost.accepted, 2)
    require_equal(cost.tokens_low, 600)
    require_equal(cost.tokens_high, 900)
    require_equal(cost.missing_usage, 1)
    require_equal(cost.dollars, pytest.approx(1.0))
    require_equal(cost.rework_items, 3)
    require_equal(cost.skill_started, 1)
    require_equal(cost.seconds, pytest.approx(4.5))
    require_equal(cost.cpao(), 300.0)  # 600 / 2
    require_equal(cost.cpao(high=True), 450.0)  # 900 / 2
    require_equal(cost.dollars_per_accepted(), pytest.approx(0.5))


def test_track_costs_zero_accepted_returns_none_without_raising():
    rows = [row(accepted=False, tokens=40), row(rep=2, accepted=False, tokens=60)]
    cost = ws.track_costs(rows)["claude", "base", "t1"]
    require_equal(cost.accepted, 0)
    require(cost.cpao() is None)
    require(cost.cpao(high=True) is None)
    require(cost.dollars_per_accepted() is None)


def test_track_costs_dollars_none_when_any_run_lacks_cost():
    rows = [row(cost_usd=0.2), row(rep=2, cost_usd=None)]
    cost = ws.track_costs(rows)["claude", "base", "t1"]
    require(cost.dollars is None)
    require(cost.dollars_per_accepted() is None)


def test_track_costs_all_usage_missing_imputes_zero():
    cost = ws.track_costs([row(tokens=None), row(rep=2, tokens=None)])["claude", "base", "t1"]
    require_equal((cost.tokens_low, cost.tokens_high, cost.missing_usage), (0, 0, 2))


def test_track_costs_groups_by_harness_arm_track():
    rows = [
        row(),
        row(arm="toolkit", tokens=7),
        row(track="t2", tokens=9),
        row(harness="codex", tokens=11),
    ]
    costs = ws.track_costs(rows)
    require_equal(
        set(costs),
        {
            ("claude", "base", "t1"),
            ("claude", "toolkit", "t1"),
            ("claude", "base", "t2"),
            ("codex", "base", "t1"),
        },
    )
    require_equal(costs["codex", "base", "t1"].tokens_low, 11)


def test_track_costs_drops_replaced_void_attempt_from_totals():
    rows = [row(attempt=1, void=True, tokens=999), row(attempt=2, tokens=5)]
    require_equal(ws.track_costs(rows)["claude", "base", "t1"].tokens_low, 5)


# ------------------------------------------------------------------- pooled


def test_pooled_sums_tracks_of_one_arm_and_harness():
    rows = [
        row(track="t1", tokens=100, cost_usd=0.1, rework_items=1),
        row(track="t2", tokens=250, cost_usd=0.2, accepted=False, rework_items=2),
        row(track="t1", arm="toolkit", tokens=1),
        row(track="t1", harness="codex", tokens=2),
    ]
    pool = ws.pooled(ws.track_costs(rows), "claude", "base")
    require_equal((pool.runs, pool.accepted, pool.tokens_low, pool.tokens_high), (2, 1, 350, 350))
    require_equal(pool.dollars, pytest.approx(0.3))
    require_equal(pool.rework_items, 3)
    require_equal(pool.seconds, pytest.approx(2.0))


def test_pooled_none_when_arm_absent():
    require(ws.pooled(ws.track_costs([row()]), "claude", "lean") is None)
    require(ws.pooled({}, "claude", "base") is None)


def test_pooled_dollars_none_when_any_track_lacks_dollars():
    rows = [row(track="t1", cost_usd=0.1), row(track="t2", cost_usd=None)]
    require(ws.pooled(ws.track_costs(rows), "claude", "base").dollars is None)


# ------------------------------------------------------------------ Band


@pytest.mark.parametrize(
    ("lo", "hi"), [(1.0, 1.25), (1.2, 1.5), (0.8, 1.0), (0.8, 0.9), (0.0, 1.25), (-0.5, 1.25)]
)
def test_band_rejects_bad_edges(lo, hi):
    with pytest.raises(ValueError, match="band needs"):
        ws.Band(lo, hi)


def test_band_accepts_valid_edges():
    band = ws.Band(0.5, 2.0)
    require_equal((band.lo, band.hi), (0.5, 2.0))


# ---------------------------------------------------------------- read_pair


@pytest.mark.parametrize(
    ("arm_tokens", "verdict", "ratio"),
    [
        (700, "wins", 0.7),
        (800, "wins", 0.8),  # exactly lo wins
        (801, "ties", 0.801),
        (1000, "ties", 1.0),
        (1249, "ties", 1.249),
        (1250, "loses", 1.25),  # exactly hi loses
        (2000, "loses", 2.0),
    ],
)
def test_read_pair_ratio_boundaries(arm_tokens, verdict, ratio):
    reading = ws.read_pair(tc(1, arm_tokens), tc(1, 1000), BAND)
    require_equal(reading.verdict, verdict)
    require_equal(reading.ratio, pytest.approx(ratio))
    require_equal(reading.flagged, expected=False)
    require_equal(reading.note, "")


def test_read_pair_uses_cost_per_accepted_not_total():
    # arm: 1200 tokens / 2 accepted = 600; base: 1000 / 1 = 1000; ratio 0.6
    reading = ws.read_pair(tc(2, 1200), tc(1, 1000), BAND)
    require_equal(reading.verdict, "wins")
    require_equal(reading.ratio, pytest.approx(0.6))


def test_read_pair_arm_zero_accepted_loses():
    reading = ws.read_pair(tc(0, 10), tc(2, 1000), BAND)
    require_equal(reading.verdict, "loses")
    require(reading.ratio is None)
    require_equal(reading.note, "no quotient: accepted 0 against base 2")


def test_read_pair_base_zero_accepted_wins():
    reading = ws.read_pair(tc(3, 10), tc(0, 1000), BAND)
    require_equal(reading.verdict, "wins")
    require(reading.ratio is None)
    require_equal(reading.note, "no quotient: accepted 3 against base 0")


def test_read_pair_both_zero_accepted_ties_with_note():
    reading = ws.read_pair(tc(0, 10), tc(0, 20), BAND)
    require_equal(reading.verdict, "ties")
    require(reading.ratio is None)
    require_equal(reading.flagged, expected=False)
    require("no quotient" in reading.note)


def test_read_pair_missing_usage_disagreement_takes_less_favorable():
    # arm low 700 (ratio 0.7 wins); imputed high 1400 (ratio 1.4 loses)
    reading = ws.read_pair(tc(1, 700, high=1400, missing=1), tc(1, 1000), BAND)
    require_equal(reading.verdict, "loses")
    require_equal(reading.flagged, expected=True)
    require_equal(reading.ratio, pytest.approx(0.7))
    require_equal(reading.ratio_high, pytest.approx(1.4))
    require("less favorable" in reading.note)


def test_read_pair_missing_usage_in_base_flags_and_takes_less_favorable():
    # base low 1000, high 1500; arm 900. low: 0.9 ties. down: 900/1500 = 0.6 wins.
    reading = ws.read_pair(tc(1, 900), tc(1, 1000, high=1500, missing=1), BAND)
    require_equal(reading.verdict, "ties")
    require_equal(reading.flagged, expected=True)


def test_read_pair_missing_usage_agreeing_readings_not_flagged():
    reading = ws.read_pair(tc(1, 500, high=700, missing=1), tc(1, 1000), BAND)
    require_equal(reading.verdict, "wins")
    require_equal(reading.flagged, expected=False)
    require_equal(reading.ratio_high, pytest.approx(0.7))
    require_equal(reading.note, "")


def test_read_pair_missing_usage_with_zero_accepted_keeps_no_quotient_note():
    reading = ws.read_pair(tc(0, 10, high=20, missing=1), tc(1, 1000), BAND)
    require_equal(reading.verdict, "loses")
    require(reading.note.startswith("no quotient"))


# -------------------------------------------------- read_tracks, aa_control


def test_read_tracks_covers_only_tracks_both_arms_ran():
    costs = {
        ("claude", "base", "t1"): tc(1, 1000),
        ("claude", "base", "t2"): tc(1, 1000),
        ("claude", "toolkit", "t2"): tc(1, 500),
        ("claude", "toolkit", "t3"): tc(1, 500),
        ("codex", "toolkit", "t1"): tc(1, 500),
    }
    readings = ws.read_tracks(costs, "claude", "toolkit", "base", BAND)
    require_equal(list(readings), ["t2"])
    require_equal(readings["t2"].verdict, "wins")


def test_aa_control_holds_when_every_track_ties():
    costs = {
        ("claude", "base", "t1"): tc(1, 1000),
        ("claude", "aa", "t1"): tc(1, 1100),
        ("claude", "base", "t2"): tc(2, 2000),
        ("claude", "aa", "t2"): tc(2, 1900),
    }
    result = ws.aa_control(costs, "claude", "aa", "base", BAND)
    require_equal(result["holds"], expected=True)
    require_equal(result["outside"], [])
    require_equal(sorted(result["readings"]), ["t1", "t2"])


def test_aa_control_names_the_track_outside_the_band():
    costs = {
        ("claude", "base", "t1"): tc(1, 1000),
        ("claude", "aa", "t1"): tc(1, 1100),
        ("claude", "base", "t2"): tc(1, 1000),
        ("claude", "aa", "t2"): tc(1, 1300),  # ratio 1.3 loses
    }
    result = ws.aa_control(costs, "claude", "aa", "base", BAND)
    require_equal(result["holds"], expected=False)
    require_equal(result["outside"], ["t2"])


def test_aa_control_no_shared_track_does_not_hold():
    costs = {("claude", "base", "t1"): tc(1, 1000), ("claude", "aa", "t2"): tc(1, 1000)}
    result = ws.aa_control(costs, "claude", "aa", "base", BAND)
    require_equal(result["holds"], expected=False)
    require_equal(result["outside"], [])
    require_equal(result["readings"], {})


# --------------------------------------------------------------- pair_tasks


def test_pair_tasks_missing_arm_shows_none_and_row_stays():
    rows = [row(arm="base"), row(arm="toolkit", fixture="f2")]
    table = ws.pair_tasks(rows, "claude", ["base", "toolkit"])
    require_equal(
        [(r["fixture"], r["base"] is None, r["toolkit"] is None) for r in table],
        [
            ("f1", False, True),
            ("f2", True, False),
        ],
    )


def test_pair_tasks_sorts_by_track_fixture_rep():
    rows = [
        row(track="b", fixture="a", rep=1),
        row(track="a", fixture="z", rep=1),
        row(track="a", fixture="b", rep=2),
        row(track="a", fixture="b", rep=1),
    ]
    table = ws.pair_tasks(rows, "claude", ["base"])
    require_equal(
        [(r["track"], r["fixture"], r["rep"]) for r in table],
        [
            ("a", "b", 1),
            ("a", "b", 2),
            ("a", "z", 1),
            ("b", "a", 1),
        ],
    )


def test_pair_tasks_ignores_other_harness_and_unlisted_arms():
    rows = [row(harness="codex", tokens=1), row(arm="aa", tokens=2), row(tokens=3)]
    table = ws.pair_tasks(rows, "claude", ["base"])
    require_equal(len(table), 1)
    require_equal(table[0]["base"]["tokens"], 3)


def test_pair_tasks_uses_scored_attempt_and_handles_empty():
    rows = [row(attempt=1, void=True, tokens=1), row(attempt=2, tokens=2)]
    require_equal(ws.pair_tasks(rows, "claude", ["base"])[0]["base"]["tokens"], 2)
    require_equal(ws.pair_tasks([], "claude", ["base"]), [])
