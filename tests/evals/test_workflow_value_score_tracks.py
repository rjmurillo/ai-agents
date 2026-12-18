"""Tests for `read_tracks` and `aa_control` in evals/workflow_value/wv_score.py.

Expected values are worked by hand in each test, not read back from the module.
"""

from __future__ import annotations

from evals.workflow_value import wv_score as ws
from tests.evals.workflow_value_score_support import BAND, TRACKS, tc
from tests.require_support import require_equal as verify_equal


def test_read_tracks_covers_only_tracks_both_arms_ran():
    costs = {
        ("claude", "base", "t1"): tc(1, 1000),
        ("claude", "base", "t2"): tc(1, 1000),
        ("claude", "toolkit", "t2"): tc(1, 500),
        ("claude", "toolkit", "t3"): tc(1, 500),
        ("codex", "toolkit", "t1"): tc(1, 500),
    }
    readings = ws.read_tracks(costs, "claude", "toolkit", "base", ws.Rule(BAND, "judged"))
    verify_equal(list(readings), ["t2"])
    verify_equal(readings["t2"].verdict, "wins")


def test_aa_control_holds_when_every_track_ties():
    costs = {
        ("claude", "base", "t1"): tc(1, 1000),
        ("claude", "aa", "t1"): tc(1, 1100),
        ("claude", "base", "t2"): tc(2, 2000),
        ("claude", "aa", "t2"): tc(2, 1900),
    }
    result = ws.aa_control(costs, "claude", ("aa", "base"), ws.Rule(BAND, "judged"), TRACKS)
    verify_equal(result["holds"], expected=True)
    verify_equal(result["outside"], [])
    verify_equal(sorted(result["readings"]), ["t1", "t2"])


def test_aa_control_names_the_track_outside_the_band():
    costs = {
        ("claude", "base", "t1"): tc(1, 1000),
        ("claude", "aa", "t1"): tc(1, 1100),
        ("claude", "base", "t2"): tc(1, 1000),
        ("claude", "aa", "t2"): tc(1, 1300),  # ratio 1.3 loses
    }
    result = ws.aa_control(costs, "claude", ("aa", "base"), ws.Rule(BAND, "judged"), TRACKS)
    verify_equal(result["holds"], expected=False)
    verify_equal(result["outside"], ["t2"])


def test_aa_control_no_shared_track_does_not_hold():
    costs = {("claude", "base", "t1"): tc(1, 1000), ("claude", "aa", "t2"): tc(1, 1000)}
    result = ws.aa_control(costs, "claude", ("aa", "base"), ws.Rule(BAND, "judged"), TRACKS)
    verify_equal(result["holds"], expected=False)
    verify_equal(result["outside"], [])
    verify_equal(result["missing"], TRACKS)
    verify_equal(result["readings"], {})
