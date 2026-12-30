"""Shared steps for the tests of the rechecks: fail a check, clear it, launch again."""

from __future__ import annotations

from datetime import timedelta

from tests.factory.dispatch_guard_helpers import START, Value, failure, new_state, pick, run_cycle
from tests.lib.expectations import expect_equal

HEAD = "a" * 40
CHECK = "Run Python Tests"
CLEAR = {"kind": "clear", "by": "june", "disposition": "relaunch", "evidence": "link"}
ABANDONED = {"kind": "ended", "issue": 7, "thread_id": "t", "outcome": "abandoned"}
MERGED = {"kind": "ended", "issue": 7, "thread_id": "t2", "outcome": "merged", "head": HEAD}


def at_cycle(cycle: float) -> str:
    return (START + timedelta(minutes=30 * cycle)).isoformat()


def failed_check() -> dict:
    # One open exception whose step is a check, with no worker left on the issue.
    unknown = failure(1, step=CHECK, outcome="odd")
    state, _ = run_cycle(new_state(), events=[unknown])
    return state


def abandoned() -> dict:
    state, _ = run_cycle(new_state({"issue": 7}), events=[ABANDONED], workers=[])
    return state


def clear_row(state: dict, cycle: int = 2, **fields: Value) -> dict:
    event = {**CLEAR, "id": state["exceptions"][0]["id"], "at": at_cycle(cycle), **fields}
    return run_cycle(state, cycle, events=[event])[0]


def receipt_of(state: dict, cycle: float = 3, **fields: Value) -> dict:
    event = {"kind": "rechecked", "id": state["exceptions"][0]["id"], "step": CHECK, "head": HEAD}
    return {**event, "run": "run-9", "at": at_cycle(cycle), "result": "passed", **fields}


def recheck_row(state: dict, row: int = 0) -> dict:
    exception = state["exceptions"][row]
    return exception["recheck"]


def owed_row(state: dict, step: str | None = CHECK, row: int = 0) -> dict:
    exception = state["exceptions"][row]
    return next(owed for owed in exception["owed"] if owed["step"] == step)


def recheck_result(state: dict, row: int = 0) -> str:
    return str(recheck_row(state, row)["result"])


def launch_again(state: dict, cycle: int, thread: str = "t2") -> dict:
    state, decision = pick(state, cycle)
    expect_equal(decision["action"], "launch")
    state["active_workers"].append({"issue": 7, "thread_id": thread, "launch_cycle": str(cycle)})
    return state
