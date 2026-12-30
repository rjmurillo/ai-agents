"""Walk each short order of events, and compare each closed exception with the history.

The oracle reads only the events that the walk gave. It does not read the owed steps, so
it finds a close that the guard's own record would explain away.
"""

from __future__ import annotations

import copy
from collections.abc import Callable, Iterable, Iterator

import pytest

from scripts.factory.dispatch_kinds import recheck_of
from tests.factory.dispatch_guard_helpers import failure, run_cycle, worker_read
from tests.factory.dispatch_recheck_helpers import (
    CHECK,
    CLEAR,
    HEAD,
    abandoned,
    at_cycle,
    failed_check,
    receipt_of,
)
from tests.lib.expectations import expect_equal

OTHER = "b" * 40
FIRST = 2
DEPTH = 4
MOVES = {
    "fail": {},
    "relaunch": {"disposition": "relaunch"},
    "drop": {"disposition": "close", "reason": "not_planned"},
    "pass": {"head": HEAD},
    "pass other": {"head": OTHER},
    "red": {"head": HEAD, "result": "failed"},
    "late red": {"head": HEAD, "result": "failed"},
    "merge": {"head": HEAD},
    "merge other": {"head": OTHER},
    "abandon": {"outcome": "abandoned"},
    "closed": {},
    "pick": {},
}
CLEARS = ("relaunch", "drop")
MERGES = ("merge", "merge other")
ENDS = (*MERGES, "abandon")
#: How many cycles ago a late run ended. June's clear can come between its end and its news.
LATE = 1.5
#: One step of the history: the cycle in which the move happened, and its name.
Past = list[tuple[float, str]]
#: The history, the result of the recheck, and what is wrong.
Found = tuple[Past, str | None, list[str]]
Start = Callable[[], dict]


def _clear(state: dict, cycle: int, move: str) -> dict:
    fields = {"id": state["exceptions"][0]["id"], "at": at_cycle(cycle)}
    return {**CLEAR, **MOVES[move], **fields}


def _when(cycle: int, move: str) -> float:
    return cycle - LATE if move == "late red" else cycle


def _receipt(state: dict, cycle: int, move: str) -> dict:
    return receipt_of(state, _when(cycle, move), run=f"{move}-{cycle}", **MOVES[move])


def _end(state: dict, cycle: int, move: str) -> dict | None:
    # Without a worker, nobody can merge or abandon the work.
    fields = {"kind": "ended", "issue": 7, "outcome": "merged", "finished_at": at_cycle(cycle)}
    threads = [worker["thread_id"] for worker in state["active_workers"]]
    return {**fields, "thread_id": threads[0], **MOVES[move]} if threads else None


def _event(state: dict, cycle: int, move: str, past: Past) -> dict | None:
    """Build the event that the runner gives for a move.

    Returns:
        The event, or None for a move that cannot happen in this state.
    """
    if move in MAKERS:
        return MAKERS[move](state, cycle, move)
    merges = sum(name in MERGES for _, name in past)
    again = {"reopened_at": at_cycle(cycle), "merges": merges} if merges else {}
    others = {
        "fail": failure(f"fail-{cycle}", step=CHECK, outcome="odd", at=at_cycle(cycle)),
        "closed": {"kind": "issue_closed", "issue": 7},
        "pick": {"kind": "pick", "issue": 7, "body_edited_at": at_cycle(cycle), **again},
    }
    return others[move]


MAKERS = {
    "relaunch": _clear,
    "drop": _clear,
    "pass": _receipt,
    "pass other": _receipt,
    "red": _receipt,
    "late red": _receipt,
    "merge": _end,
    "merge other": _end,
    "abandon": _end,
}


def _step(state: dict, cycle: int, move: str, past: Past) -> dict | None:
    event = _event(state, cycle, move, past)
    if event is None:
        return None
    rows = [] if move in ENDS else state["active_workers"]
    reads = [worker_read(row["issue"], progress=cycle) for row in rows]
    after, result = run_cycle(copy.deepcopy(state), cycle, events=[event], workers=reads)
    if move == "pick" and result["decisions"][-1]["action"] == "launch":
        worker = {"issue": 7, "thread_id": f"t{cycle}", "launch_cycle": str(cycle)}
        after["active_workers"].append(worker)
    return after


def _last(past: Past, *moves: str) -> float:
    return max((cycle for cycle, move in past if move in moves), default=0)


def _has_proof(past: Past, *, check: bool) -> bool:
    """Say whether the history shows a pass of the step that failed.

    Returns:
        For a check, True for a pass after its last failure, on the newest merge if one
        exists. For the work, True for a merge after its last abandon.
    """
    merged = _last(past, *MERGES)
    if not check:
        return merged > _last(past, "abandon")
    failed = _last(past, "fail", "red", "late red")
    on = {"merge": ["pass"], "merge other": ["pass other"]}
    names = on[dict(past)[merged]] if merged else ["pass", "pass other"]
    return _last(past, *names) > failed


def _is_over(state: dict) -> bool:
    # After a row passed for good, the same failure opens a new row.
    recheck = recheck_of(state["exceptions"][0])
    return recheck["result"] == "passed" and bool(recheck.get("settled"))


def _faults(state: dict, past: Past) -> list[str]:
    row = state["exceptions"][0]
    if row["exited_at"] is None:
        return []
    check, result = row["step"] == CHECK, row["recheck"]["result"]
    faults = []
    if not _last(past, *CLEARS, "closed", *([] if check else ["pick"])):
        faults.append("closed by nobody")
    if result == "passed" and not _has_proof(past, check=check):
        faults.append("passed without proof")
    allowed = ("drop",) if check else ("drop", "closed")
    if result == "waived" and not _last(past, *allowed):
        faults.append("waived by nobody")
    if check and result == "waived" and _last(past, "drop") < _last(past, *MERGES, "pick"):
        faults.append("an old drop covers new work")
    return faults


def _walk(state: dict, cycle: int, moves: Iterable[str], past: Past) -> Iterator[Found]:
    """Take each move, check the result, and go on from there.

    Yields:
        The history after a move, with the result and the faults.
    """
    steps = ((move, _step(state, cycle, move, past)) for move in moves)
    for move, after in ((move, after) for move, after in steps if after is not None):
        now = [*past, (_when(cycle, move), move)]
        result = recheck_of(after["exceptions"][0])["result"]
        yield now, result, [] if _is_over(state) else _faults(after, now)
        if len(now) < DEPTH:
            yield from _walk(after, cycle + 1, MOVES, now)


@pytest.mark.parametrize("start", [failed_check, abandoned])
def test_no_order_of_events_closes_an_exception_without_its_proof(start: Start) -> None:
    found = list(_walk(start(), FIRST, MOVES, []))
    expect_equal([(past, faults) for past, _, faults in found if faults][:3], [])
    # The walk is only proof if it gets to each result.
    expect_equal(
        {result for _, result, _ in found}, {None, "pending", "passed", "failed", "waived"}
    )
