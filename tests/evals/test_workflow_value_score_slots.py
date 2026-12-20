"""Tests for the slots and the discarded attempts of evals/workflow_value/wv_score.py.

R-COVERAGE slots and R-COST discarded attempts. Expected values are worked by hand.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from evals.workflow_value import wv_score as ws
from tests.evals.workflow_value_score_support import row
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from evals.workflow_value.wv_types import Doc
SLOTS_PER_ARM = 2 * 2 * 2
CFG: Doc = {
    "reps": 2,
    "max_attempts": 3,
    "max_infra_attempts": 10,
    "harnesses": {"claude": {"arms": ["base", "aa"]}, "codex": {"arms": ["base"]}},
}
TASKS: Doc = {"scored_fixtures": ["f1", "f2"], "tracks": {"t1": {}, "t2": {}}}


def test_expected_slots_cover_each_harness_arm_fixture_track_and_rep() -> None:
    slots = ws.expected_slots(CFG, TASKS)
    verify_equal(len(slots), 3 * SLOTS_PER_ARM)
    verify_equal(slots, sorted(set(slots)))
    verify_equal(slots[0], ("claude", "aa", "f1", "t1", 1))
    verify_equal(slots[-1], ("codex", "base", "f2", "t2", 2))
    verify(("codex", "aa", "f1", "t1", 1) not in slots)


def _void(rep: int, attempt: int, void: str) -> Doc:
    return {
        "harness": "claude",
        "arm": "base",
        "fixture": "f1",
        "track": "t1",
        "rep": rep,
        "attempt": attempt,
        "void": void,
    }


def test_missing_slots_counts_a_void_slot_as_filled_only_when_its_budget_is_spent() -> None:
    expected = ws.expected_slots(CFG, TASKS)
    scored = row(arm="base", fixture="f1", track="t1", rep=1)
    one_void = _void(2, 1, "foreign model: ['x']")
    gone = ws.missing_slots([scored, one_void], expected, CFG)
    verify_equal(len(gone), len(expected) - 1)
    verify(("claude", "base", "f1", "t1", 1) not in gone)
    verify(("claude", "base", "f1", "t1", 2) in gone)
    spent = [_void(2, n, "foreign model: ['x']") for n in (3, 1, 2)]
    verify(("claude", "base", "f1", "t1", 2) not in ws.missing_slots(spent, expected, CFG))
    infra = [_void(2, n, "setup failed: x") for n in range(1, 10)]
    verify(("claude", "base", "f1", "t1", 2) in ws.missing_slots(infra, expected, CFG))
    infra.append(_void(2, 10, "no model output"))
    verify(("claude", "base", "f1", "t1", 2) not in ws.missing_slots(infra, expected, CFG))
    verify_equal(ws.missing_slots([], expected, CFG), expected)


def test_missing_slots_reads_a_rerun_that_scored_as_filled() -> None:
    expected = ws.expected_slots(CFG, TASKS)
    rerun = [_void(1, 1, "no model output"), row(arm="base", fixture="f1", track="t1", rep=1)]
    rerun[1]["attempt"] = 2
    verify(("claude", "base", "f1", "t1", 1) not in ws.missing_slots(rerun, expected, CFG))


def test_missing_slots_is_empty_when_every_slot_has_a_row() -> None:
    expected = ws.expected_slots(CFG, TASKS)
    runs = [
        row(harness=h, arm=a, fixture=f, track=t, rep=r) for h, a, f, t, r in reversed(expected)
    ]
    verify_equal(ws.missing_slots(runs, expected, CFG), [])


def test_a_setup_failure_row_with_only_the_slot_fields_is_scored_as_not_accepted() -> None:
    failure: Doc = {
        "harness": "claude",
        "arm": "base",
        "fixture": "f1",
        "track": "t1",
        "rep": 1,
        "attempt": 1,
        "void": "setup failed",
    }
    cost = ws.track_costs([failure], "judged")["claude", "base", "t1"]
    verify_equal((cost.runs, cost.accepted, cost.missing_usage), (1, 0, 1))


def test_discarded_counts_the_attempts_that_are_not_the_scored_run() -> None:
    runs = [
        row(attempt=1, void="no model output", tokens=50),
        row(attempt=2, void="provider error", tokens=None),
        row(attempt=3, tokens=10),
        row(rep=2, tokens=7),
        row(arm="toolkit", attempt=1, void="setup failed", tokens=None),
        row(arm="toolkit", attempt=2, tokens=20),
        row(arm="toolkit", rep=2, attempt=1, void="foreign model", tokens=30),
        row(arm="toolkit", rep=2, attempt=2, void="foreign model", tokens=40),
    ]
    out = ws.discarded(runs)
    verify_equal(out, {("claude", "base", "t1"): (2, 50), ("claude", "toolkit", "t1"): (2, 30)})


def test_discarded_is_empty_with_one_attempt_per_slot_and_for_no_rows() -> None:
    verify_equal(ws.discarded([row(), row(rep=2)]), {})
    verify_equal(ws.discarded([]), {})


def test_discarded_attempts_stay_out_of_the_track_totals() -> None:
    runs = [row(attempt=1, void="x", tokens=999), row(attempt=2, tokens=5)]
    verify_equal(ws.track_costs(runs, "judged")["claude", "base", "t1"].tokens_low, 5)
    verify_equal(ws.discarded(runs)["claude", "base", "t1"], (1, 999))
