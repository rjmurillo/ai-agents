"""A recheck takes no proof from facts that arrive late, twice, or for something else."""

from __future__ import annotations

import copy

import pytest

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
    expect_equal((open_names(state), recheck_result(state)), ([], "passed"))


def test_an_older_pass_of_the_same_head_does_not_replace_a_newer_one() -> None:
    state = launch_again(clear_row(failed_check()), 3)
    events = [receipt_of(state, 5, run="run-10"), receipt_of(state, 4)]
    state, _ = run_cycle(state, 5, events=events, workers=[worker_read(7)])
    expect_equal(owed_row(state)["passes"], {HEAD: {"run": "run-10", "at": at_cycle(5)}})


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


def test_a_receipt_closes_only_the_recheck_of_a_check() -> None:
    state, _ = run_cycle(new_state(), events=[failure(1, outcome="odd")])
    state = clear_row(state)
    state, result = run_cycle(state, 2, events=[receipt_of(state, 2, step="launch")])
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


@pytest.mark.parametrize(("edited", "action"), [(4, "launch"), (0.5, "refuse")])
def test_a_body_edit_closes_an_abandon_also_after_a_late_merge(edited: float, action: str) -> None:
    late = {**MERGED, "thread_id": ABANDONED["thread_id"]}
    state, _ = run_cycle(abandoned(), 2, events=[late], workers=[])
    times: dict = {
        "abandoned_at": at_cycle(1),
        "merged_at": at_cycle(2),
        "reopened_at": at_cycle(3),
    }
    _, decision = pick(state, 5, body_edited_at=at_cycle(edited), merges=1, **times)
    expect_equal(decision["action"], action)


@pytest.mark.parametrize("cause", ["merge", "recheck"])
@pytest.mark.parametrize(("edited", "action"), [(1.5, "refuse"), (6, "launch")])
def test_a_body_edit_counts_once(cause: str, edited: float, action: str) -> None:
    ticket = {"issue": 7, "thread_id": "t"}
    first = {**ABANDONED, "abandoned_at": at_cycle(1), "step": CHECK, "head": HEAD}
    state, _ = run_cycle(new_state(ticket), events=[first], workers=[])
    state, decision = pick(state, 2, body_edited_at=at_cycle(1.5), abandoned_at=at_cycle(1))
    expect_equal(decision["action"], "launch")
    # The work comes back to June: a merge with no pass, or a failed recheck.
    news: dict = receipt_of(state, 4, result="failed")
    if cause == "merge":
        news = {**MERGED, "finished_at": at_cycle(4)}
        state["active_workers"].append({**ticket, "thread_id": "t2", "launch_cycle": "2"})
    state, _ = run_cycle(state, 4, events=[news], workers=[])
    expect_equal(open_names(state), ["abandoned"])
    again: dict = {"merged_at": at_cycle(4), "reopened_at": at_cycle(5), "merges": 1}
    fields = {"abandoned_at": at_cycle(1), **(again if cause == "merge" else {})}
    _, decision = pick(state, 9, body_edited_at=at_cycle(edited), **fields)
    expect_equal(decision["action"], action)


@pytest.mark.parametrize(("edited", "action"), [(4, "refuse"), (7, "launch")])
def test_the_row_keeps_the_time_of_its_abandon(edited: float, action: str) -> None:
    # The pick gives the time of an older abandon from the archive.
    ticket = {"issue": 7, "thread_id": "t"}
    second = {**ABANDONED, "abandoned_at": at_cycle(6), "step": CHECK, "head": HEAD}
    state, _ = run_cycle(new_state(ticket), 8, events=[second], workers=[])
    late = {**MERGED, "thread_id": "t", "finished_at": at_cycle(8.5)}
    state, _ = run_cycle(state, 9, events=[late], workers=[])
    times: dict = {"merged_at": at_cycle(8.5), "reopened_at": at_cycle(9.5), "merges": 1}
    times.update(abandoned_at=at_cycle(1), body_edited_at=at_cycle(edited))
    _, decision = pick(copy.deepcopy(state), 11, **times)
    expect_equal(decision["action"], action)
    # A row from an older state has no such time, so its opening at 8 counts.
    del state["exceptions"][0]["abandoned_at"]
    _, decision = pick(state, 11, **times)
    expect_equal(decision["action"], "refuse")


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


def _stuck_holder(**fields: Value) -> dict:
    """Let the train holder fail one step until the guard tells June, in cycle 3.

    Returns:
        The state after that cycle.
    """
    owner = {"issue": 7, "thread_id": "t", "launch_cycle": 0}
    state = new_state(owner, merge_train={"active": {"issue": 7, "thread_id": "t"}})
    for cycle in range(1, LIMITS["same_failure"] + 1):
        red = {**failure(cycle, thread_id="t", step=CHECK), **fields}
        state, _ = run_cycle(state, cycle, events=[red], workers=[worker_read(7)])
    return state


def _clear_holder(state: dict) -> dict:
    # June clears the row in cycle 4, and the worker of the holder is live.
    event = {**CLEAR, "id": state["exceptions"][0]["id"], "at": at_cycle(4)}
    return run_cycle(state, 4, events=[event], workers=[worker_read(7)])[0]


def test_a_free_slot_does_not_pass_the_step_that_stuck_its_holder() -> None:
    state = _stuck_holder()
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


@pytest.mark.parametrize(
    ("head", "expected"), [(HEAD, ([], "passed")), ("b" * 40, (["unknown"], "failed"))]
)
def test_a_pass_from_before_the_clear_counts_only_on_the_merged_head(
    head: str, expected: tuple[list[str], str]
) -> None:
    # The holder repairs its own check and merges, so no later run of the check exists.
    merge = {**MERGED, "thread_id": "t", "finished_at": at_cycle(4)}
    closed = {"kind": "issue_closed", "issue": 7}
    state = _stuck_holder()
    events = [receipt_of(state, 4, head=head), merge, closed]
    state, _ = run_cycle(state, 5, events=events, workers=[])
    # The slot passes in the next cycle.
    state, _ = run_cycle(state, 6)
    expect_equal((open_names(state), recheck_result(state)), expected)


def test_a_failure_counts_from_the_end_of_its_run() -> None:
    # The check passed after its last failure and before the cycle that read both.
    minutes = {number: f"2026-12-29T00:{number}:00+00:00" for number in (10, 20)}
    state = _clear_holder(_stuck_holder(at=minutes[10]))
    early = receipt_of(state, at=minutes[20])
    merge = {**MERGED, "thread_id": "t"}
    state, _ = run_cycle(state, 5, events=[early, merge], workers=[])
    expect_equal((open_names(state), recheck_result(state)), ([], "passed"))


def test_a_failed_recheck_stays_with_june_when_the_slot_is_free() -> None:
    state = _clear_holder(_stuck_holder())
    red = receipt_of(state, 5, result="failed")
    state, _ = run_cycle(state, 5, events=[red], workers=[worker_read(7)])
    state["active_workers"] = []
    state, _ = run_cycle(state, 6, workers=[])
    state["merge_train"]["active"] = None
    state, _ = run_cycle(state, 7)
    expect_equal((open_names(state), recheck_result(state)), (["unknown"], "failed"))
    expect_equal(recheck_row(state)["failed"], 1)


def test_a_holder_with_no_known_step_still_owes_its_work() -> None:
    state = _stuck_holder(step=None, outcome="never_started")
    state["merge_train"]["active"] = None
    state, _ = run_cycle(_clear_holder(state), 5, workers=[worker_read(7)])
    expect_equal((open_names(state), recheck_result(state)), ([], "pending"))
    merge = {**MERGED, "thread_id": "t"}
    state, _ = run_cycle(state, 6, events=[merge], workers=[])
    expect_equal(recheck_result(state), "passed")


def test_late_news_of_a_merge_on_another_head_takes_back_an_old_pass() -> None:
    # The check failed in cycle 1 and passed in cycle 2. Another head merged before June's clear.
    state = clear_row(failed_check(), 4)
    state, _ = run_cycle(state, 5, events=[receipt_of(state, 2, head="b" * 40)])
    expect_equal(recheck_result(state), "passed")
    state["finished"].append(
        {"issue": 7, "outcome": "merged", "head": HEAD, "finished_at": at_cycle(3)}
    )
    state, _ = run_cycle(state, 6)
    expect_equal((open_names(state), recheck_result(state)), (["unknown"], "failed"))


def test_late_news_of_an_old_failure_does_not_make_an_old_pass_new() -> None:
    state = clear_row(failed_check(), 4)
    state, _ = run_cycle(state, 6, events=[receipt_of(state, 6, result="failed")])
    late = failure(2, step=CHECK, outcome="odd", at=at_cycle(2))
    state = clear_row(run_cycle(state, 7, events=[late])[0], 8)
    state, _ = run_cycle(state, 9, events=[receipt_of(state, 3, run="run-10")])
    expect_equal(recheck_result(state), "pending")


def test_a_stall_with_no_step_does_not_make_a_green_check_old() -> None:
    stalled = {"kind": "ended", "issue": 7, "thread_id": "t", "outcome": "stalled"}
    state, _ = run_cycle(_stuck_holder(), 5, events=[stalled], workers=[worker_read(7)])
    merge = {**MERGED, "thread_id": "t", "finished_at": at_cycle(6)}
    state, _ = run_cycle(state, 6, events=[merge], workers=[])
    state = clear_row(state, 7)
    state, _ = run_cycle(state, 8, events=[receipt_of(state, 4)])
    expect_equal((open_names(state), recheck_result(state)), ([], "passed"))
