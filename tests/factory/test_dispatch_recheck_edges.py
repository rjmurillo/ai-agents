"""The rare paths of a recheck: outages, picks, held slots, old rows, and refused clears."""

from __future__ import annotations

import pytest

from scripts.factory import dispatch_rules as rules
from scripts.factory.dispatch_owed import KEPT_RUNS, owe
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


def test_a_relaunch_passes_the_limit_of_merges_only_until_the_next_merge() -> None:
    state, _ = _pick_after_merges(new_state(), 2)
    state, decision = _pick_after_merges(clear_row(state, 3), 4)
    expect_equal(decision["action"], "launch")
    more = LIMITS["merges_per_issue"] + 1
    merged, opened = at_cycle(5), at_cycle(6)
    state, decision = pick(state, 7, merges=more, merged_at=merged, reopened_at=opened)
    expect_equal((decision["action"], open_names(state)), ("refuse", ["attempt_cap"]))


# Merges.


def _pick_at_the_limit(state: dict) -> tuple[str, list[str]]:
    # The last merge came before June's clear, and the issue opened again after it.
    merges, merged, opened = LIMITS["merges_per_issue"], at_cycle(2), at_cycle(5)
    state, decision = pick(state, 6, merges=merges, merged_at=merged, reopened_at=opened)
    return decision["action"], open_names(state)


def test_a_clear_of_the_worker_cap_does_not_pass_the_limit_of_merges() -> None:
    old = [{"issue": 7, "outcome": "stalled"}] * LIMITS["worker_attempts_per_issue"]
    state = clear_row(pick(new_state(finished=old), 1)[0], 4)
    expect_equal(_pick_at_the_limit(state), ("refuse", ["attempt_cap"]))


def test_a_clear_of_a_check_named_merges_does_not_pass_the_limit_of_merges() -> None:
    red = failure(1, step="merges", outcome="odd")
    state = clear_row(run_cycle(new_state(), 1, events=[red])[0], 4)
    expect_equal(_pick_at_the_limit(state), ("refuse", ["attempt_cap"]))


def test_a_relaunch_of_the_merge_cap_covers_no_later_merge() -> None:
    # A worker cap can use the row again, and June clears it after the next merge.
    state, _ = _pick_after_merges(new_state(), 2)
    state = clear_row(state, 3)
    recheck_row(state)["relaunch_at"] = at_cycle(9)
    more = LIMITS["merges_per_issue"] + 1
    state, decision = pick(state, 10, merges=more, merged_at=at_cycle(8), reopened_at=at_cycle(9.5))
    expect_equal(decision["action"], "refuse")


def test_the_close_after_a_merge_with_no_pass_leaves_the_row_with_june() -> None:
    state = new_state({"issue": 7, "thread_id": "t2"})
    red = failure(1, step=CHECK, outcome="odd", thread_id="t2")
    state, _ = run_cycle(state, 1, events=[red], workers=[worker_read(7)])
    state, _ = run_cycle(state, 2, events=[MERGED], workers=[])
    state, _ = run_cycle(state, 3, events=[CLOSED])
    expect_equal(open_names(state), ["unknown"])
    merged, opened = at_cycle(2), at_cycle(4)
    _, decision = pick(state, 5, merges=1, merged_at=merged, reopened_at=opened)
    expect_equal(decision["action"], "refuse")


def test_the_close_after_a_merge_with_a_pass_needs_no_june() -> None:
    state = new_state({"issue": 7, "thread_id": "t2"})
    red = failure(1, step=CHECK, outcome="odd", thread_id="t2")
    state, _ = run_cycle(state, 1, events=[red], workers=[worker_read(7)])
    state, _ = run_cycle(state, 2, events=[receipt_of(state, 2), MERGED], workers=[])
    state, _ = run_cycle(state, 3, events=[CLOSED])
    expect_equal((open_names(state), recheck_result(state)), ([], "passed"))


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
    state, result = run_cycle(state, last + 1, events=[{**MERGED, "head": OTHER}], workers=[])
    expect_equal((open_names(state), recheck_result(state)), (["unknown"], "failed"))
    told = [row["exception"] for row in result["decisions"] if "exception" in row]
    expect_equal(told, [state["exceptions"][0]["id"]])


def test_a_pass_outlives_the_worker_that_ends_after_the_expiry() -> None:
    state = _passed_with_a_worker()
    state, _ = run_cycle(state, EXPIRY + 9, workers=[worker_read(7, progress=2)])
    ended = {**ABANDONED, "thread_id": "t2", "outcome": "stalled"}
    state, _ = run_cycle(state, EXPIRY + 10, events=[ended], workers=[])
    state = launch_again(state, EXPIRY + 11, "t3")
    merge = {**MERGED, "thread_id": "t3", "head": OTHER}
    state, _ = run_cycle(state, EXPIRY + 12, events=[merge], workers=[])
    expect_equal((open_names(state), recheck_result(state)), (["unknown"], "failed"))


def test_a_second_event_in_the_cycle_can_name_the_head_of_a_merge() -> None:
    state = new_state({"issue": 7, "thread_id": "t2"})
    hidden = {key: value for key, value in MERGED.items() if key != "head"}
    state, _ = run_cycle(state, 1, events=[hidden], workers=[])
    red = failure(1, step=CHECK, outcome="odd")
    state, _ = run_cycle(state, 1, events=[MERGED, red], workers=[])
    [row] = state["exceptions"]
    merge = row["merge"]
    expect_equal(merge["head"], HEAD)


def test_a_failure_on_the_merged_head_with_no_time_needs_a_pass_on_that_head() -> None:
    state, _ = run_cycle(new_state({"issue": 7, "thread_id": "t2"}), 1, events=[MERGED], workers=[])
    red = failure(1, step=CHECK, outcome="odd", head=HEAD)
    state = clear_row(run_cycle(state, 2, events=[red])[0], 3)
    state, _ = run_cycle(state, 4, events=[receipt_of(state, 4, head=OTHER)])
    expect_equal(recheck_result(state), "pending")
    state, _ = run_cycle(state, 5, events=[receipt_of(state, 5, run="run-10")])
    expect_equal(recheck_result(state), "passed")


def test_a_head_that_comes_in_a_later_cycle_lets_the_check_pass() -> None:
    state = new_state({"issue": 7, "thread_id": "t2"})
    hidden = {key: value for key, value in MERGED.items() if key != "head"}
    state, _ = run_cycle(state, 3, events=[hidden], workers=[])
    red = failure(1, step=CHECK, outcome="odd", at=at_cycle(2))
    state, _ = run_cycle(state, 4, events=[red])
    state = clear_row(state, 5)
    state, _ = run_cycle(state, 6, events=[MERGED])
    state = clear_row(state, 7)
    state, _ = run_cycle(state, 8, events=[receipt_of(state, 8)])
    expect_equal((open_names(state), recheck_result(state)), ([], "passed"))


def _fail_after_an_old_merge(merge: dict, head: str | None) -> dict:
    # The issue opens again after a merge, and the check fails on the new work.
    state, _ = run_cycle(new_state({"issue": 7, "thread_id": "t2"}), 1, events=[merge], workers=[])
    merged, opened = at_cycle(1), at_cycle(2)
    state, decision = pick(state, 3, merges=1, merged_at=merged, reopened_at=opened)
    expect_equal(decision["action"], "launch")
    state["active_workers"].append({"issue": 7, "thread_id": "t3", "launch_cycle": "3"})
    red = failure(1, step=CHECK, outcome="odd", head=head)
    state, _ = run_cycle(state, 4, events=[red], workers=[worker_read(7, progress=4)])
    clear = {**CLEAR, "id": state["exceptions"][0]["id"], "at": at_cycle(5)}
    return run_cycle(state, 5, events=[clear], workers=[worker_read(7, progress=5)])[0]


@pytest.mark.parametrize(
    ("merge", "head"),
    [(MERGED, OTHER), ({key: MERGED[key] for key in MERGED if key != "head"}, None)],
    ids=["other head", "no head"],
)
def test_a_merge_from_before_the_failure_does_not_bind_the_recheck(
    merge: dict, head: str | None
) -> None:
    state = _fail_after_an_old_merge(merge, head)
    green = receipt_of(state, 6, head=OTHER)
    state, _ = run_cycle(state, 6, events=[green], workers=[worker_read(7, progress=6)])
    expect_equal(recheck_result(state), "passed")


def test_a_second_event_cannot_change_the_head_of_a_merge() -> None:
    state, _ = run_cycle(new_state({"issue": 7, "thread_id": "t2"}), 1, events=[MERGED], workers=[])
    state, _ = run_cycle(state, 2, events=[{**MERGED, "head": OTHER}])
    expect_equal([merge["head"] for merge in state["finished"]], [HEAD])


def test_a_settled_row_expires_while_a_new_worker_is_live() -> None:
    state = _passed_with_a_worker()
    state, _ = run_cycle(state, 5, events=[MERGED], workers=[])
    state["active_workers"] = [{"issue": 7, "thread_id": "t3", "launch_cycle": "5"}]
    state, _ = run_cycle(state, EXPIRY + 10, workers=[worker_read(7)])
    expect_equal([row["name"] for row in state["exceptions"] if row["name"] == "unknown"], [])


def test_a_pass_with_no_worker_expires() -> None:
    state = clear_row(failed_check())
    state, _ = run_cycle(state, 3, events=[receipt_of(state)])
    state, _ = run_cycle(state, EXPIRY + 10)
    expect_equal(state["exceptions"], [])


# June.


def _lose_launches(state: dict, first: int) -> dict:
    for cycle in range(first, first + LIMITS["same_failure"]):
        lost = failure(cycle, outcome="launch_rejected", step="launch")
        state, _ = run_cycle(state, cycle, events=[lost])
    return state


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
    told = {"kind": "reported", "id": row["id"], "at": at_cycle(38)}
    state, _ = run_cycle(state, 38, events=[told])
    again = [{**CLEAR, "id": row["id"], "at": at_cycle(cycle)} for cycle in (39, 40)]
    heard = []
    for cycle in (40, 42):
        state, result = run_cycle(state, cycle, events=again)
        heard.append([report["id"] for report in result["reports"]])
        expect_equal({row["action"] for row in result["decisions"]}, {"clear refused"})
        told = {"kind": "reported", "id": row["id"], "at": at_cycle(cycle)}
        state, _ = run_cycle(state, cycle + 1, events=[told])
    expect_equal(heard, [[row["id"]], []])


def test_a_plain_close_of_a_spent_row_starts_no_worker() -> None:
    state = clear_row(_spent(), 40, disposition="close")
    expect_equal(recheck_result(state), "pending")
    state, decision = pick(state, 41)
    expect_equal((decision["action"], open_names(state)), ("refuse", ["unknown"]))
    expect_equal(recheck_row(state)["failed"], LIMITS["failed_rechecks"])


def test_a_released_label_lets_a_spent_row_launch_until_it_fails_again() -> None:
    state = clear_row(_spent(), 40, disposition="blocked_human")
    state = launch_again(state, 41)
    red = receipt_of(state, 42, result="failed", run="red-again")
    state, _ = run_cycle(state, 42, events=[red], workers=[worker_read(7)])
    expect_equal(open_names(state), ["unknown"])


def test_a_pass_after_a_plain_close_of_a_spent_row_counts() -> None:
    state = clear_row(_spent(), 40, disposition="close")
    state, _ = run_cycle(state, 41, events=[receipt_of(state, 41, run="green")])
    expect_equal(pick(state, 42)[1]["action"], "launch")


def _two_rows_of_one_check() -> dict:
    # The same check opens a row for its count and a row for an outcome that nobody knows.
    state = new_state()
    for cycle in range(1, 1 + LIMITS["same_failure"]):
        state, _ = run_cycle(state, cycle, events=[failure(cycle, step=CHECK)])
    return run_cycle(state, 8, events=[failure(8, step=CHECK, outcome="odd")])[0]


def _clears(state: dict, cycle: int) -> list[dict]:
    return [{**CLEAR, "id": row["id"], "at": at_cycle(cycle)} for row in state["exceptions"]]


def test_one_red_run_fails_each_cleared_row_of_its_check() -> None:
    state = _two_rows_of_one_check()
    state, _ = run_cycle(state, 9, events=_clears(state, 9))
    red = receipt_of(state, 10, result="failed", run="red")
    state, _ = run_cycle(state, 10, events=[red, {**red, "id": state["exceptions"][1]["id"]}])
    failed = [(row["recheck"]["result"], row["recheck"]["failed"]) for row in state["exceptions"]]
    expect_equal(failed, [("failed", 1), ("failed", 1)])


def test_a_red_run_leaves_a_row_that_june_did_not_clear_as_it_is() -> None:
    state = _two_rows_of_one_check()
    state, _ = run_cycle(state, 9, events=_clears(state, 9)[:1])
    waiting = state["exceptions"][1]
    evidence = waiting["evidence"]
    red = receipt_of(state, 10, result="failed", run="red")
    state, _ = run_cycle(state, 10, events=[red])
    [cleared, waiting] = state["exceptions"]
    expect_equal(cleared["recheck"]["failed"], 1)
    expect_equal((waiting["evidence"], "recheck" in waiting), (evidence, False))


def test_june_hears_again_when_the_guard_refuses_a_newer_clear() -> None:
    state = _spent()
    row = state["exceptions"][0]
    heard = []
    for cycle in (40, 44):
        state, result = run_cycle(
            state, cycle, events=[{**CLEAR, "id": row["id"], "at": at_cycle(cycle)}]
        )
        heard.append(len(result["reports"]))
        told = {"kind": "reported", "id": row["id"], "at": at_cycle(cycle)}
        state, _ = run_cycle(state, cycle + 1, events=[told])
    expect_equal(heard, [1, 1])


def _stuck_holder(state: dict, cycle: int) -> dict:
    # The holder of the train slot gives up, and the guard keeps its slot.
    return run_cycle(state, cycle, events=[ABANDONED], workers=[worker_read(7)])[0]


def _clear_holder(state: dict, cycle: int, **fields: Value) -> dict:
    clear = {**CLEAR, "id": state["exceptions"][0]["id"], "at": at_cycle(cycle), **fields}
    return run_cycle(state, cycle, events=[clear], workers=[worker_read(7)])[0]


def _holder() -> dict:
    return new_state({"issue": 7, "thread_id": "t", "launch_cycle": 0}, merge_train=dict(TRAIN))


def _failed_holder() -> dict:
    state = _holder()
    for cycle in range(1, 1 + LIMITS["same_failure"]):
        red = failure(cycle, thread_id="t", step=CHECK)
        state, _ = run_cycle(state, cycle, events=[red], workers=[worker_read(7, progress=cycle)])
    return state


def test_a_stuck_train_never_uses_up_the_clears_of_june() -> None:
    state = _holder()
    for turn in range(LIMITS["failed_rechecks"] + 1):
        state = _stuck_holder(state, 2 * turn + 1)
        expect_equal(open_names(state), ["unknown"])
        state = _clear_holder(state, 2 * turn + 2)
    expect_equal(open_names(state), [])


def test_a_drop_of_the_work_does_not_free_the_train_slot() -> None:
    state = _clear_holder(_failed_holder(), 4, disposition="close", reason="not_planned")
    state, _ = run_cycle(state, 5, workers=[worker_read(7)])
    expect_equal(recheck_result(state), "pending")


def test_a_held_slot_keeps_the_drop_that_june_gave() -> None:
    state = _failed_holder()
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
    state = clear_row(_lose_launches(new_state(), 1), 5, disposition="close")
    state, _ = run_cycle(state, 6, events=[CLOSED])
    expect_equal(recheck_result(state), "waived")
    state, decision = pick(state, 7)
    expect_equal([row["step"] for row in decision["rechecks"]], ["launch"])


def test_a_closed_issue_does_not_free_a_launch_that_failed_after_the_clear() -> None:
    state = _lose_launches(clear_row(_lose_launches(new_state(), 1), 5), 6)
    state, _ = run_cycle(state, 10, events=[CLOSED])
    state, decision = pick(state, 11)
    expect_equal((decision["action"], open_names(state)), ("refuse", ["repeat_failure"]))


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


def test_the_newest_runs_stay_when_each_failure_names_all_of_them() -> None:
    row: dict = {}
    names = [f"run-{number}" for number in range(KEPT_RUNS + 5)]
    for last in range(1, len(names) + 1):
        owe(row, CHECK, "check", {"runs": names[:last]}, at_cycle(last))
    owe(row, CHECK, "check", {"runs": names[-2:]}, at_cycle(len(names)))
    expect_equal(row["owed"][0]["runs"], names[-KEPT_RUNS:])


def test_an_owed_step_names_runs_and_no_other_text() -> None:
    state, _ = run_cycle(new_state(), events=[failure(1, step=CHECK, outcome="odd")])
    runs = owed_row(state)["runs"]
    expect(not any("failure" in run for run in runs), "a run is an ID, not a sentence")


def test_the_words_of_a_worker_are_no_run() -> None:
    ended = {**ABANDONED, "evidence": "worker gave up"}
    state, _ = run_cycle(new_state({"issue": 7}), events=[ended], workers=[])
    expect_equal(owed_row(state, None)["runs"], [])


def test_a_replayed_clear_does_not_change_a_closed_row() -> None:
    state = clear_row(failed_check())
    before = dict(recheck_row(state))
    later = clear_row(state, 9)
    expect_equal(recheck_row(later)["clear_at"], before["clear_at"])
