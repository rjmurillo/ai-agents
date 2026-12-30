"""Check that the traveler record can read what the dispatch guard writes."""

from __future__ import annotations

from scripts.factory import dispatcher_state as ds
from tests.factory.dispatch_guard_helpers import run_cycle
from tests.factory.dispatcher_state_helpers import record_example
from tests.factory.traveler_helpers import LATER, MERGED, THREAD, WORKER, ids, project
from tests.lib.expectations import expect_equal

END = {"kind": "ended", "issue": 7, "thread_id": THREAD}


def _after(worker: dict, event: dict) -> dict:
    before = {**record_example(), "active_workers": [worker]}
    state, _ = run_cycle(before, events=[event], workers=[])
    expect_equal(ds.check(state), ([], []))
    return state


def test_a_merge_that_the_guard_wrote_keeps_the_whole_evidence_list() -> None:
    told = ("outcome", "pr", "head", "merged_at", "finished_at", "evidence")
    event = {**END, **{key: MERGED[key] for key in told}, "merged_at": "2026-12-29T11:00:00+02:00"}
    event["finished_at"] = "2026-12-29T09:30:00"
    state = _after({**WORKER, "verdicts": MERGED["verdicts"]}, event)
    expect_equal(state["active_workers"], [])
    expect_equal(project(state, LATER), project({"finished": [MERGED]}, LATER))


def test_an_exception_that_the_guard_opened_is_an_event() -> None:
    state = _after(WORKER, {**END, "outcome": "abandoned"})
    events, warnings, _ = project(state, LATER)
    expect_equal(warnings, [])
    kinds = [name.split(":", 1)[0] for name in ids(events[7])]
    expect_equal(sorted(kinds), ["dispatch", "exception_enter", "outcome", "run_start"])
