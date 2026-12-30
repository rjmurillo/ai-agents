"""An exception keeps each step that failed until that step passes on the merged head."""

from __future__ import annotations

import copy

import pytest

from scripts.factory import dispatch_rules as rules
from scripts.factory.dispatch_owed import owe, unmet
from tests.factory.dispatch_guard_helpers import (
    LIMITS,
    Value,
    failure,
    new_state,
    open_names,
    pick,
    run_cycle,
    worker_read,
)
from tests.factory.dispatch_recheck_helpers import (
    ABANDONED,
    CHECK,
    CLEAR,
    HEAD,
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
from tests.lib.expectations import expect_equal

OTHER = "b" * 40
BOUND = LIMITS["same_failure"]


def _merged_without_proof() -> dict:
    """Merge the work on ``HEAD`` with no pass, and let June clear the row again.

    Returns:
        The state after cycle 5.
    """
    state = launch_again(clear_row(failed_check()), 3)
    state, _ = run_cycle(state, 4, events=[MERGED], workers=[])
    expect_equal(open_names(state), ["unknown"])
    return clear_row(state, 5)


def _holder() -> dict:
    owner = {"issue": 7, "thread_id": "t", "launch_cycle": 0}
    return new_state(owner, merge_train={"active": {"issue": 7, "thread_id": "t"}})


def _fail(state: dict, first: int, runs: int = BOUND, **fields: Value) -> dict:
    # The worker of the issue fails the same way in some cycles, and each cycle is one run.
    for cycle in range(first, first + runs):
        red = {**failure(cycle, thread_id="t"), **fields}
        state, _ = run_cycle(state, cycle, events=[red], workers=[worker_read(7, progress=cycle)])
    return state


def _clear_live(state: dict, cycle: int) -> dict:
    clear = {**CLEAR, "id": state["exceptions"][0]["id"], "at": at_cycle(cycle)}
    reads = [worker_read(row["issue"], progress=cycle) for row in state["active_workers"]]
    return run_cycle(state, cycle, events=[clear], workers=reads)[0]


# The merged head.


def test_after_a_merge_only_a_pass_on_the_merged_head_counts() -> None:
    state = _merged_without_proof()
    state, _ = run_cycle(state, 6, events=[receipt_of(state, 6, head=OTHER)])
    expect_equal(recheck_result(state), "pending")
    state, _ = run_cycle(state, 7, events=[receipt_of(state, 7, run="run-10")])
    expect_equal((open_names(state), recheck_result(state)), ([], "passed"))


def test_a_red_run_on_the_merged_head_does_not_free_the_row_from_that_head() -> None:
    state = _merged_without_proof()
    red = receipt_of(state, 6, result="failed", run="run-10")
    state = clear_row(run_cycle(state, 6, events=[red])[0], 7)
    state, _ = run_cycle(state, 8, events=[receipt_of(state, 8, head=OTHER)])
    expect_equal(recheck_result(state), "pending")


def test_a_later_merge_replaces_the_head_to_compare() -> None:
    state = _merged_without_proof()
    state, decision = pick(state, 6, reopened_at=at_cycle(5), merges=1)
    expect_equal(decision["action"], "launch")
    state["active_workers"].append({"issue": 7, "thread_id": "t3", "launch_cycle": "6"})
    merge = {**MERGED, "thread_id": "t3", "head": OTHER}
    events = [receipt_of(state, 7, head=OTHER), merge]
    state, _ = run_cycle(state, 7, events=events, workers=[])
    expect_equal((open_names(state), recheck_result(state)), ([], "passed"))


def test_a_merge_without_its_head_is_refused_while_a_recheck_waits() -> None:
    state = launch_again(clear_row(failed_check()), 3)
    hidden = {key: value for key, value in MERGED.items() if key != "head"}
    with pytest.raises(rules.InputError, match="head"):
        run_cycle(state, 4, events=[hidden], workers=[])


def test_an_early_merge_of_a_row_that_june_never_cleared_goes_to_june() -> None:
    state = failed_check()
    state["finished"].append({"issue": 7, "thread_id": "t2", "outcome": "stalled"})
    merge = {**MERGED, "finished_at": at_cycle(0)}
    closed = {"kind": "issue_closed", "issue": 7}
    state, _ = run_cycle(state, 2, events=[merge, closed])
    expect_equal((open_names(state), recheck_result(state)), (["unknown"], "failed"))


# Each step that failed.


def test_a_second_failed_step_of_the_holder_does_not_hide_the_first() -> None:
    state = _clear_live(_fail(_holder(), 1, step=CHECK), 4)
    state = _clear_live(_fail(state, 5, step="Validate PR"), 8)
    merge = {**MERGED, "thread_id": "t"}
    late = receipt_of(state, 9, step="Validate PR")
    one, _ = run_cycle(copy.deepcopy(state), 9, events=[late, merge], workers=[])
    expect_equal((open_names(one), recheck_result(one)), (["unknown"], "failed"))
    both, _ = run_cycle(state, 9, events=[late, receipt_of(state, 9), merge], workers=[])
    expect_equal((open_names(both), recheck_result(both)), ([], "passed"))


def _fail_grade(state: dict, cycle: int, **fields: Value) -> dict:
    # The same step fails the same way as often as the limit permits, each in its own run.
    runs = range(cycle * BOUND, (cycle + 1) * BOUND)
    red = [{**failure(run, step="grade"), **fields} for run in runs]
    return run_cycle(state, cycle, events=red)[0]


def test_a_real_failure_after_an_outage_needs_a_pass_of_the_check() -> None:
    state = clear_row(_fail_grade(new_state(), 1, outcome="provider_failure"))
    state = clear_row(_fail_grade(state, 3), 4)
    state = launch_again(state, 5)
    bare, _ = run_cycle(copy.deepcopy(state), 6, events=[MERGED], workers=[])
    expect_equal((open_names(bare), recheck_result(bare)), (["repeat_failure"], "failed"))
    receipt = receipt_of(state, 6, step="grade", run="green")
    state, _ = run_cycle(state, 6, events=[receipt, MERGED], workers=[])
    expect_equal((open_names(state), recheck_result(state)), ([], "passed"))


@pytest.mark.parametrize("step", ["merge_train", "launch"])
def test_a_check_with_the_name_of_a_guard_step_is_still_a_check(step: str) -> None:
    odd = failure(1, step=step, outcome="odd", thread_id="t")
    state, _ = run_cycle(new_state(), events=[odd])
    state = launch_again(clear_row(state), 3)
    state, _ = run_cycle(state, 4, workers=[worker_read(7)])
    expect_equal(recheck_result(state), "pending")
    state, _ = run_cycle(state, 5, events=[receipt_of(state, 5, step=step), MERGED], workers=[])
    expect_equal(recheck_result(state), "passed")


def test_a_failure_that_opens_another_row_takes_back_the_older_pass() -> None:
    # The last failure is one too many for its limit, so it opens a second row.
    state, _ = run_cycle(failed_check(), 2, events=[failure(2, step=CHECK, outcome="odd")])
    state, _ = run_cycle(state, 3, events=[receipt_of(state, 3)])
    state, _ = run_cycle(state, 4, events=[failure(4, step=CHECK, outcome="odd")])
    expect_equal(open_names(state), ["unknown", "repeat_failure"])
    expect_equal(recheck_result(clear_row(state, 5)), "pending")


def test_a_red_receipt_on_an_open_row_takes_back_the_pass() -> None:
    state, _ = run_cycle(failed_check(), 2, events=[receipt_of(failed_check(), 2)])
    red = receipt_of(state, 3, run="red", result="failed")
    state, _ = run_cycle(state, 3, events=[red])
    expect_equal(open_names(state), ["unknown"])
    state = clear_row(state, 4)
    expect_equal((recheck_result(state), recheck_row(state)["failed"]), ("pending", 0))


def test_late_news_of_a_red_run_cancels_the_older_pass() -> None:
    # The run ended after the pass and before June's clear, so June did not see it.
    state, _ = run_cycle(failed_check(), 2, events=[receipt_of(failed_check(), 2)])
    state = clear_row(state, 4)
    expect_equal(recheck_result(state), "passed")
    late = receipt_of(state, 3, run="red", result="failed")
    state, _ = run_cycle(state, 5, events=[late])
    row = recheck_row(state)
    expect_equal((open_names(state), row["result"], row["failed"]), ([], "pending", 0))


def test_a_red_receipt_dates_the_check_in_each_row_of_the_issue() -> None:
    state, _ = run_cycle(failed_check(), 2, events=[failure(2, step=CHECK, outcome="odd")])
    state, _ = run_cycle(state, 3, events=[failure(3, step=CHECK, outcome="odd")])
    expect_equal(open_names(state), ["unknown", "repeat_failure"])
    passes = [{**receipt_of(state, 4), "id": row["id"]} for row in state["exceptions"]]
    state, _ = run_cycle(state, 4, events=passes)
    red = receipt_of(state, 5, run="red", result="failed")
    state, _ = run_cycle(state, 5, events=[red])
    clears = [{**CLEAR, "id": row["id"], "at": at_cycle(6)} for row in state["exceptions"]]
    state, _ = run_cycle(state, 6, events=clears)
    expect_equal([recheck_result(state, row) for row in (0, 1)], ["pending", "pending"])


def test_a_pass_after_each_repeated_failure_closes_the_row() -> None:
    state, _ = run_cycle(failed_check(), 2, events=[failure(2, step=CHECK, outcome="odd")])
    # The run ended in the same second as the last failure that GitHub shows.
    receipt = receipt_of(state, 3, at=owed_row(state)["failed_at"])
    state, _ = run_cycle(state, 3, events=[receipt])
    expect_equal(recheck_result(clear_row(state, 4)), "passed")


def test_a_failed_check_does_not_change_a_row_that_passed_for_good() -> None:
    state = clear_row(failed_check())
    state, _ = run_cycle(state, 3, events=[receipt_of(state)])
    state = launch_again(state, 4)
    state, _ = run_cycle(state, 5, events=[MERGED], workers=[])
    before = copy.deepcopy(state["exceptions"])
    state, _ = run_cycle(state, 6, events=[failure("late", step=CHECK)])
    expect_equal((state["exceptions"], recheck_result(state)), (before, "passed"))


def test_a_failed_check_adds_no_step_to_a_row_that_does_not_owe_it() -> None:
    state, _ = run_cycle(abandoned(), 2, events=[failure(2, step=CHECK)])
    expect_equal([owed["step"] for owed in state["exceptions"][0]["owed"]], [None])


def test_a_step_that_fails_after_its_proof_is_owed_again() -> None:
    row = failed_check()["exceptions"][0]
    owe(row, "launch", "launch", {}, at_cycle(1))
    [_, launch] = row["owed"]
    launch["proof"] = {"at": at_cycle(2)}
    expect_equal([owed["step"] for owed in unmet(row)], [CHECK])
    owe(row, "launch", "launch", {}, at_cycle(3))
    expect_equal([owed["step"] for owed in unmet(row)], [CHECK, "launch"])


def test_a_run_that_an_older_state_names_is_not_a_new_run() -> None:
    old = failed_check()["exceptions"][0]
    row = {key: value for key, value in old.items() if key != "owed"}
    state, _ = run_cycle(new_state(exceptions=[{**row, "evidence": ["note", "run-3"]}]), 2)
    receipt = receipt_of(state, 3, run="run-3")
    _, result = run_cycle(state, 3, events=[receipt])
    expect_equal([decision["action"] for decision in result["decisions"]], ["not a recheck"])


def test_a_failure_on_an_open_row_is_no_new_news() -> None:
    state = failed_check()
    row = state["exceptions"][0]
    row["last_reported_at"] = at_cycle(1)
    again = failure(2, step=CHECK, outcome="odd")
    state, result = run_cycle(state, 2, events=[again])
    [row] = state["exceptions"]
    expect_equal((result["reports"], "reopened_at" in row), ([], False))


@pytest.mark.parametrize("legacy", [False, True])
def test_a_failed_cycle_that_comes_back_is_reported_once_a_day(*, legacy: bool) -> None:
    lost = {"kind": "cycle_failed", "source": "gh", "error": "HTTP 502"}
    state, _ = run_cycle(new_state(), events=[lost])
    state["exceptions"][0]["last_reported_at"] = at_cycle(1)
    state, _ = run_cycle(run_cycle(state, 2)[0], 3)
    if legacy:
        # A row from before the rechecks has neither field.
        drop = {"recheck", "owed"}
        row = state["exceptions"][0]
        state["exceptions"] = [{key: row[key] for key in row if key not in drop}]
    expect_equal(open_names(state), [])
    state, result = run_cycle(state, 4, events=[lost])
    expect_equal((open_names(state), result["reports"]), (["cycle_failed"], []))


# Who can drop a recheck, and when.


def test_a_worker_that_ends_and_closes_its_issue_drops_no_check() -> None:
    state = launch_again(clear_row(failed_check()), 3)
    stalled = {"kind": "ended", "issue": 7, "thread_id": "t2", "outcome": "stalled"}
    closed = {"kind": "issue_closed", "issue": 7, "reason": "not_planned"}
    state, _ = run_cycle(state, 4, events=[stalled, closed], workers=[])
    expect_equal(recheck_result(state), "pending")


def test_an_old_drop_of_june_does_not_drop_the_recheck_of_a_reopened_issue() -> None:
    fields = {"disposition": "close", "reason": "not_planned"}
    state = clear_row(failed_check(), 2, **fields)
    state, _ = pick(state, 3)
    state = clear_row(state, 4, at=at_cycle(2), **fields)
    expect_equal(recheck_result(state), "pending")
    expect_equal(recheck_result(clear_row(state, 5, **fields)), "waived")


def test_a_reopened_issue_cannot_pass_the_limit_of_failed_rechecks() -> None:
    state, cycle = failed_check(), 2
    for number in range(LIMITS["failed_rechecks"]):
        red = receipt_of(state, cycle + 1, run=f"red-{number}", result="failed")
        state, _ = run_cycle(clear_row(state, cycle), cycle + 1, events=[red])
        cycle += 2
    state = clear_row(state, cycle, disposition="close", reason="not_planned")
    state, decision = pick(state, cycle + 1)
    expect_equal((decision["action"], open_names(state)), ("refuse", ["unknown"]))
    expect_equal(recheck_row(state)["failed"], LIMITS["failed_rechecks"])


# Old facts.


def test_the_same_failed_runs_count_once_also_after_a_clear() -> None:
    state = clear_row(failed_check())
    again = failure(1, step=CHECK, outcome="odd")
    state, result = run_cycle(state, 3, events=[again])
    expect_equal((open_names(state), result["decisions"][0]["action"]), ([], "ignored"))


def test_a_red_run_from_before_the_clear_is_not_a_failed_recheck() -> None:
    state = clear_row(failed_check(), 4)
    red = receipt_of(state, 3, result="failed")
    receipt, _ = run_cycle(copy.deepcopy(state), 5, events=[red])
    expect_equal((open_names(receipt), recheck_row(receipt)["failed"]), ([], 0))
    late = failure(2, step=CHECK, outcome="odd", at=at_cycle(3))
    news, _ = run_cycle(state, 5, events=[late])
    expect_equal((open_names(news), recheck_row(news)["failed"]), (["unknown"], 0))


def test_a_new_worker_is_the_pass_of_an_unguarded_launch() -> None:
    old = {"issue": 7, "clientRequestId": "r", "launch_cycle": "0"}
    state, _ = run_cycle(new_state(issue_bounds={}, pending_launch=old))
    state = clear_row({**state, "pending_launch": None})
    state = launch_again(state, 3)
    state, _ = run_cycle(state, 4, workers=[worker_read(7)])
    expect_equal((open_names(state), recheck_result(state)), ([], "passed"))


def test_a_launch_from_before_the_clear_is_not_the_new_launch() -> None:
    # The program finds an unguarded launch, and its worker goes live after June's clear.
    old = {"issue": 7, "clientRequestId": "r", "launch_cycle": "0"}
    state, _ = run_cycle(new_state(issue_bounds={}, pending_launch=old))
    expect_equal(open_names(state), ["unguarded_launch"])
    state = clear_row(state)
    state["pending_launch"] = None
    state["active_workers"].append({"issue": 7, "thread_id": "t2", "launch_cycle": "0"})
    state, _ = run_cycle(state, 3, workers=[worker_read(7)])
    expect_equal(recheck_result(state), "pending")


def test_a_closed_issue_does_not_take_a_held_slot_from_june() -> None:
    state, _ = run_cycle(new_state(merge_train={"active": {"issue": 7, "thread_id": "gone"}}))
    state, _ = run_cycle(state, 2, events=[{"kind": "issue_closed", "issue": 7}])
    [row] = state["exceptions"]
    expect_equal((open_names(state), "recheck" in row), (["unknown"], False))


def test_a_receipt_for_an_expired_exception_does_not_stop_the_cycle() -> None:
    receipt = receipt_of(failed_check(), 2, id="gone")
    _, result = run_cycle(failed_check(), 2, events=[receipt])
    expect_equal(result["decisions"], [{"exception": "gone", "action": "no such exception"}])


# Bounds and order.


def test_a_clear_of_another_exception_does_not_pass_the_limit_of_merges() -> None:
    state = clear_row(failed_check(), 2)
    state, _ = run_cycle(state, 3, events=[receipt_of(state)])
    event = {"merged_at": at_cycle(1), "reopened_at": at_cycle(3)}
    state, decision = pick(state, 4, issue=7, merges=LIMITS["merges_per_issue"], **event)
    expect_equal((decision["action"], open_names(state)), ("refuse", ["attempt_cap"]))


@pytest.mark.parametrize("merges", [{}, {"merges": 0}, {"merges": -1}, {"merges": "3"}])
def test_a_reopened_pick_without_its_number_of_merges_is_refused(merges: dict) -> None:
    with pytest.raises(rules.InputError, match="merges"):
        pick(new_state(), 4, merged_at=at_cycle(1), reopened_at=at_cycle(3), **merges)


def test_the_state_can_know_more_merges_than_the_pick() -> None:
    known = [
        {"issue": 7, "outcome": "merged", "head": HEAD, "finished_at": at_cycle(1)}
        for _ in range(LIMITS["merges_per_issue"])
    ]
    _, decision = pick(new_state(finished=known), 4, reopened_at=at_cycle(3), merges=1)
    expect_equal(decision["action"], "refuse")


def test_a_failed_recheck_stops_the_pick_of_the_same_cycle() -> None:
    state = launch_again(clear_row(failed_check()), 3)
    again = {"kind": "pick", "issue": 7, "reopened_at": at_cycle(5), "merges": 1}
    state, result = run_cycle(state, 4, events=[MERGED, again], workers=[])
    expect_equal((result["decisions"][-1]["action"], open_names(state)), ("refuse", ["unknown"]))


def test_a_held_slot_never_uses_up_the_clears_of_june() -> None:
    state, _ = run_cycle(new_state(merge_train={"active": {"issue": 7, "thread_id": "gone"}}))
    for cycle in range(2, LIMITS["failed_rechecks"] + 4):
        state = clear_row(state, cycle)
        expect_equal((open_names(state), recheck_row(state)["failed"]), (["unknown"], 0))


def test_a_healthy_cycle_keeps_the_clear_of_june() -> None:
    lost = {"kind": "cycle_failed", "source": "gh", "error": "HTTP 502"}
    state = clear_row(run_cycle(new_state(), events=[lost])[0])
    state, _ = run_cycle(state, 3)
    row = state["exceptions"][0]
    expect_equal((recheck_result(state), row["cleared"]["by"]), ("passed", "june"))


def test_a_second_abandon_needs_a_merge_after_it() -> None:
    state = launch_again(clear_row(abandoned()), 3)
    again = {**ABANDONED, "thread_id": "t2"}
    state = clear_row(run_cycle(state, 4, events=[again], workers=[])[0], 5)
    expect_equal(recheck_result(state), "pending")
    state = launch_again(state, 6, "t3")
    state, _ = run_cycle(state, 7, events=[{**MERGED, "thread_id": "t3"}], workers=[])
    expect_equal((open_names(state), recheck_result(state)), ([], "passed"))


def test_a_red_run_fails_no_row_of_another_check() -> None:
    state = failed_check()
    other = failure(2, step="Validate PR", outcome="odd")
    state, _ = run_cycle(state, 2, events=[other])
    clears = [{**CLEAR, "id": row["id"], "at": at_cycle(3)} for row in state["exceptions"]]
    state, _ = run_cycle(state, 3, events=clears)
    red = receipt_of(state, 4, result="failed", run="red")
    state, _ = run_cycle(state, 4, events=[red])
    expect_equal([recheck_result(state, row) for row in (0, 1)], ["failed", "pending"])


def test_a_red_run_does_not_open_a_settled_row_again() -> None:
    state = launch_again(clear_row(failed_check()), 3)
    state, _ = run_cycle(state, 4, events=[receipt_of(state, 4), MERGED], workers=[])
    later = [failure(f"later-{number}", step=CHECK) for number in range(BOUND)]
    state, _ = run_cycle(state, 5, events=later)
    expect_equal(open_names(state), ["repeat_failure"])
    row = state["exceptions"][1]
    clear = {**CLEAR, "id": row["id"], "at": at_cycle(6)}
    state, _ = run_cycle(state, 6, events=[clear])
    red = {**receipt_of(state, 7, result="failed", run="red"), "id": row["id"]}
    state, _ = run_cycle(state, 7, events=[red])
    expect_equal([recheck_result(state, row) for row in (0, 1)], ["passed", "failed"])


def _reopened_at_the_limit(state: dict, cycle: int, merged: int = 2) -> tuple[dict, str]:
    merges, opened = LIMITS["merges_per_issue"], at_cycle(cycle - 0.5)
    at = at_cycle(merged)
    state, decision = pick(state, cycle, merges=merges, merged_at=at, reopened_at=opened)
    return state, decision["action"]


def test_an_older_relaunch_on_the_row_does_not_pass_the_merge_cap() -> None:
    old = [{"issue": 7, "outcome": "stalled"}] * LIMITS["worker_attempts_per_issue"]
    state = clear_row(pick(new_state(finished=old), 1)[0], 4)
    for cycle in (6, 9):
        state, action = _reopened_at_the_limit(state, cycle)
        expect_equal(action, "refuse")
        state, _ = run_cycle(state, cycle + 1, events=[{"kind": "issue_closed", "issue": 7}])


@pytest.mark.parametrize(
    ("later", "at", "action"),
    [
        ({"disposition": "close", "reason": "not_planned"}, 6, "refuse"),
        ({"disposition": "close"}, 6, "refuse"),
        ({"disposition": "blocked_human"}, 6, "refuse"),
        ({"disposition": "close"}, 4.5, "launch"),
        ({"disposition": "relaunch"}, 6, "launch"),
        # Without a time, the guard cannot tell that the clear is newer.
        ({"disposition": "close", "at": None}, 6, "launch"),
    ],
)
def test_only_a_later_clear_ends_the_relaunch_of_the_merge_cap(
    later: dict, at: float, action: str
) -> None:
    state = clear_row(_reopened_at_the_limit(new_state(), 4)[0], 5)
    state = clear_row(state, 6, **{"at": at_cycle(at), **later})
    expect_equal(_reopened_at_the_limit(state, 8)[1], action)


def test_a_merge_after_the_relaunch_ends_it_when_the_count_is_old() -> None:
    # The runner still reports the count from before the last merge.
    state = clear_row(_reopened_at_the_limit(new_state(), 4)[0], 5)
    expect_equal(_reopened_at_the_limit(state, 8, merged=7)[1], "refuse")


@pytest.mark.parametrize(
    ("disposition", "action"), [("blocked_human", "launch"), ("close", "refuse")]
)
def test_a_released_label_lets_a_spent_merge_cap_launch(disposition: str, action: str) -> None:
    state = clear_row(_reopened_at_the_limit(new_state(), 4)[0], 5)
    recheck_row(state)["failed"] = LIMITS["failed_rechecks"]
    state, _ = _reopened_at_the_limit(state, 7, merged=6)
    state = clear_row(state, 8, disposition=disposition)
    state, again = _reopened_at_the_limit(state, 9, merged=6)
    expect_equal(again, action)
    # The next merge ends it, as it ends a relaunch.
    expect_equal(_reopened_at_the_limit(state, 12, merged=11)[1], "refuse")
