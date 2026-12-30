"""Check who frees the active merge train slot, and who hears about a slot with no worker.

Issue #8609. A slot that nobody frees stops every later PR with no signal.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from scripts.factory import dispatch_rules as rules
from tests.factory.dispatch_guard_helpers import (
    LIMITS,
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
