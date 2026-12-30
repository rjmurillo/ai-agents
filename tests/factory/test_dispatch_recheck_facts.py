"""A recheck takes no proof from facts that arrive late, twice, or for something else."""

from __future__ import annotations

import copy

import pytest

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
    ABANDONED,
    CHECK,
    CLEAR,
    MERGED,
    abandoned,
    at_cycle,
    clear_row,
    failed_check,
    launch_again,
    receipt_of,
    recheck_result,
    recheck_row,
)
from tests.lib.expectations import expect_equal


def test_an_old_clear_does_not_cover_a_later_failure() -> None:
    state = clear_row(failed_check())
    state, _ = run_cycle(state, 3, events=[receipt_of(state, result="failed")])
    expect_equal(open_names(clear_row(copy.deepcopy(state), 4, at=at_cycle(3))), ["unknown"])
    for fields in ({"at": at_cycle(2)}, {"at": None}):
        replayed = clear_row(state, 4, **fields)
        expect_equal((open_names(replayed), recheck_result(replayed)), (["unknown"], "failed"))
    expect_equal(open_names(clear_row(state, 4)), [])


def test_the_close_of_the_merge_leaves_a_failed_recheck_with_june() -> None:
    state = launch_again(clear_row(failed_check()), 3)
    state, _ = run_cycle(state, 4, events=[MERGED], workers=[])
    closed = {"kind": "issue_closed", "issue": 7, "reason": "completed"}
    state, _ = run_cycle(state, 5, events=[closed])
    expect_equal((open_names(state), recheck_result(state)), (["unknown"], "failed"))


def test_a_worker_cannot_drop_its_recheck_when_it_closes_the_issue() -> None:
    state = launch_again(clear_row(failed_check()), 3)
    closed = {"kind": "issue_closed", "issue": 7, "reason": "not_planned"}
    state, _ = run_cycle(state, 4, events=[closed], workers=[worker_read(7)])
    expect_equal(recheck_result(state), "pending")


def test_a_merge_after_the_work_was_dropped_goes_back_to_june() -> None:
    state = clear_row(failed_check(), disposition="close", reason="duplicate")
    expect_equal(recheck_result(state), "waived")
    state["finished"].append({"issue": 7, "outcome": "merged", "finished_at": at_cycle(3)})
    state, _ = run_cycle(state, 4)
    expect_equal((open_names(state), recheck_result(state)), (["unknown"], "failed"))


def test_a_pass_counts_only_for_the_head_that_merged() -> None:
    state = launch_again(clear_row(failed_check()), 3)
    state, _ = run_cycle(state, 4, events=[receipt_of(state, 4)], workers=[worker_read(7)])
    expect_equal(recheck_result(state), "passed")
    other: dict = {**MERGED, "head": "b" * 40}
    failed, _ = run_cycle(copy.deepcopy(state), 5, events=[other], workers=[])
    expect_equal((open_names(failed), recheck_result(failed)), (["unknown"], "failed"))
    moved = receipt_of(state, 5, head=other["head"], run="run-10")
    state, _ = run_cycle(state, 5, events=[moved, other], workers=[])
    expect_equal(open_names(state), [])
    expect_equal(recheck_row(state)["merged"], other["head"])


def test_an_older_pass_does_not_replace_a_newer_one() -> None:
    state = launch_again(clear_row(failed_check()), 3)
    newer = receipt_of(state, 5, head="b" * 40, run="run-10")
    state, _ = run_cycle(state, 5, events=[newer, receipt_of(state, 4)], workers=[worker_read(7)])
    proof = recheck_row(state)["proof"]
    expect_equal(proof["head"], newer["head"])


def test_late_news_of_a_merge_settles_the_work() -> None:
    state = clear_row(abandoned())
    late = {**MERGED, "thread_id": "t", "finished_at": at_cycle(0)}
    state, _ = run_cycle(state, 3, events=[late])
    expect_equal((open_names(state), recheck_result(state)), ([], "passed"))


def test_a_later_failure_takes_back_a_pass_before_the_merge() -> None:
    state = launch_again(clear_row(failed_check()), 3)
    state, _ = run_cycle(state, 4, events=[receipt_of(state, 4)], workers=[worker_read(7)])
    red = receipt_of(state, 5, run="run-10", result="failed")
    state, _ = run_cycle(state, 5, events=[red], workers=[worker_read(7)])
    expect_equal((open_names(state), recheck_result(state)), (["unknown"], "failed"))


@pytest.mark.parametrize("step", ["merge_train", "launch"])
def test_a_receipt_closes_only_the_recheck_of_a_check(step: str) -> None:
    state, _ = run_cycle(new_state(), events=[failure(1, step=step, outcome="odd")])
    state = clear_row(state)
    receipt = receipt_of(state, 2, step=step)
    state, result = run_cycle(state, 2, events=[receipt])
    expect_equal(result["decisions"][-1]["action"], "not a recheck")
    expect_equal(recheck_result(state), "pending")


def test_a_launch_step_does_not_pass_on_the_worker_that_was_live_before() -> None:
    odd = failure(1, outcome="odd", thread_id="t")
    state, _ = run_cycle(
        new_state({"issue": 7, "thread_id": "t"}), events=[odd], workers=[worker_read(7)]
    )
    clear = {**CLEAR, "id": state["exceptions"][0]["id"], "at": at_cycle(2)}
    state, _ = run_cycle(state, 2, events=[clear], workers=[worker_read(7)])
    state, _ = run_cycle(state, 3, workers=[worker_read(7, progress=3)])
    expect_equal(recheck_result(state), "pending")


def test_june_hears_of_a_second_abandon_in_the_same_cycle() -> None:
    state = abandoned()
    told = {"kind": "reported", "id": state["exceptions"][0]["id"]}
    state, _ = run_cycle(state, 2, events=[told])
    state = launch_again(clear_row(state, 3), 4)
    state, result = run_cycle(state, 5, events=[{**ABANDONED, "thread_id": "t2"}], workers=[])
    expect_equal([row["id"] for row in result["reports"]], [told["id"]])


def test_a_run_that_never_started_passes_with_the_merge() -> None:
    state = new_state()
    for number in range(LIMITS["same_failure"]):
        row = failure(number, step="send", outcome="never_started")
        state, _ = run_cycle(state, number + 1, events=[row])
    expect_equal(open_names(state), ["repeat_failure"])
    state = launch_again(clear_row(state, 4), 5)
    state, _ = run_cycle(state, 6, events=[MERGED], workers=[])
    expect_equal((open_names(state), recheck_result(state)), ([], "passed"))


def test_an_abandon_that_a_merge_settled_does_not_stop_a_reopened_issue() -> None:
    fields: dict = {"merged_at": at_cycle(3), "reopened_at": at_cycle(4), "merges": 1}
    kept = {
        "issue": 7,
        "outcome": "abandoned",
        "abandoned_at": at_cycle(1),
        "finished_at": at_cycle(1),
    }
    for state in (new_state(), new_state(finished=[kept])):
        _, decision = pick(state, 5, abandoned_at=at_cycle(1), **fields)
        expect_equal((decision["action"], decision["exceptions"]), ("launch", []))
    _, decision = pick(new_state(), 6, abandoned_at=at_cycle(5), **fields)
    expect_equal(decision["action"], "refuse")


def test_a_body_edit_cannot_pass_the_limit_of_failed_rechecks() -> None:
    state = abandoned()
    spent = {
        "result": "failed",
        "failed": LIMITS["failed_rechecks"],
        "since": at_cycle(1),
        "cycle": 1,
    }
    state["exceptions"][0]["recheck"] = spent
    state, decision = pick(state, 3, body_edited_at=at_cycle(2))
    expect_equal((decision["action"], open_names(state)), ("refuse", ["abandoned"]))


def test_a_new_failure_of_the_train_stays_with_june_when_the_slot_is_free() -> None:
    state = new_state(merge_train={"active": {"issue": 7, "thread_id": "gone"}})
    state = clear_row(run_cycle(state)[0])
    state["merge_train"]["active"] = None
    state = clear_row(state, 3)
    red = failure(9, step="merge_train", outcome="odd")
    state, _ = run_cycle(state, 4, events=[red])
    expect_equal((open_names(state), recheck_result(state)), (["unknown"], "failed"))


def test_an_unguarded_launch_passes_with_a_merge_that_came_before_its_exception() -> None:
    rogue = {"issue": 7, "thread_id": "t2"}
    state, _ = run_cycle(
        new_state(issue_bounds={}, active_workers=[rogue]), 1, workers=[worker_read(7)]
    )
    expect_equal(open_names(state), ["unguarded_launch"])
    clear = {**CLEAR, "id": state["exceptions"][0]["id"], "at": at_cycle(2)}
    state, _ = run_cycle(state, 2, events=[clear], workers=[worker_read(7)])
    early = {**MERGED, "finished_at": at_cycle(0)}
    state, _ = run_cycle(state, 3, events=[early], workers=[])
    expect_equal((open_names(state), recheck_result(state)), ([], "passed"))


def test_a_free_slot_does_not_pass_the_step_that_stuck_its_holder() -> None:
    owner = {"issue": 7, "thread_id": "t", "launch_cycle": 0}
    state = new_state(owner, merge_train={"active": {"issue": 7, "thread_id": "t"}})
    for cycle in range(1, LIMITS["same_failure"] + 1):
        red = failure(cycle, thread_id="t", step=CHECK)
        state, _ = run_cycle(state, cycle, events=[red], workers=[worker_read(7)])
    # The worker is lost, June clears the row, and only then the runner frees the slot.
    state["active_workers"] = []
    state = clear_row(run_cycle(state, 5)[0], 6)
    state["merge_train"]["active"] = None
    state, _ = run_cycle(state, 7)
    expect_equal((open_names(state), recheck_result(state)), ([], "pending"))
    state, decision = pick(state, 8)
    expect_equal([row["step"] for row in decision["rechecks"]], [CHECK])
    state, _ = run_cycle(state, 9, events=[receipt_of(state, 9)])
    expect_equal(recheck_result(state), "passed")
