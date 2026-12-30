"""Check who frees the active merge train slot, and who hears about a slot with no worker.

Issue #8609. A slot that nobody frees stops every later PR with no signal.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from scripts.factory import dispatch_rules as rules
from tests.factory.dispatch_guard_helpers import (
    LIMITS,
    failure,
    new_state,
    open_names,
    run_cycle,
    worker_read,
)
from tests.lib.expectations import expect_equal

if TYPE_CHECKING:
    from tests.factory.dispatch_guard_helpers import Value


def test_a_merge_frees_the_train_slot_of_its_worker() -> None:
    train = {"waiting": [{"issue": 8}], "active": {"issue": 7, "thread_id": "t"}}
    end = {"kind": "ended", "issue": 7, "thread_id": "t", "outcome": "merged", "evidence": ["sha"]}
    state, _ = run_cycle(
        new_state({"issue": 7}, {"issue": 8}, merge_train=train),
        events=[end],
        workers=[worker_read(7), worker_read(8)],
    )
    expect_equal(state["merge_train"], {"waiting": [{"issue": 8}], "active": None})
    expect_equal(open_names(state), [])


def test_a_merge_of_one_worker_keeps_the_train_slot_of_another() -> None:
    train = {"waiting": [], "active": {"issue": 8, "thread_id": "t"}}
    end = {"kind": "ended", "issue": 7, "thread_id": "t", "outcome": "merged", "evidence": ["sha"]}
    state, _ = run_cycle(
        new_state({"issue": 7}, {"issue": 8}, merge_train=train),
        events=[end],
        workers=[worker_read(7), worker_read(8)],
    )
    expect_equal(state["merge_train"]["active"], {"issue": 8, "thread_id": "t"})
    expect_equal(open_names(state), [])


def test_a_late_merge_frees_the_train_slot_that_names_its_thread() -> None:
    old = {"issue": 7, "thread_id": "old", "outcome": "stalled"}
    train = {"waiting": [], "active": {"issue": 7, "thread_id": "old"}}
    end = {"kind": "ended", "issue": 7, "thread_id": "old", "outcome": "merged", "evidence": ["s"]}
    state, _ = run_cycle(new_state(finished=[old], merge_train=train), events=[end], workers=[])
    expect_equal(state["merge_train"]["active"], None)
    expect_equal(open_names(state), [])


@pytest.mark.parametrize("holder", [{"issue": 9}, {"issue": 7, "thread_id": "gone"}])
def test_a_train_slot_with_no_live_worker_reaches_june_without_a_pick(holder: dict) -> None:
    owner = {"issue": 7, "thread_id": "t", "launch_cycle": 0}
    state = new_state(owner, merge_train={"waiting": [], "active": holder})
    state, _ = run_cycle(state, workers=[worker_read(7)])
    expect_equal(open_names(state), ["unknown"])
    expect_equal(state["exceptions"][0]["step"], "merge_train")
    # The grant can still act, so only the runner or a verified merge frees the slot.
    expect_equal(state["merge_train"]["active"], holder)
    state, _ = run_cycle(state, 2, workers=[worker_read(7)])
    expect_equal(len(state["exceptions"]), 1)


def test_a_merge_keeps_a_train_slot_that_names_no_thread_and_tells_june() -> None:
    # The slot can belong to another thread, and the grant of that thread can still act.
    state = new_state({"issue": 7}, merge_train={"waiting": [], "active": {"issue": 7}})
    end = {"kind": "ended", "issue": 7, "thread_id": "t", "outcome": "merged", "evidence": ["sha"]}
    state, _ = run_cycle(state, events=[end], workers=[worker_read(7)])
    expect_equal(state["merge_train"]["active"], {"issue": 7})
    expect_equal(open_names(state), ["unknown"])


def test_a_closed_issue_that_holds_the_train_keeps_one_exception() -> None:
    train = {"waiting": [], "active": {"issue": 7, "thread_id": "gone"}}
    closed = {"kind": "issue_closed", "issue": 7, "evidence": "closed"}
    state, _ = run_cycle(new_state(merge_train=train), workers=[])
    for cycle in (2, 3, 3):
        state, _ = run_cycle(state, cycle, events=[closed], workers=[])
    expect_equal(len(state["exceptions"]), 1)
    expect_equal(open_names(state), ["unknown"])
    state["merge_train"]["active"] = None
    state, _ = run_cycle(state, 4, events=[closed], workers=[])
    expect_equal(open_names(state), [])


@pytest.mark.parametrize("issue", ["x", 7.5, None])
def test_a_train_slot_with_a_bad_issue_does_not_stop_later_cycles(issue: Value) -> None:
    state = new_state(merge_train={"waiting": [], "active": {"issue": issue, "thread_id": "t"}})
    state, _ = run_cycle(state, workers=[])
    expect_equal(open_names(state), ["unknown"])
    state["merge_train"]["active"] = None
    clear = {
        "kind": "clear",
        "id": state["exceptions"][0]["id"],
        "by": "June",
        "disposition": "close",
        "evidence": "the slot is free",
    }
    state, _ = run_cycle(state, 2, events=[clear], workers=[])
    state, _ = run_cycle(state, 3, workers=[])
    expect_equal(open_names(state), [])


def test_a_merge_with_no_thread_is_refused() -> None:
    end = {"kind": "ended", "issue": 7, "outcome": "merged", "evidence": ["sha"]}
    with pytest.raises(rules.InputError, match="thread_id"):
        run_cycle(new_state({"issue": 7}), events=[end], workers=[worker_read(7)])


def test_a_closed_issue_of_a_stuck_holder_keeps_one_exception() -> None:
    train = {"waiting": [], "active": {"issue": 7, "thread_id": "t"}}
    owner = {"issue": 7, "thread_id": "t", "launch_cycle": 0}
    state = new_state(owner, merge_train=train)
    bound = LIMITS["cycles_without_progress"]
    closed = {"kind": "issue_closed", "issue": 7, "evidence": "closed"}
    for cycle in range(1, bound + 8):
        events = [closed] if cycle > bound else []
        state, _ = run_cycle(state, cycle, events=events, workers=[worker_read(7)])
    expect_equal([row["step"] for row in state["exceptions"]], ["merge_train"])
    expect_equal(len(state["active_workers"]), 1)


def _stuck_holder() -> dict:
    owner = {"issue": 7, "thread_id": "t", "launch_cycle": 0}
    return new_state(owner, merge_train={"waiting": [], "active": {"issue": 7, "thread_id": "t"}})


def _fail_until_stuck(state: dict, first: int = 1, **fields: Value) -> tuple[dict, dict, int]:
    """Give the holder the same failure until the guard would end it.

    Returns:
        The next state, the result of the last cycle, and the number of that cycle.
    """
    last = first + LIMITS["same_failure"] - 1
    result: dict = {}
    for cycle in range(first, last + 1):
        event = failure(cycle, thread_id="t", **fields)
        state, result = run_cycle(state, cycle, events=[event], workers=[worker_read(7)])
    return state, result, last


def test_the_exception_of_a_stuck_holder_names_the_failed_step() -> None:
    state, result, _ = _fail_until_stuck(_stuck_holder(), step="Run Python Tests")
    text = "same_failure while the worker holds the train"
    # June reads the report, and the report does not carry the step or the pointer of the row.
    expect_equal(
        [row["evidence"] for row in result["reports"]],
        [f"{text}, last stuck on failed step: Run Python Tests"],
    )
    row = state["exceptions"][0]
    expect_equal(row["failed_step"], "Run Python Tests")
    # The row keeps its own step, so the guard finds the same row again.
    expect_equal((row["step"], row["pointer"]), ("merge_train", "run-3"))


@pytest.mark.parametrize("progress", [None, "a new commit"])
def test_a_later_stall_with_no_step_keeps_the_failed_step_of_the_holder(progress: Value) -> None:
    # New work can pass the step, so the text gives the name as history.
    state, _, last = _fail_until_stuck(_stuck_holder(), step="lint")
    for cycle in range(last + 1, last + LIMITS["cycles_without_progress"] + 2):
        state, _ = run_cycle(state, cycle, workers=[worker_read(7, progress=progress)])
    expect_equal(
        [row["evidence"] for row in state["exceptions"]],
        ["no_handoff while the worker holds the train, last stuck on failed step: lint"],
    )


def test_a_failure_of_a_still_holder_names_the_step_in_the_same_cycle() -> None:
    # The guard reads the failures first, so the stall of the same cycle writes last.
    state, bound = _stuck_holder(), LIMITS["cycles_without_progress"]
    for cycle in range(1, bound + 2):
        state, _ = run_cycle(state, cycle, workers=[worker_read(7)])
    expect_equal(state["exceptions"][0]["failed_step"], None)
    state, _, _ = _fail_until_stuck(state, bound + 2, step="lint")
    expect_equal(
        [row["evidence"] for row in state["exceptions"]],
        ["no_handoff while the worker holds the train, last stuck on failed step: lint"],
    )


def test_a_stuck_holder_that_loses_its_worker_keeps_the_failed_step() -> None:
    state, _, last = _fail_until_stuck(_stuck_holder(), step="lint")
    state["active_workers"] = []
    state, _ = run_cycle(state, last + 1, workers=[])
    expect_equal(
        [row["evidence"] for row in state["exceptions"]],
        ["the train slot names no live worker, last stuck on failed step: lint"],
    )


def test_a_new_failed_step_replaces_the_old_one() -> None:
    state, _, last = _fail_until_stuck(_stuck_holder(), step="lint")
    state, _, _ = _fail_until_stuck(state, last + 1, step="build")
    expect_equal([row["failed_step"] for row in state["exceptions"]], ["build"])


def test_a_failure_below_the_bound_does_not_change_the_step_that_stuck_the_holder() -> None:
    state, _, last = _fail_until_stuck(_stuck_holder(), step="lint")
    once = failure("once", thread_id="t", step="build")
    state, _ = run_cycle(state, last + 1, events=[once], workers=[worker_read(7)])
    for cycle in range(last + 2, last + LIMITS["cycles_without_progress"] + 1):
        state, _ = run_cycle(state, cycle, workers=[worker_read(7)])
    expect_equal(
        [row["evidence"] for row in state["exceptions"]],
        ["no_handoff while the worker holds the train, last stuck on failed step: lint"],
    )


def test_a_stuck_holder_with_no_known_step_does_not_keep_an_old_name() -> None:
    state, _, last = _fail_until_stuck(_stuck_holder(), step="lint")
    state, _, _ = _fail_until_stuck(state, last + 1, step=None)
    expect_equal(
        [(row["evidence"], row["failed_step"]) for row in state["exceptions"]],
        [("same_failure while the worker holds the train", None)],
    )


@pytest.mark.parametrize("outcome", ["abandoned", "stalled"])
def test_an_end_of_the_holder_names_its_step_only_when_it_has_one(outcome: str) -> None:
    end = {"kind": "ended", "issue": 7, "thread_id": "t", "outcome": outcome, "evidence": ["x"]}
    text = f"{outcome} while the worker holds the train"
    state, _ = run_cycle(_stuck_holder(), events=[end], workers=[worker_read(7)])
    expect_equal([row["evidence"] for row in state["exceptions"]], [text])
    named = {**end, "step": "lint"}
    state, _ = run_cycle(_stuck_holder(), events=[named], workers=[worker_read(7)])
    expect_equal(
        [row["evidence"] for row in state["exceptions"]],
        [f"{text}, last stuck on failed step: lint"],
    )
