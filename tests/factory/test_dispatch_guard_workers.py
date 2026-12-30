"""Check the clocks of silent workers, stuck workers, and launches in the dispatch guard.

Issues #8609 and #8610. The dispatcher is prose that a model follows, so these tests hold
the caps, the counts, and the routes in the program that writes the next state.
"""

from __future__ import annotations

import copy
from typing import TYPE_CHECKING

import pytest

from scripts.factory import dispatch_rules as rules
from tests.factory.dispatch_guard_helpers import (
    LIMITS,
    LOST,
    failure,
    new_state,
    open_names,
    pick,
    pick_capped,
    run_cycle,
    worker_read,
)
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from tests.factory.dispatch_guard_helpers import Value

# Workers that say nothing.


def _silent(state: dict, cycles: int, start: int = 1, **read: Value) -> tuple[dict, dict]:
    result: dict = {}
    row = {"issue": 7, "readable": False, **read}
    for cycle in range(start, start + cycles):
        state, result = run_cycle(state, cycle, workers=[row])
    return state, result


def test_worker_7597_frees_its_slot_and_requeues() -> None:
    limit = LIMITS["unreadable_cycles"]
    worker = {"issue": 7597, "thread_id": LOST}
    row = {"issue": 7597, "readable": False, "progress": "comment of 2026-12-26"}
    state = new_state(worker)
    for cycle in range(1, limit):
        state, _ = run_cycle(state, cycle, workers=[row])
    expect_equal(len(state["active_workers"]), 1)
    pick = {"kind": "pick", "issue": 7597}
    state, result = run_cycle(state, limit, workers=[row], events=[pick])
    expect_equal(state["active_workers"], [])
    entry = state["finished"][0]
    expect_equal((entry["outcome"], entry["reason"]), ("stalled", "unreadable"))
    expect(LOST in entry["evidence"][0], "the evidence does not name the lost thread")
    expect_equal([row.get("route") for row in result["decisions"]], ["fresh_worker", None])
    expect_equal(result["decisions"][-1]["action"], "launch")
    expect_equal(result["decisions"][-1]["earlier_threads"], [LOST])


def test_an_unreadable_worker_with_an_open_pr_gets_a_takeover() -> None:
    _, result = _silent(new_state({"issue": 7}), LIMITS["unreadable_cycles"], open_pr=9)
    expect_equal(result["decisions"][0]["route"], "takeover")


@pytest.mark.parametrize(
    "between",
    [
        {"workers": [worker_read(7)]},
        {"workers": [{"issue": 7, "readable": False, "progress": "new push"}]},
    ],
    ids=["a good read", "new work on GitHub"],
)
def test_a_sign_of_life_restarts_the_unreadable_count(between: dict) -> None:
    limit = LIMITS["unreadable_cycles"]
    state, _ = _silent(new_state({"issue": 7}), limit - 1)
    state, _ = run_cycle(state, limit, **between)
    state, _ = run_cycle(state, limit + 1, workers=[{"issue": 7, "readable": False}])
    expect_equal(len(state["active_workers"]), 1)


def test_a_word_in_place_of_a_flag_is_not_a_good_read() -> None:
    state, _ = _silent(new_state({"issue": 7}), LIMITS["unreadable_cycles"], readable="false")
    expect_equal(state["active_workers"], [])


def test_a_second_call_in_one_cycle_does_not_count_twice() -> None:
    state = new_state({"issue": 7})
    for _ in range(LIMITS["unreadable_cycles"] + 1):
        state, _ = run_cycle(state, 1, workers=[{"issue": 7, "readable": False}])
    [worker] = state["active_workers"]
    expect_equal(worker["silence"]["cycles"], 1)


def test_one_cause_that_hides_every_worker_is_a_failed_cycle_with_a_longer_bound() -> None:
    state = new_state({"issue": 7}, {"issue": 8})
    rows = [{"issue": issue, "readable": False} for issue in (7, 8)]
    for cycle in range(1, LIMITS["all_unreadable_cycles"]):
        state, _ = run_cycle(state, cycle, workers=rows)
    expect_equal(len(state["active_workers"]), 2)
    expect_equal([row["step"] for row in state["exceptions"]], ["cycle:t3_read"])
    state, _ = run_cycle(state, LIMITS["all_unreadable_cycles"], workers=rows)
    expect_equal(state["active_workers"], [])


def _hidden_for(cycles: int, *issues: int) -> dict:
    state = new_state(*({"issue": issue, "thread_id": f"t{issue}"} for issue in issues))
    for cycle in range(1, cycles + 1):
        rows = [{"issue": issue, "readable": False} for issue in issues]
        state, _ = run_cycle(state, cycle, workers=rows)
    return state


def test_one_worker_that_comes_back_does_not_end_the_others() -> None:
    hidden, limit = LIMITS["unreadable_cycles"] + 8, LIMITS["unreadable_cycles"]
    state = _hidden_for(hidden, 1, 2, 3, 4, 5, 6)
    rows = [worker_read(1), *({"issue": issue, "readable": False} for issue in range(2, 7))]
    for cycle in range(hidden + 1, hidden + limit):
        state, _ = run_cycle(state, cycle, workers=rows)
    expect_equal(len(state["active_workers"]), 6)
    state, _ = run_cycle(state, hidden + limit, workers=rows)
    expect_equal([row["issue"] for row in state["active_workers"]], [1])


def test_a_merge_does_not_end_the_other_worker_that_the_same_cause_hid() -> None:
    hidden = LIMITS["unreadable_cycles"] + 8
    state = _hidden_for(hidden, 7, 8)
    end = {"kind": "ended", "issue": 8, "thread_id": "t8", "outcome": "merged"}
    state, _ = run_cycle(state, hidden + 1, events=[end], workers=[{"issue": 7, "readable": False}])
    expect_equal([row["issue"] for row in state["active_workers"]], [7])


@pytest.mark.parametrize(
    "facts",
    [
        {"relay_ok": False, "workers": [{"issue": 7, "readable": False}]},
        {"workers": [{"issue": 7, "readable": False}]},
    ],
)
def test_an_outage_never_ends_a_worker(facts: dict) -> None:
    state = new_state({"issue": 7}, quota_outage=None if "relay_ok" in facts else {"at": "x"})
    for cycle in range(1, LIMITS["unreadable_cycles"] + 2):
        state, _ = run_cycle(state, cycle, **facts)
    expect_equal(len(state["active_workers"]), 1)


def test_an_outage_stops_the_failure_count_and_removes_what_it_caused() -> None:
    events = [failure(1, outcome="never_started"), failure(2, outcome="never_started")]
    events.append(failure(3, "a real error"))
    state, _ = run_cycle(new_state({"issue": 7}), events=events, workers=[worker_read(7)])
    state["quota_outage"] = {"at": "x"}
    state, _ = run_cycle(state, 2, events=[failure(n, outcome="never_started") for n in (4, 5, 6)])
    kept = [entry["outcome"] for entry in state["issue_bounds"]["7"]["failures"].values()]
    expect_equal(kept, ["failed"])


def test_a_pick_waits_for_the_end_of_an_outage() -> None:
    _, decision = pick(new_state(quota_outage={"at": "x"}), 1)
    expect_equal(decision["action"], "refuse")


def test_a_cycle_that_never_reads_its_workers_is_refused() -> None:
    with pytest.raises(rules.InputError, match="needs 'workers'"):
        run_cycle(new_state({"issue": 7}))
    state, _ = run_cycle(new_state({"issue": 7}), workers=[worker_read(7)])
    run_cycle(state, 1)
    with pytest.raises(rules.InputError, match="needs 'workers'"):
        run_cycle(state, 2)


def test_a_worker_that_the_runner_leaves_out_stops_the_cycle() -> None:
    with pytest.raises(rules.InputError, match="8"):
        run_cycle(new_state({"issue": 7}, {"issue": 8}), workers=[worker_read(7)])


# Workers that run and hand nothing off.


@pytest.mark.parametrize(("short", "active"), [(1, 1), (0, 0)])
def test_runs_with_no_new_work_reach_a_bound(short: int, active: int) -> None:
    runs = LIMITS["runs_without_handoff"] - short
    state, _ = run_cycle(new_state({"issue": 7}), workers=[worker_read(7, run_count=runs)])
    expect_equal(len(state["active_workers"]), active)
    expect_equal(open_names(state), [] if active else ["no_handoff"])


def test_new_work_restarts_the_run_count() -> None:
    limit = LIMITS["runs_without_handoff"]
    state, _ = run_cycle(
        new_state({"issue": 7}), workers=[worker_read(7, run_count=limit - 1, progress="a")]
    )
    state, _ = run_cycle(state, 2, workers=[worker_read(7, run_count=2 * limit - 2, progress="a")])
    expect_equal(len(state["active_workers"]), 1)
    state, _ = run_cycle(state, 3, workers=[worker_read(7, run_count=2 * limit - 1, progress="a")])
    expect_equal(open_names(state), ["no_handoff"])


def test_a_push_seen_while_unreadable_does_not_count_the_old_runs() -> None:
    old = LIMITS["runs_without_handoff"] + 10
    state, _ = run_cycle(
        new_state({"issue": 7}), workers=[worker_read(7, run_count=old, progress="a")]
    )
    silent = {"issue": 7, "readable": False, "progress": "b"}
    state, _ = run_cycle(state, 2, workers=[silent])
    state, _ = run_cycle(state, 3, workers=[worker_read(7, run_count=old + 1, progress="b")])
    expect_equal(len(state["active_workers"]), 1)
    [worker] = state["active_workers"]
    expect_equal(worker["stillness"]["run"], old + 1)


def test_a_null_progress_is_never_new_work() -> None:
    state = new_state({"issue": 7})
    for cycle in range(1, LIMITS["unreadable_cycles"] + 1):
        row = {"issue": 7, "readable": False, "progress": "a" if cycle % 2 else None}
        state, _ = run_cycle(state, cycle, workers=[row])
    expect_equal(state["active_workers"], [])


def test_a_read_that_shows_no_open_pr_beats_the_saved_pr() -> None:
    _, result = _silent(new_state({"issue": 7, "pr": 9}), LIMITS["unreadable_cycles"], open_pr=None)
    expect_equal(result["decisions"][0]["route"], "fresh_worker")


def test_one_hung_run_reaches_a_bound_unless_it_waits_for_the_train() -> None:
    limit = LIMITS["cycles_without_progress"]
    train = {"waiting": [{"issue": 8, "pr": 9}], "active": None}
    state = new_state({"issue": 7}, {"issue": 8}, merge_train=train)
    for cycle in range(1, limit):
        state, _ = run_cycle(state, cycle, workers=[worker_read(7), worker_read(8, progress="sha")])
    expect_equal(len(state["active_workers"]), 2)
    state, _ = run_cycle(state, limit, workers=[worker_read(7), worker_read(8, progress="sha")])
    expect_equal([row["issue"] for row in state["active_workers"]], [8])


def test_the_worker_that_holds_the_train_keeps_its_slot() -> None:
    train = {"waiting": [], "active": {"issue": 7}}
    state = new_state({"issue": 7}, merge_train=train)
    state, _ = _silent(state, LIMITS["unreadable_cycles"])
    expect_equal(len(state["active_workers"]), 1)
    expect_equal(open_names(state), ["unknown"])


def test_a_stuck_worker_that_holds_the_train_reaches_june_and_keeps_its_slot() -> None:
    state = new_state({"issue": 7}, merge_train={"waiting": [], "active": {"issue": 7}})
    runs = LIMITS["runs_without_handoff"]
    state, _ = run_cycle(state, workers=[worker_read(7, run_count=runs - 1)])
    expect_equal(open_names(state), [])
    state, _ = run_cycle(state, 2, workers=[worker_read(7, run_count=runs)])
    expect_equal(len(state["active_workers"]), 1)
    expect_equal(open_names(state), ["unknown"])


@pytest.mark.parametrize("readable", [True, False])
def test_a_clear_gives_the_worker_that_holds_the_train_a_whole_bound(*, readable: bool) -> None:
    train = {"waiting": [], "active": {"issue": 7}}
    state = new_state({"issue": 7}, merge_train=train)
    limit = LIMITS["cycles_without_progress" if readable else "unreadable_cycles"]
    reads = [worker_read(7, readable=readable)]
    for cycle in range(1, limit + 1):
        state, _ = run_cycle(state, cycle, workers=reads)
    expect_equal(open_names(state), ["unknown"])
    clear = {
        "kind": "clear",
        "id": state["exceptions"][0]["id"],
        "by": "June",
        "disposition": "relaunch",
        "evidence": "the holder works again",
    }
    state, _ = run_cycle(state, limit + 1, events=[clear], workers=reads)
    expect_equal(open_names(state), [])
    for cycle in range(limit + 2, 2 * limit):
        state, _ = run_cycle(state, cycle, workers=reads)
    expect_equal(open_names(state), [])
    for cycle in range(2 * limit, 2 * limit + 1):
        state, _ = run_cycle(state, cycle, workers=reads)
    expect_equal(open_names(state), ["unknown"])


def test_an_abandon_keeps_the_slot_of_the_worker_that_holds_the_train() -> None:
    state = new_state({"issue": 7}, merge_train={"waiting": [], "active": {"issue": 7}})
    end = {"kind": "ended", "issue": 7, "thread_id": "t", "outcome": "abandoned"}
    state, _ = run_cycle(state, 2, events=[end], workers=[worker_read(7)])
    expect_equal(len(state["active_workers"]), 1)
    expect_equal(open_names(state), ["unknown"])


def test_an_issue_that_holds_the_train_is_not_launched() -> None:
    state = new_state(merge_train={"waiting": [], "active": {"issue": 7}})
    state, decision = pick(state, 1)
    expect_equal(decision["action"], "refuse")
    # The slot has no worker, so nobody else would tell June.
    expect_equal(open_names(state), ["unknown"])


def test_a_pick_of_a_live_train_holder_opens_no_exception() -> None:
    state = new_state({"issue": 7}, merge_train={"waiting": [], "active": {"issue": 7}})
    state, decision = pick(state, 1)
    expect_equal((decision["action"], open_names(state)), ("refuse", []))


@pytest.mark.parametrize("holder", [{"issue": 7}, {"issue": 7, "thread_id": "t"}])
def test_a_merge_frees_the_train_slot_of_its_worker(holder: dict) -> None:
    train = {"waiting": [{"issue": 8}], "active": holder}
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


def test_a_stall_takes_the_worker_out_of_the_train_queue() -> None:
    train = {"waiting": [{"issue": 7}, {"issue": 8}], "active": None}
    event = {"kind": "ended", "issue": 7, "thread_id": "t", "outcome": "stalled"}
    state, _ = run_cycle(new_state({"issue": 7}, merge_train=train), events=[event], workers=[])
    expect_equal(state["merge_train"]["waiting"], [{"issue": 8}])


# Launches.


def test_a_launch_decision_that_nobody_used_ends_with_its_cycle() -> None:
    state, decision = pick(new_state(), 1)
    expect_equal(decision["action"], "launch")
    # A call between two launches of one cycle keeps the decision of the second launch.
    same, _ = run_cycle(state, 1, workers=[])
    owner = {"issue": 7, "launch_cycle": 1}
    same, _ = run_cycle({**same, "active_workers": [owner]}, 1, workers=[worker_read(7)])
    expect_equal(open_names(same), [])
    state, _ = run_cycle(state, 2, workers=[])
    state["active_workers"] = [{"issue": 7, "thread_id": "a", "launch_cycle": 1}]
    state, _ = run_cycle(state, 3, workers=[worker_read(7)])
    expect_equal(open_names(state), ["unguarded_launch"])


@pytest.mark.parametrize("where", ["active_workers", "pending_launch"])
@pytest.mark.parametrize("cycle", [2, None])
def test_an_unused_decision_does_not_cover_a_launch_of_the_next_cycle(
    where: str, cycle: int | None
) -> None:
    state, _ = pick(new_state(), 1)
    owner = {"issue": 7, "launch_cycle": cycle}
    state[where] = [owner] if where == "active_workers" else owner
    state, _ = run_cycle(state, 2, workers=[worker_read(7)] if where == "active_workers" else [])
    expect_equal(open_names(state), ["unguarded_launch"])


def test_a_launch_that_the_guard_did_not_allow_reaches_june_once() -> None:
    state, _ = run_cycle(new_state({"issue": 7}), workers=[worker_read(7)])
    expect_equal(open_names(state), [])
    state["active_workers"].append({"issue": 8, "thread_id": "t8"})
    for cycle in (2, 3):
        state, _ = run_cycle(state, cycle, workers=[worker_read(7), worker_read(8)])
    expect_equal([row["name"] for row in state["exceptions"]], ["unguarded_launch"])
    expect_equal(state["exceptions"][0]["pointer"], "t8")


def test_a_launch_that_the_guard_allowed_raises_nothing() -> None:
    state, _ = pick(new_state(), 1)
    state["pending_launch"] = {"issue": 7, "launch_cycle": 1}
    state, _ = run_cycle(state, 2)
    state["pending_launch"] = None
    state["active_workers"].append({"issue": 7})
    state, _ = run_cycle(state, 3, workers=[worker_read(7)])
    expect_equal(state["exceptions"], [])


@pytest.mark.parametrize("where", ["active_workers", "pending_launch"])
def test_an_issue_with_an_owner_is_not_launched_again(where: str) -> None:
    row = {"issue": 7}
    state = new_state(**{where: [row] if where == "active_workers" else row})
    expect_equal(pick(state, 1)[1]["action"], "refuse")


def test_a_pick_needs_a_live_relay() -> None:
    _, result = run_cycle(new_state(), relay_ok=False, events=[{"kind": "pick", "issue": 9}])
    expect_equal(result["decisions"][-1]["action"], "refuse")


def test_a_refused_pick_allows_no_launch() -> None:
    state, _ = pick_capped()
    state["active_workers"].append({"issue": 7})
    state, _ = run_cycle(state, 2, workers=[worker_read(7)])
    expect_equal(open_names(state), ["attempt_cap", "unguarded_launch"])


def test_one_launch_decision_covers_one_worker() -> None:
    state, _ = pick(new_state(), 1)
    state["active_workers"].append({"issue": 7, "launch_cycle": 1})
    state, _ = run_cycle(state, 2, workers=[worker_read(7)])
    end = {"kind": "ended", "issue": 7, "thread_id": "t", "outcome": "stalled"}
    state, _ = run_cycle(state, 3, events=[end], workers=[])
    state["active_workers"].append({"issue": 7})
    state, _ = run_cycle(state, 4, workers=[worker_read(7)])
    expect_equal(open_names(state), ["unguarded_launch"])


def test_a_second_worker_for_one_issue_leaves_its_slot_and_reaches_june() -> None:
    state, _ = run_cycle(new_state({"issue": 7, "thread_id": "a"}), workers=[worker_read(7)])
    for rows in (["b", "a"], ["a", "b"]):
        both = copy.deepcopy(state)
        both["active_workers"] = [{"issue": 7, "thread_id": thread} for thread in rows]
        both, _ = run_cycle(both, 2, workers=[worker_read(7)])
        expect_equal([row["thread_id"] for row in both["active_workers"]], ["a"])
        entry = both["finished"][0]
        expect_equal((entry["thread_id"], entry["reason"]), ("b", "unguarded_launch"))
        expect_equal(open_names(both), ["unguarded_launch"])
        expect_equal(both["exceptions"][0]["pointer"], "b")
        expect_equal(both["issue_bounds"]["7"]["worker_attempts"], 1)
        again, _ = run_cycle(both, 3, workers=[worker_read(7)])
        expect_equal(len(again["exceptions"]), 1)


def test_a_worker_that_the_runner_swapped_counts_and_reaches_june() -> None:
    state, _ = run_cycle(new_state({"issue": 7, "thread_id": "a"}), workers=[worker_read(7)])
    state["active_workers"] = [{"issue": 7, "thread_id": "b"}]
    state, _ = run_cycle(state, 2, workers=[worker_read(7)])
    expect_equal(state["issue_bounds"]["7"]["worker_attempts"], 1)
    expect_equal(open_names(state), ["unguarded_launch"])


def test_a_refusal_takes_back_a_launch_that_nobody_used() -> None:
    state, decision = pick(new_state(), 1)
    expect_equal(decision["action"], "launch")
    state, result = run_cycle(state, 2, relay_ok=False, events=[{"kind": "pick", "issue": 7}])
    expect_equal(result["decisions"][-1]["action"], "refuse")
    state["active_workers"].append({"issue": 7, "thread_id": "t"})
    state, _ = run_cycle(state, 3, workers=[worker_read(7)])
    expect("unguarded_launch" in open_names(state), "the old launch decision still counts")


def test_an_end_that_the_runner_wrote_itself_still_counts() -> None:
    state = new_state()
    for number in range(LIMITS["worker_attempts_per_issue"]):
        cycle = 3 * number + 1
        state, decision = pick(state, cycle)
        expect_equal(decision["action"], "launch")
        state["active_workers"].append({"issue": 7, "launch_cycle": cycle})
        state, _ = run_cycle(state, cycle + 1, workers=[worker_read(7)])
        state["finished"].append({"issue": 7, "outcome": "stalled"})
        state["active_workers"] = []
    expect_equal(pick(state, 90)[1]["action"], "refuse")
