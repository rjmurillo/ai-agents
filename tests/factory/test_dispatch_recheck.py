"""Check that a cleared exception closes only after its failed step runs again and passes.

Issue #8616. June's clear lets the work continue. It is not proof, and neither is a closed
issue, a merge, or a body edit.
"""

from __future__ import annotations

import copy
from datetime import timedelta

import pytest

from scripts.factory import dispatch_guard as guard
from scripts.factory import dispatch_rules as rules
from tests.factory.dispatch_guard_helpers import (
    CONFIG,
    LIMITS,
    START,
    Value,
    failure,
    new_state,
    open_names,
    pick,
    run_cycle,
    worker_read,
)
from tests.lib.expectations import expect, expect_equal

HEAD = "a" * 40
CHECK = "Run Python Tests"
CLEAR = {"kind": "clear", "by": "june", "disposition": "relaunch", "evidence": "link"}
ABANDONED = {"kind": "ended", "issue": 7, "thread_id": "t", "outcome": "abandoned"}
MERGED = {"kind": "ended", "issue": 7, "thread_id": "t2", "outcome": "merged", "head": HEAD}


def _at(cycle: int) -> str:
    return (START + timedelta(minutes=30 * cycle)).isoformat()


def _failed_check() -> dict:
    # One open exception whose step is a check, with no worker left on the issue.
    unknown = failure(1, step=CHECK, outcome="odd")
    state, _ = run_cycle(new_state(), events=[unknown])
    return state


def _abandoned() -> dict:
    state, _ = run_cycle(new_state({"issue": 7}), events=[ABANDONED], workers=[])
    return state


def _clear(state: dict, cycle: int = 2, **fields: Value) -> dict:
    event = {**CLEAR, "id": state["exceptions"][0]["id"], "at": _at(cycle), **fields}
    return run_cycle(state, cycle, events=[event])[0]


def _receipt(state: dict, cycle: int = 3, **fields: Value) -> dict:
    event = {"kind": "rechecked", "id": state["exceptions"][0]["id"], "step": CHECK, "head": HEAD}
    return {**event, "run": "run-9", "at": _at(cycle), "result": "passed", **fields}


def _recheck(state: dict, row: int = 0) -> dict:
    exception = state["exceptions"][row]
    return exception["recheck"]


def _result(state: dict, row: int = 0) -> str:
    return str(_recheck(state, row)["result"])


def _launch(state: dict, cycle: int, thread: str = "t2") -> dict:
    state, decision = pick(state, cycle)
    expect_equal(decision["action"], "launch")
    state["active_workers"].append({"issue": 7, "thread_id": thread, "launch_cycle": str(cycle)})
    return state


# The clear.


def test_a_clear_lets_the_issue_launch_and_names_the_step_to_run_again() -> None:
    state = _clear(_failed_check())
    expect_equal(_result(state), "pending")
    _, decision = pick(state, 3)
    expect_equal(decision["action"], "launch")
    [todo] = decision["rechecks"]
    expect_equal((todo["id"], todo["step"]), (state["exceptions"][0]["id"], CHECK))
    expect_equal(todo["run"], CONFIG["rechecks"]["check"])


def test_a_pending_recheck_never_expires_and_june_hears_of_it() -> None:
    state = _clear(_failed_check())
    told = {"kind": "reported", "id": state["exceptions"][0]["id"]}
    state, _ = run_cycle(state, 3, events=[told])
    days = LIMITS["pending_recheck_days"] * 48
    expect_equal(run_cycle(state, 2 + days)[1]["reports"], [])
    state, result = run_cycle(state, 3 + days)
    expect_equal([row["recheck"]["result"] for row in result["reports"]], ["pending"])
    state, _ = run_cycle(state, 48 * (LIMITS["closed_exception_days"] + 9))
    expect_equal(_result(state), "pending")


# The receipt.


def test_a_pass_of_the_same_step_closes_the_exception() -> None:
    state = _clear(_failed_check())
    state, _ = run_cycle(state, 3, events=[_receipt(state)])
    recheck = _recheck(state)
    expect_equal(recheck["result"], "passed")
    expect_equal(recheck["proof"], {"head": HEAD, "run": "run-9", "at": _at(3)})
    expect_equal(pick(state, 4)[1]["rechecks"], [])
    state, _ = run_cycle(state, 4 + 48 * LIMITS["closed_exception_days"])
    expect_equal(state["exceptions"], [])


def test_a_failed_recheck_opens_the_exception_again() -> None:
    state = _clear(_failed_check())
    state, result = run_cycle(state, 3, events=[_receipt(state, result="failed")])
    expect_equal((open_names(state), _result(state)), (["unknown"], "failed"))
    expect_equal([row["id"] for row in result["reports"]], [state["exceptions"][0]["id"]])
    expect_equal(pick(state, 4)[1]["action"], "refuse")


@pytest.mark.parametrize(
    "fields",
    [{"step": "Validate PR"}, {"run": "run-1"}, {"at": _at(1)}],
    ids=["another step", "the run that failed", "a run from before the clear"],
)
def test_a_receipt_for_something_else_proves_nothing(fields: dict) -> None:
    state = _clear(_failed_check())
    state, result = run_cycle(state, 3, events=[_receipt(state, **fields)])
    expect_equal(_result(state), "pending")
    expect_equal([row["action"] for row in result["decisions"]], ["not a recheck"])


def test_a_receipt_before_the_clear_changes_nothing() -> None:
    state = _failed_check()
    state, result = run_cycle(state, 2, events=[_receipt(state)])
    expect_equal(open_names(state), ["unknown"])
    expect_equal([row["action"] for row in result["decisions"]], ["not a recheck"])


def test_a_run_between_the_comment_of_june_and_the_cycle_counts() -> None:
    state = _failed_check()
    clear = {**CLEAR, "id": state["exceptions"][0]["id"], "at": _at(2)}
    state, _ = run_cycle(state, 4, events=[_receipt(state), clear])
    expect_equal(_result(state), "passed")


@pytest.mark.parametrize(
    "fields",
    [{"head": "abc"}, {"head": None}, {"run": ""}, {"result": "green"}, {"at": "soon"}, {"log": 1}],
)
def test_a_receipt_that_breaks_the_contract_is_refused(fields: dict) -> None:
    state = _clear(_failed_check())
    with pytest.raises(rules.InputError):
        run_cycle(state, 3, events=[_receipt(state, **fields)])


# Exits that are not proof.


def test_a_merge_without_the_recheck_goes_back_to_june() -> None:
    state = _launch(_clear(_failed_check()), 3)
    state, _ = run_cycle(state, 4, events=[MERGED], workers=[])
    expect_equal((open_names(state), _result(state)), (["unknown"], "failed"))


def test_a_merge_after_the_recheck_closes_it() -> None:
    state = _launch(_clear(_failed_check()), 3)
    state, _ = run_cycle(state, 4, events=[MERGED, _receipt(state, 4)], workers=[])
    expect_equal((open_names(state), _result(state)), ([], "passed"))


@pytest.mark.parametrize(
    ("reason", "result"),
    [("completed", "pending"), ("not_planned", "waived"), ("duplicate", "waived")],
)
def test_a_closed_issue_is_proof_of_nothing(reason: str, result: str) -> None:
    closed = {"kind": "issue_closed", "issue": 7, "reason": reason}
    for state in (_failed_check(), _clear(_failed_check())):
        after, _ = run_cycle(state, 3, events=[closed])
        expect_equal((open_names(after), _result(after)), ([], result))


def test_a_reopened_issue_owes_the_recheck_that_its_close_waived() -> None:
    closed = {"kind": "issue_closed", "issue": 7, "reason": "not_planned"}
    state, _ = run_cycle(_failed_check(), 2, events=[closed])
    state, decision = pick(state, 3)
    expect_equal(
        ([row["step"] for row in decision["rechecks"]], _result(state)), ([CHECK], "pending")
    )


def test_a_body_edit_leaves_the_recheck_open() -> None:
    state, decision = pick(_abandoned(), 3, body_edited_at=_at(2))
    expect_equal((decision["action"], _result(state)), ("launch", "pending"))


@pytest.mark.parametrize(
    ("fields", "result"),
    [
        ({"disposition": "close"}, "pending"),
        ({"disposition": "close", "reason": "duplicate"}, "waived"),
        ({"disposition": "relaunch", "reason": "duplicate"}, "pending"),
        ({"disposition": "blocked_human"}, "pending"),
    ],
)
def test_june_drops_a_recheck_only_with_the_work(fields: dict, result: str) -> None:
    expect_equal(_result(_clear(_failed_check(), **fields)), result)
    if result == "waived":
        state = _clear(_clear(_failed_check()), 3, **fields)
        expect_equal(_result(state), "waived")


# Steps that the guard sees by itself.


def test_the_work_of_an_abandon_passes_with_the_merge_of_a_fresh_worker() -> None:
    state = _launch(_clear(_abandoned()), 3)
    state, _ = run_cycle(state, 4, workers=[worker_read(7)])
    expect_equal(_result(state), "pending")
    state, _ = run_cycle(state, 5, events=[MERGED], workers=[])
    expect_equal((open_names(state), _result(state)), ([], "passed"))
    proof = _recheck(state)["proof"]
    expect_equal(proof["head"], HEAD)


def test_a_second_abandon_fails_the_recheck_of_the_first() -> None:
    state = _launch(_clear(_abandoned()), 3)
    state, _ = run_cycle(state, 4, events=[{**ABANDONED, "thread_id": "t2"}], workers=[])
    expect_equal((len(state["exceptions"]), open_names(state)), (1, ["abandoned"]))
    expect_equal(_recheck(state)["failed"], 1)


def test_a_launch_step_passes_when_the_next_launch_is_live() -> None:
    lost = [failure(n, outcome="launch_rejected") for n in range(LIMITS["same_failure"])]
    state, _ = run_cycle(new_state(), events=lost)
    state = _clear(state)
    state, _ = run_cycle(state, 3)
    expect_equal(_result(state), "pending")
    state = _launch(state, 4)
    state, _ = run_cycle(state, 5, workers=[worker_read(7)])
    expect_equal(_result(state), "passed")


def test_a_clear_of_a_failed_cycle_waits_for_a_healthy_cycle() -> None:
    lost = {"kind": "cycle_failed", "source": "gh", "error": "HTTP 502"}
    state, _ = run_cycle(new_state(), events=[lost])
    state = _clear(state, 2, disposition="close", reason="duplicate")
    expect_equal(_result(state), "pending")
    broken, _ = run_cycle(state, 3, events=[lost])
    expect_equal((open_names(broken), _result(broken)), (["cycle_failed"], "failed"))
    state, _ = run_cycle(state, 3)
    expect_equal(_result(state), "passed")


@pytest.mark.parametrize("active", [{"issue": 7, "thread_id": "gone"}, {"thread_id": "gone"}])
def test_a_clear_of_the_train_waits_for_the_slot(active: dict) -> None:
    state, _ = run_cycle(new_state(merge_train={"active": active}))
    held = _clear(state)
    expect_equal((open_names(held), _result(held)), (["unknown"], "failed"))
    held["merge_train"]["active"] = None
    held = _clear(held, 3)
    expect_equal(_result(held), "pending")
    expect_equal(_result(run_cycle(held, 4)[0]), "passed")


# Facts that arrive late, twice, or for something else.


def test_an_old_clear_does_not_cover_a_later_failure() -> None:
    state = _clear(_failed_check())
    state, _ = run_cycle(state, 3, events=[_receipt(state, result="failed")])
    for fields in ({"at": _at(2)}, {"at": None}):
        replayed = _clear(state, 4, **fields)
        expect_equal((open_names(replayed), _result(replayed)), (["unknown"], "failed"))
    expect_equal(open_names(_clear(state, 4)), [])


def test_the_close_of_the_merge_leaves_a_failed_recheck_with_june() -> None:
    state = _launch(_clear(_failed_check()), 3)
    state, _ = run_cycle(state, 4, events=[MERGED], workers=[])
    closed = {"kind": "issue_closed", "issue": 7, "reason": "completed"}
    state, _ = run_cycle(state, 5, events=[closed])
    expect_equal((open_names(state), _result(state)), (["unknown"], "failed"))


def test_a_worker_cannot_drop_its_recheck_when_it_closes_the_issue() -> None:
    state = _launch(_clear(_failed_check()), 3)
    closed = {"kind": "issue_closed", "issue": 7, "reason": "not_planned"}
    state, _ = run_cycle(state, 4, events=[closed], workers=[worker_read(7)])
    expect_equal(_result(state), "pending")


def test_a_merge_after_the_work_was_dropped_goes_back_to_june() -> None:
    state = _clear(_failed_check(), disposition="close", reason="duplicate")
    expect_equal(_result(state), "waived")
    state["finished"].append({"issue": 7, "outcome": "merged", "finished_at": _at(3)})
    state, _ = run_cycle(state, 4)
    expect_equal((open_names(state), _result(state)), (["unknown"], "failed"))


def test_a_pass_counts_only_for_the_head_that_merged() -> None:
    state = _launch(_clear(_failed_check()), 3)
    state, _ = run_cycle(state, 4, events=[_receipt(state, 4)], workers=[worker_read(7)])
    expect_equal(_result(state), "passed")
    other: dict = {**MERGED, "head": "b" * 40}
    failed, _ = run_cycle(copy.deepcopy(state), 5, events=[other], workers=[])
    expect_equal((open_names(failed), _result(failed)), (["unknown"], "failed"))
    moved = _receipt(state, 5, head=other["head"], run="run-10")
    state, _ = run_cycle(state, 5, events=[moved, other], workers=[])
    expect_equal(open_names(state), [])
    expect_equal(_recheck(state)["merged"], other["head"])


def test_a_later_failure_takes_back_a_pass_before_the_merge() -> None:
    state = _launch(_clear(_failed_check()), 3)
    state, _ = run_cycle(state, 4, events=[_receipt(state, 4)], workers=[worker_read(7)])
    red = _receipt(state, 5, run="run-10", result="failed")
    state, _ = run_cycle(state, 5, events=[red], workers=[worker_read(7)])
    expect_equal((open_names(state), _result(state)), (["unknown"], "failed"))


@pytest.mark.parametrize("step", ["merge_train", "launch"])
def test_a_receipt_closes_only_the_recheck_of_a_check(step: str) -> None:
    state, _ = run_cycle(new_state(), events=[failure(1, step=step, outcome="odd")])
    state = _clear(state)
    receipt = _receipt(state, 2, step=step)
    state, result = run_cycle(state, 2, events=[receipt])
    expect_equal(result["decisions"][-1]["action"], "not a recheck")
    expect_equal(_result(state), "pending")


def test_a_launch_step_does_not_pass_on_the_worker_that_was_live_before() -> None:
    odd = failure(1, outcome="odd", thread_id="t")
    state, _ = run_cycle(
        new_state({"issue": 7, "thread_id": "t"}), events=[odd], workers=[worker_read(7)]
    )
    clear = {**CLEAR, "id": state["exceptions"][0]["id"], "at": _at(2)}
    state, _ = run_cycle(state, 2, events=[clear], workers=[worker_read(7)])
    state, _ = run_cycle(state, 3, workers=[worker_read(7, progress=3)])
    expect_equal(_result(state), "pending")


def test_june_hears_of_a_second_abandon_in_the_same_cycle() -> None:
    state = _abandoned()
    told = {"kind": "reported", "id": state["exceptions"][0]["id"]}
    state, _ = run_cycle(state, 2, events=[told])
    state = _launch(_clear(state, 3), 4)
    state, result = run_cycle(state, 5, events=[{**ABANDONED, "thread_id": "t2"}], workers=[])
    expect_equal([row["id"] for row in result["reports"]], [told["id"]])


def test_a_run_that_never_started_passes_with_the_merge() -> None:
    state = new_state()
    for number in range(LIMITS["same_failure"]):
        row = failure(number, step="send", outcome="never_started")
        state, _ = run_cycle(state, number + 1, events=[row])
    expect_equal(open_names(state), ["repeat_failure"])
    state = _launch(_clear(state, 4), 5)
    state, _ = run_cycle(state, 6, events=[MERGED], workers=[])
    expect_equal((open_names(state), _result(state)), ([], "passed"))


def test_an_abandon_that_a_merge_settled_does_not_stop_a_reopened_issue() -> None:
    fields: dict = {"merged_at": _at(3), "reopened_at": _at(4), "merges": 1}
    _, decision = pick(new_state(), 5, abandoned_at=_at(1), **fields)
    expect_equal((decision["action"], decision["exceptions"]), ("launch", []))
    _, decision = pick(new_state(), 6, abandoned_at=_at(5), **fields)
    expect_equal(decision["action"], "refuse")


def test_a_body_edit_cannot_pass_the_limit_of_failed_rechecks() -> None:
    state = _abandoned()
    spent = {"result": "failed", "failed": LIMITS["failed_rechecks"], "since": _at(1), "cycle": 1}
    state["exceptions"][0]["recheck"] = spent
    state, decision = pick(state, 3, body_edited_at=_at(2))
    expect_equal((decision["action"], open_names(state)), ("refuse", ["abandoned"]))


# Bounds.


def test_june_cannot_relaunch_the_same_failure_for_ever() -> None:
    state = _failed_check()
    cycle = 2
    for number in range(LIMITS["failed_rechecks"]):
        state = _clear(state, cycle)
        receipt = _receipt(state, cycle + 1, run=f"run-{number + 10}", result="failed")
        state, _ = run_cycle(state, cycle + 1, events=[receipt])
        cycle += 2
    for disposition in ("relaunch", "rewrite"):
        refused = _clear(state, cycle, disposition=disposition)
        expect_equal(open_names(refused), ["unknown"])
    expect_equal(open_names(_clear(state, cycle, disposition="blocked_human")), [])
    dropped = _clear(state, cycle, disposition="close", reason="not_planned")
    expect_equal((open_names(dropped), _result(dropped)), ([], "waived"))


@pytest.mark.parametrize(
    ("reopened", "action"), [(None, "refuse"), (_at(1), "refuse"), (_at(3), "launch")]
)
def test_an_issue_launches_after_its_merge_only_when_it_opened_again(
    reopened: str | None, action: str
) -> None:
    _, decision = pick(new_state(), 4, merged_at=_at(2), reopened_at=reopened)
    expect_equal(decision["action"], action)
    entry = {"issue": 7, "outcome": "merged", "finished_at": _at(2)}
    _, decision = pick(new_state(finished=[entry]), 4, reopened_at=reopened)
    expect_equal(decision["action"], action)


def test_an_issue_that_keeps_coming_back_after_a_merge_goes_to_june() -> None:
    facts = {"merged_at": _at(2), "reopened_at": _at(3), "merges": LIMITS["merges_per_issue"]}
    state, decision = pick(new_state(), 4, **facts)
    expect_equal((decision["action"], open_names(state)), ("refuse", ["attempt_cap"]))
    state = _clear(state, 5)
    expect_equal(pick(state, 6, **facts)[1]["action"], "launch")


# The contract.


def test_every_exception_step_has_an_action_that_runs_again() -> None:
    steps = (None, "launch", "merge_train", "cycle:gh", "grade", CHECK)
    names = [name for name, row in CONFIG["outcomes"].items() if row["route"] == "exception"]
    kinds = {rules.recheck_kind({"name": name, "step": step}) for name in names for step in steps}
    expect_equal(kinds, set(CONFIG["rechecks"]))
    expect(all(CONFIG["rechecks"].values()), "a step has no action")


@pytest.mark.parametrize("kind", rules.RECHECKS)
def test_a_config_with_a_step_that_never_runs_again_is_refused(kind: str) -> None:
    config = copy.deepcopy(CONFIG)
    del config["rechecks"][kind]
    with pytest.raises(rules.InputError, match="recheck"):
        guard.Guard(new_state(), {"now": _at(1), "cycle": 1, "relay_ok": True}, config)


def test_a_state_from_before_the_rechecks_still_runs() -> None:
    fields = {"issue": 7, "name": "abandoned", "entered_at": _at(1), "pointer": None, "step": None}
    fields |= {"head": None, "evidence": "e", "seen": {"cycle": "1"}, "last_reported_at": _at(1)}
    done = {**fields, "id": "old", "exited_at": _at(1), "cleared": {"by": "june"}}
    still = {**fields, "id": "new", "exited_at": None, "cleared": None}
    state, result = run_cycle(new_state(exceptions=[done, still]), 2)
    expect_equal((state["exceptions"], result["reports"]), ([done, still], []))
    state, _ = run_cycle(state, 3, events=[{**CLEAR, "id": "new"}])
    expect_equal(_result(state, 1), "pending")


@pytest.mark.parametrize(
    ("name", "phrases"),
    [
        (
            "protocol.md",
            (
                "Then run the held step again",
                "The old inventory and the cleared gate are not proof.",
                "It is not a pass of that step.",
                "A removed label is not a pass.",
                "a closed issue, or a settled thread is never the pass.",
            ),
        ),
        (
            "dispatcher/dispatcher.md",
            (
                "Give a pass as `rechecked`.",
                "a red run is a `failure`.",
                "Put each entry of its `rechecks` in the brief",
                "If the issue lost a `blocked:human` label, put the step",
                "Time without a new incident is not a pass.",
            ),
        ),
        (
            "dispatcher/dispatch-guard.md",
            (
                "The runner gives the `rechecked` event, never the worker.",
                *(f"| `{kind}` |" for kind in rules.RECHECKS),
                *(f"`{name}`" for name in ("failed_rechecks", "merges_per_issue")),
            ),
        ),
        ("dispatcher/README.md", ("Never drop a pending recheck to save space.",)),
    ],
)
def test_the_pages_say_that_each_exit_runs_the_step_again(
    name: str, phrases: tuple[str, ...]
) -> None:
    factory = guard.DEFAULT_ROUTES.parent.parent
    text = " ".join((factory / name).read_text(encoding="utf-8").split())
    for phrase in phrases:
        expect(phrase in text, f"{name} does not say: {phrase}")
