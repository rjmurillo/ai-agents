"""The rare paths of a recheck: outages, picks, held slots, old rows, and refused clears."""

from __future__ import annotations

import pytest

from scripts.factory import dispatch_rules as rules
from scripts.factory.dispatch_owed import KEPT_RUNS, owe
from tests.factory.dispatch_guard_helpers import (
    LIMITS,
    failure,
    new_state,
    open_names,
    pick,
    run_cycle,
    worker_read,
)
from tests.factory.dispatch_recheck_helpers import (
    CHECK,
    CLEAR,
    MERGED,
    abandoned,
    at_cycle,
    clear_row,
    failed_check,
    launch_again,
    owed_row,
    receipt_of,
    recheck_result,
    recheck_row,
)
from tests.lib.expectations import expect, expect_equal

OTHER = "b" * 40
CLOSED = {"kind": "issue_closed", "issue": 7}
CYCLES_PER_DAY = 48
EXPIRY = LIMITS["closed_exception_days"] * CYCLES_PER_DAY
TRAIN = {"active": {"issue": 7, "thread_id": "t"}}


def _passed_with_a_worker() -> dict:
    # The check passed on HEAD, and the work did not merge yet.
    state = launch_again(clear_row(failed_check()), 3)
    reads = [worker_read(7)]
    state, _ = run_cycle(state, 4, events=[receipt_of(state, 4)], workers=reads)
    expect_equal(recheck_result(state), "passed")
    return state


def _pick_after_merges(state: dict, cycle: int) -> tuple[dict, dict]:
    merges = LIMITS["merges_per_issue"]
    return pick(state, cycle, merges=merges, merged_at=at_cycle(0), reopened_at=at_cycle(1))


# Outages.


def test_a_red_check_during_an_outage_cancels_the_older_pass() -> None:
    state = _passed_with_a_worker()
    state["quota_outage"] = {"since": at_cycle(4)}
    red = failure(5, thread_id="t2", step=CHECK, at=at_cycle(5))
    state, result = run_cycle(state, 5, events=[red], workers=[worker_read(7)])
    expect_equal([row["action"] for row in result["decisions"]], ["quota_outage"])
    expect_equal(recheck_result(state), "pending")


@pytest.mark.parametrize("outcome", ["provider_failure", "never_started"])
def test_a_run_that_lost_its_provider_cancels_no_pass(outcome: str) -> None:
    state = _passed_with_a_worker()
    lost = failure(5, thread_id="t2", step=CHECK, outcome=outcome, at=at_cycle(5))
    state, _ = run_cycle(state, 5, events=[lost], workers=[worker_read(7)])
    expect_equal(recheck_result(state), "passed")


# Picks are no failed rechecks.


def test_an_issue_that_closes_and_opens_again_uses_up_no_recheck() -> None:
    state = abandoned()
    for cycle in range(2, 2 + 2 * LIMITS["failed_rechecks"], 2):
        state, _ = run_cycle(state, cycle, events=[CLOSED])
        state, _ = pick(state, cycle + 1)
    expect_equal((open_names(state), recheck_row(state)["failed"]), (["abandoned"], 0))
    state, decision = pick(clear_row(state, 20), 21)
    expect_equal(decision["action"], "launch")


def test_the_limit_of_merges_uses_up_no_recheck() -> None:
    state = new_state()
    for cycle in range(2, 2 + 2 * LIMITS["failed_rechecks"], 2):
        state, decision = _pick_after_merges(state, cycle)
        expect_equal(decision["action"], "refuse")
        state = clear_row(state, cycle + 1, disposition="rewrite")
    state, _ = _pick_after_merges(state, 20)
    state, decision = _pick_after_merges(clear_row(state, 21), 22)
    expect_equal(decision["action"], "launch")


# Merges.


def test_a_merge_with_no_head_cannot_meet_a_check_that_fails_in_its_cycle() -> None:
    state = new_state({"issue": 7, "thread_id": "t2"})
    hidden = {key: value for key, value in MERGED.items() if key != "head"}
    late = failure(1, step=CHECK, outcome="odd")
    with pytest.raises(rules.InputError, match="head"):
        run_cycle(state, 1, events=[hidden, late], workers=[])


def test_a_pass_on_another_head_outlives_the_expiry_while_the_worker_lives() -> None:
    state = _passed_with_a_worker()
    last = EXPIRY + 10
    for cycle in (EXPIRY, last):
        state, _ = run_cycle(state, cycle, workers=[worker_read(7, progress=cycle)])
    state, _ = run_cycle(state, last + 1, events=[{**MERGED, "head": OTHER}], workers=[])
    expect_equal((open_names(state), recheck_result(state)), (["unknown"], "failed"))


def test_a_pass_with_no_worker_expires() -> None:
    state = clear_row(failed_check())
    state, _ = run_cycle(state, 3, events=[receipt_of(state)])
    state, _ = run_cycle(state, EXPIRY + 10)
    expect_equal(state["exceptions"], [])


# June.


def _spent() -> dict:
    state = failed_check()
    for turn in range(LIMITS["failed_rechecks"]):
        state = clear_row(state, 10 * turn + 2)
        red = receipt_of(state, 10 * turn + 3, result="failed", run=f"red-{turn}")
        state, _ = run_cycle(state, 10 * turn + 3, events=[red])
    return state


def test_june_hears_once_that_the_guard_refused_a_clear() -> None:
    state = _spent()
    row = state["exceptions"][0]
    again = {**CLEAR, "id": row["id"], "at": at_cycle(40)}
    heard = []
    for cycle in (40, 42):
        state, result = run_cycle(state, cycle, events=[again])
        heard.append([report["id"] for report in result["reports"]])
        told = {"kind": "reported", "id": row["id"], "at": at_cycle(cycle)}
        state, _ = run_cycle(state, cycle + 1, events=[told])
    expect_equal(heard, [[row["id"]], []])


def test_a_held_slot_keeps_the_drop_that_june_gave() -> None:
    owner = {"issue": 7, "thread_id": "t", "launch_cycle": 0}
    state = new_state(owner, merge_train=dict(TRAIN))
    for cycle in range(1, 1 + LIMITS["same_failure"]):
        red = failure(cycle, thread_id="t", step=CHECK)
        state, _ = run_cycle(state, cycle, events=[red], workers=[worker_read(7, progress=cycle)])
    state["active_workers"] = []
    state = clear_row(state, 4, disposition="close", reason="not_planned")
    state, _ = run_cycle(state, 5)
    expect_equal(open_names(state), ["unknown"])
    state["merge_train"]["active"] = None
    for cycle in (6, 7):
        state, _ = run_cycle(state, cycle)
    expect_equal((open_names(state), recheck_result(state)), ([], "waived"))


# Runs and launches.


def test_a_closed_issue_needs_no_launch_until_it_opens_again() -> None:
    state = new_state()
    for cycle in range(1, 1 + LIMITS["same_failure"]):
        lost = failure(cycle, outcome="launch_rejected", step="launch")
        state, _ = run_cycle(state, cycle, events=[lost])
    state = clear_row(state, 5, disposition="close")
    state, _ = run_cycle(state, 6, events=[CLOSED])
    expect_equal(recheck_result(state), "waived")
    state, decision = pick(state, 7)
    expect_equal([row["step"] for row in decision["rechecks"]], ["launch"])


def test_a_lost_launch_that_appears_after_the_clear_is_not_the_new_launch() -> None:
    state, _ = pick(new_state(), 1)
    state["pending_launch"] = {"issue": 7, "launch_cycle": "1", "request": "x"}
    for cycle in range(1, 1 + LIMITS["same_failure"]):
        lost = failure("x", outcome="launch_unresolved")
        state, _ = run_cycle(state, cycle, events=[lost])
    state = clear_row(state, 5)
    state["active_workers"] = [{"issue": 7, "thread_id": "t", "launch_cycle": "1"}]
    state, _ = run_cycle(state, 6, workers=[worker_read(7)])
    expect_equal(recheck_result(state), "pending")


def test_a_step_keeps_only_its_newest_runs() -> None:
    row: dict = {}
    for run in range(KEPT_RUNS + 5):
        owe(row, CHECK, "check", {"pointer": f"run-{run}"}, at_cycle(run))
    runs = row["owed"][0]["runs"]
    expect_equal((len(runs), runs[-1]), (KEPT_RUNS, f"run-{KEPT_RUNS + 4}"))


def test_an_owed_step_names_runs_and_no_other_text() -> None:
    state, _ = run_cycle(new_state(), events=[failure(1, step=CHECK, outcome="odd")])
    runs = owed_row(state)["runs"]
    expect(not any("failure" in run for run in runs), "a run is an ID, not a sentence")


def test_a_replayed_clear_does_not_change_a_closed_row() -> None:
    state = clear_row(failed_check())
    before = dict(recheck_row(state))
    later = clear_row(state, 9)
    expect_equal(recheck_row(later)["clear_at"], before["clear_at"])
