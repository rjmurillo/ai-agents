"""Check that the traveler record can read what the dispatch guard writes."""

from __future__ import annotations

from scripts.factory import dispatcher_state as ds
from scripts.factory import traveler_events as te
from tests.factory.dispatch_guard_helpers import failure, new_state, run_cycle
from tests.factory.dispatch_recheck_helpers import CHECK, at_cycle, clear_row, receipt_of
from tests.factory.dispatcher_state_helpers import record_example
from tests.factory.traveler_helpers import (
    LATER,
    MERGED,
    THREAD,
    WORKER,
    comment,
    ids,
    project,
)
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


def test_an_exception_that_opens_again_gets_a_second_entry_and_exit() -> None:
    state, _ = run_cycle(new_state(), events=[failure(1, step=CHECK, outcome="odd", id="4021")])
    cleared = clear_row(state)
    failed, _ = run_cycle(cleared, 3, events=[receipt_of(cleared, run="4022", result="failed")])
    comments: list[dict] = []
    for number, stage in enumerate((state, cleared, failed, clear_row(failed, 4)), 1):
        events, warnings, _ = project(stage, LATER)
        expect_equal(warnings, [])
        new = te.unrecorded(te.fold(comments), events[7])
        expect_equal(len(new), 1)
        comments.append(comment(te.render(new, 7), number))
    rows = te.fold(comments).events
    first = state["exceptions"][0]["id"]
    again = f"{first}:2026-12-29T01:30:00Z"
    wanted = [("enter", first, 1), ("exit", first, 2), ("enter", again, 3), ("exit", again, 4)]
    expect_equal(
        [(event["id"], event["at"]) for event in rows],
        [(f"exception_{way}:{key}", te.utc_time(at_cycle(cycle))) for way, key, cycle in wanted],
    )
    # The return points at the run of the failed recheck, not at the first failure.
    expect_equal(
        [event["pointer"] for event in rows],
        [f"{te.REPO_URL}/runs/{run}" for run in (4021, 4021, 4022, 4022)],
    )


def test_a_return_with_no_link_in_its_evidence_has_no_pointer() -> None:
    row = {
        "id": "unknown:7:2026-12-29T00:30:00Z",
        "issue": 7,
        "name": "unknown",
        "entered_at": at_cycle(1),
    }
    row |= {"pointer": "4021", "reopened_at": at_cycle(2)}
    for evidence in ("no failed recheck is left", ["the work merged with no pass"], None, []):
        events, warnings, _ = project({"exceptions": [{**row, "evidence": evidence}]}, LATER)
        expect_equal(warnings, [])
        expect_equal([event["pointer"] for event in events[7]], [f"{te.REPO_URL}/runs/4021", None])


def test_the_guard_keeps_the_fraction_of_a_second() -> None:
    # The guard compares this time with a body edit, and both can be in the same second.
    event = {**END, "outcome": "abandoned", "abandoned_at": "2026-12-29T11:00:00.900+02:00"}
    state = _after(WORKER, event)
    kept = "2026-12-29T09:00:00.900000Z"
    expect_equal(state["finished"][-1]["abandoned_at"], kept)


def test_a_repeated_verdict_row_fills_an_empty_time() -> None:
    verdict = MERGED["verdicts"][0]
    rows = [{**verdict, "at": None}, {**verdict, "at": at_cycle(1)}]
    events, warnings, _ = project({"finished": [{**MERGED, "verdicts": rows}]}, LATER)
    expect_equal(warnings, [])
    times = [event["at"] for event in events[7] if event["kind"] == "verdict"]
    expect_equal(times, [te.utc_time(at_cycle(1))])
