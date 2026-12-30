"""Check that the dispatch guard routes every end and bounds every issue.

Issues #8609 and #8610. The dispatcher is prose that a model follows, so these tests hold
the caps, the counts, and the routes in the program that writes the next state.
"""

from __future__ import annotations

import copy
import json
import re

import pytest

from scripts.factory import dispatch_guard as guard
from scripts.factory import dispatch_rules as rules
from tests.factory.dispatch_guard_helpers import (
    CONFIG,
    LIMITS,
    failure,
    new_state,
    open_names,
    pick,
    routed,
    run_cycle,
    worker_read,
)
from tests.lib.expectations import expect, expect_equal

# The config.


def test_the_shipped_config_is_valid() -> None:
    rules.check_routes(CONFIG)


def test_every_route_names_a_section_that_exists() -> None:
    folder = guard.DEFAULT_ROUTES.parent
    for name, row in CONFIG["outcomes"].items():
        target, _, anchor = row["to"].partition("#")
        text = (folder / target).read_text(encoding="utf-8")
        headings = re.findall(r"^#+ (.+)$", text, re.MULTILINE)
        slugs = {re.sub(r"[^\w\- ]", "", h.lower()).replace(" ", "-") for h in headings}
        expect(anchor in slugs, f"{name} goes to {row['to']}, which has no such section")


@pytest.mark.parametrize("outcome", sorted(rules.OUTCOMES))
def test_a_missing_outcome_stops_the_guard(outcome: str) -> None:
    config = copy.deepcopy(CONFIG)
    del config["outcomes"][outcome]
    with pytest.raises(rules.InputError, match=outcome):
        rules.check_routes(config)


def _broken(change: str) -> dict:
    config = copy.deepcopy(CONFIG)
    if change == "schema":
        config["schema"] = "other"
    elif change == "limits":
        config["limits"] = []
    elif change == "holding route":
        config["outcomes"]["stalled"]["route"] = "snooze"
    elif change == "no target":
        config["outcomes"]["stalled"]["to"] = ""
    else:
        config["limits"]["same_failure"] = json.loads(change)
    return config


@pytest.mark.parametrize(
    "change", ["schema", "limits", "holding route", "no target", "0", "true", "null", "2.5"]
)
def test_a_config_that_removes_a_bound_or_a_route_is_refused(change: str) -> None:
    with pytest.raises(rules.InputError):
        rules.check_routes(_broken(change))


# How a worker ends.


@pytest.mark.parametrize(
    ("said", "recorded", "opened"),
    [
        ("merged", "merged", []),
        ("stalled", "stalled", []),
        ("abandoned", "abandoned", ["abandoned"]),
        ("snoozed", "stalled", ["unknown"]),
        (None, "stalled", ["unknown"]),
    ],
)
def test_every_end_frees_the_slot_and_has_a_route(
    said: str | None, recorded: str, opened: list[str]
) -> None:
    kept = {
        "thread_id": "t",
        "attempts": [{"run": "r", "kind": "launch"}],
        "config_version": "a" * 40,
        "launch_base_sha": "b" * 40,
    }
    worker = {"issue": 7, **kept}
    event = {"kind": "ended", "issue": 7, "thread_id": "t", "outcome": said, "evidence": ["link"]}
    state, result = run_cycle(new_state(worker), events=[event], workers=[])
    expect_equal(state["active_workers"], [])
    expect_equal(state["finished"][0]["outcome"], recorded)
    expect_equal({key: state["finished"][0].get(key) for key in kept}, kept)
    expect_equal(open_names(state), opened)
    expect_equal(len(routed(result)), 1)


def test_a_replayed_end_changes_nothing() -> None:
    event = {"kind": "ended", "issue": 7, "thread_id": "t", "outcome": "stalled"}
    state, _ = run_cycle(new_state({"issue": 7}), events=[event], workers=[])
    again, _ = run_cycle(state, events=[event], workers=[])
    expect_equal(again["issue_bounds"], state["issue_bounds"])
    expect_equal(len(again["finished"]), 1)


def test_the_guard_keeps_the_fields_it_does_not_own() -> None:
    other: dict = {"quota_reports": [1], "cycle": 9, "tier_b_incidents": {"a": 1}, "new_field": "x"}
    before = new_state({"issue": 7, "saved_route": {"m": 1}}, **other)
    unchanged = copy.deepcopy(before)
    state, _ = run_cycle(before, workers=[worker_read(7)])
    expect_equal({key: state[key] for key in other}, other)
    expect_equal(state["active_workers"][0]["saved_route"], {"m": 1})
    expect_equal(before, unchanged)


# The attempt cap.


def test_the_cap_counts_workers_across_cycles_and_then_refuses_a_pick() -> None:
    state = new_state()
    for cycle in range(1, LIMITS["worker_attempts_per_issue"] + 1):
        state, decision = pick(state, cycle * 10)
        expect_equal(decision["action"], "launch")
        state["active_workers"].append(
            {"issue": 7, "thread_id": f"t{cycle}", "launch_cycle": cycle * 10}
        )
        end = {"kind": "ended", "issue": 7, "thread_id": f"t{cycle}", "outcome": "stalled"}
        state, _ = run_cycle(state, cycle * 10 + 1, events=[end], workers=[])
    expect_equal(open_names(state), ["attempt_cap"])
    state, decision = pick(state, 90)
    expect_equal(decision["action"], "refuse")
    expect_equal(decision["exceptions"], [state["exceptions"][0]["id"]])


def test_attempts_from_before_the_guard_count_once() -> None:
    old = [{"issue": 7, "outcome": word} for word in ("stalled", "merged", "stalled", "stalled")]
    state, decision = pick(new_state(finished=old), 1)
    expect_equal(decision["action"], "refuse")
    expect_equal(open_names(state), ["attempt_cap"])
    state, _ = pick(state, 2)
    expect_equal(state["issue_bounds"]["7"]["worker_attempts"], 3)


def test_the_first_run_counts_archived_attempts_once() -> None:
    rows = [{"issue": 7, "outcome": "stalled", "thread_id": name} for name in "abc"]
    state = new_state(finished=rows[:1])
    events = [{"kind": "pick", "issue": 7}]
    copies = [*rows, *rows[1:]]
    state, result = run_cycle(state, events=events, history=copies)
    expect_equal(state["issue_bounds"]["7"]["worker_attempts"], 3)
    expect_equal(result["decisions"][-1]["action"], "refuse")
    state, _ = run_cycle(state, 2, history=rows)
    expect_equal(state["issue_bounds"]["7"]["worker_attempts"], 3)


def test_a_clear_gives_a_new_budget_and_a_new_launch() -> None:
    state, _ = pick(new_state(finished=[{"issue": 7, "outcome": "stalled"}] * 3), 1)
    clear = {"kind": "clear", "id": state["exceptions"][0]["id"], "by": "june"}
    event = {**clear, "disposition": "relaunch", "evidence": "link"}
    state, _ = run_cycle(state, 2, events=[event])
    row = state["exceptions"][0]
    expect_equal(row["cleared"], {"by": "june", "disposition": "relaunch", "evidence": "link"})
    expect_equal(pick(state, 3)[1]["action"], "launch")


@pytest.mark.parametrize("field", ["by", "evidence", "disposition", "id"])
def test_a_clear_needs_an_owner_a_disposition_and_evidence(field: str) -> None:
    state, _ = pick(new_state(finished=[{"issue": 7, "outcome": "stalled"}] * 3), 1)
    event = {"by": "june", "disposition": "relaunch", "evidence": "link"}
    event = {"kind": "clear", "id": state["exceptions"][0]["id"], **event, field: ""}
    with pytest.raises(rules.InputError):
        run_cycle(state, 2, events=[event])


def test_a_merge_removes_the_bounds() -> None:
    state, _ = run_cycle(new_state({"issue": 7}), events=[failure(1)], workers=[worker_read(7)])
    event = {"kind": "ended", "issue": 7, "thread_id": "t", "outcome": "merged"}
    state, _ = run_cycle(state, 2, events=[event], workers=[])
    expect_equal(state["issue_bounds"], {})


# The same failure three times.


def test_the_third_equal_failure_ends_the_worker_and_requeues_in_one_cycle() -> None:
    state = new_state({"issue": 7, "thread_id": "t"})
    for number, error in enumerate(["exit 1 after 12s", "exit 1 after 90s"], start=1):
        state, _ = run_cycle(
            state, number, events=[failure(number, error)], workers=[worker_read(7)]
        )
        expect_equal(len(state["active_workers"]), 1)
    pick = {"kind": "pick", "issue": 7}
    state, result = run_cycle(state, 3, events=[failure(3, "exit 1 after 4s"), pick], workers=[])
    expect_equal(state["active_workers"], [])
    expect_equal(state["finished"][0]["reason"], "same_failure")
    expect_equal(result["decisions"][0]["route"], "fresh_worker")
    expect_equal(result["decisions"][-1]["action"], "launch")
    expect_equal(result["decisions"][-1]["earlier_threads"], ["t"])


@pytest.mark.parametrize(
    "events",
    [
        [failure(1), failure(1), failure(1)],
        [failure(1, "a"), failure(2, "b"), failure(3, "c")],
        [failure(1, step="read"), failure(2, step="send"), failure(3, step="merge")],
    ],
    ids=["one run", "three errors", "three steps"],
)
def test_failures_that_differ_do_not_end_a_worker(events: list[dict]) -> None:
    state, _ = run_cycle(new_state({"issue": 7}), events=events, workers=[worker_read(7)])
    expect_equal(len(state["active_workers"]), 1)


def test_a_fresh_worker_does_not_restart_the_failure_count() -> None:
    state, _ = run_cycle(
        new_state({"issue": 7}), events=[failure(n) for n in (1, 2, 3)], workers=[]
    )
    state["active_workers"].append({"issue": 7})
    state, _ = run_cycle(state, 2, events=[failure(4)], workers=[])
    expect_equal(state["active_workers"], [])
    expect_equal(state["issue_bounds"]["7"]["worker_attempts"], 2)


@pytest.mark.parametrize("event", ["ended", "failure"])
def test_an_event_from_an_earlier_thread_never_ends_the_new_worker(event: str) -> None:
    facts = (
        failure(3, thread_id="old")
        if event == "failure"
        else {"kind": "ended", "issue": 7, "thread_id": "old", "outcome": "stalled"}
    )
    before = [failure(1, thread_id="old"), failure(2, thread_id="old")]
    state = new_state({"issue": 7, "thread_id": "new"})
    state, _ = run_cycle(state, events=[*before, facts], workers=[worker_read(7)])
    expect_equal([row["thread_id"] for row in state["active_workers"]], ["new"])
    expect_equal(state["finished"], [])


def test_a_late_failure_of_an_ended_thread_leaves_the_fresh_launch_alone() -> None:
    state = new_state({"issue": 7, "thread_id": "old"})
    events = [failure(n, thread_id="old") for n in (1, 2, 3)]
    state, _ = run_cycle(state, events=events, workers=[worker_read(7)])
    state, result = run_cycle(state, 1, events=[{"kind": "pick", "issue": 7}])
    expect_equal(result["decisions"][-1]["action"], "launch")
    state["pending_launch"] = {"issue": 7, "clientRequestId": "q", "launch_cycle": 1}
    state, result = run_cycle(state, 1, events=[failure(4, thread_id="old")])
    expect_equal(result["decisions"][-1]["action"], "counted")
    expect_equal(state["pending_launch"]["clientRequestId"], "q")
    expect_equal(open_names(state), [])


@pytest.mark.parametrize("fresh", [True, False])
def test_a_late_merge_of_an_ended_thread_changes_its_entry(*, fresh: bool) -> None:
    end = {"kind": "ended", "issue": 7, "thread_id": "old", "outcome": "stalled"}
    before = new_state({"issue": 7, "thread_id": "old"})
    state, _ = run_cycle(before, events=[{**end, "evidence": ["why"]}], workers=[])
    if fresh:
        state, _ = pick(state, 2)
        state["active_workers"].append({"issue": 7, "thread_id": "new", "launch_cycle": 2})
    merge = {**end, "outcome": "merged", "pr": 9, "head": "c" * 40}
    reads = [worker_read(7)] if fresh else []
    for cycle in (3, 4):
        state, result = run_cycle(state, cycle, events=[merge], workers=reads)
    expect_equal(result["decisions"][0]["action"], "ignored")
    entry = state["finished"][0]
    expect_equal((entry["outcome"], entry["pr"], entry["evidence"]), ("merged", 9, ["why"]))
    expect("reason" not in entry, "the merged entry keeps the reason of the stall")
    expect_equal(len(state["active_workers"]), int(fresh))
    expect_equal(open_names(state), [])
    counts = [row["worker_attempts"] for row in state["issue_bounds"].values()]
    expect(not any(counts), "the merge left a spent attempt")


def test_new_work_forgets_old_provider_failures_but_not_old_errors() -> None:
    state = new_state({"issue": 7})
    for number, cycle in enumerate((1, 15, 30)):
        failures = [failure(number, outcome="never_started")]
        state, _ = run_cycle(
            state, cycle, events=failures, workers=[worker_read(7, progress=f"a{cycle}")]
        )
        state, _ = run_cycle(state, cycle + 1, workers=[worker_read(7, progress=f"b{cycle}")])
    expect_equal(len(state["active_workers"]), 1)
    for number, cycle in enumerate((40, 50, 60)):
        push = [worker_read(7, progress=f"c{cycle}")]
        state, _ = run_cycle(state, cycle, events=[failure(f"e{number}")], workers=push)
    expect_equal(state["active_workers"], [])


@pytest.mark.parametrize("waiting", [[], [{"issue": 7, "pr": 9}]])
def test_a_push_in_the_cycle_of_the_last_provider_failure_keeps_the_worker(waiting: list) -> None:
    state = new_state({"issue": 7}, merge_train={"waiting": waiting, "active": None})
    for number, progress in ((1, "a"), (2, "a"), (3, "b")):
        lost = [failure(number, outcome="provider_failure")]
        reads = [worker_read(7, progress=progress)]
        state, _ = run_cycle(state, number, events=lost, workers=reads)
    expect_equal(len(state["active_workers"]), 1)
    kept = state["issue_bounds"]["7"]["failures"].values()
    expect_equal([len(row["runs"]) for row in kept], [1])
    for number in (4, 5):
        lost = [failure(number, outcome="provider_failure")]
        state, _ = run_cycle(state, number, events=lost, workers=[worker_read(7, progress="b")])
    expect_equal(state["active_workers"], [])


def test_new_work_on_one_issue_keeps_the_provider_failures_of_another() -> None:
    state = new_state({"issue": 7}, {"issue": 8})
    lost = failure(1, outcome="never_started", issue=8)
    reads = [worker_read(7, progress="a"), worker_read(8)]
    state, _ = run_cycle(state, 1, events=[lost], workers=reads)
    reads = [worker_read(7, progress="b"), worker_read(8)]
    state, _ = run_cycle(state, 2, workers=reads)
    expect_equal(len(state["issue_bounds"]["8"]["failures"]), 1)


def test_an_unknown_failure_that_repeats_ends_the_worker() -> None:
    state = new_state({"issue": 7})
    for number, reads in ((1, [worker_read(7)]), (2, [worker_read(7)]), (3, [])):
        lost = failure(number, outcome="paused")
        state, _ = run_cycle(state, number, events=[lost], workers=reads)
    expect_equal(state["active_workers"], [])
    expect_equal(state["finished"][0]["reason"], "unknown")
    expect_equal([row["name"] for row in state["exceptions"]], ["unknown"])


def test_a_failure_in_the_cycle_that_ended_a_worker_does_not_open_an_exception() -> None:
    events = [failure(n) for n in (1, 2, 3, 4)]
    state, _ = run_cycle(new_state({"issue": 7}), events=events, workers=[])
    expect_equal(open_names(state), [])


def test_a_launch_that_never_resolves_leaves_the_queue() -> None:
    state, _ = pick(new_state(), 1)
    state["pending_launch"] = {"issue": 7, "clientRequestId": "q", "launch_cycle": 1}
    for cycle in range(2, 5):
        expect(state["pending_launch"] is not None, "the reservation left the queue too early")
        event = failure(0, f"timeout kind {cycle}", outcome="launch_unresolved", id="q")
        state, _ = run_cycle(state, cycle, events=[event, event])
    expect_equal(state["pending_launch"], None)
    expect_equal(open_names(state), ["repeat_failure"])
    [row] = state["exceptions"]
    expect_equal(row["pending_launch"]["clientRequestId"], "q")
    expect_equal(pick(state, 5)[1]["action"], "refuse")
    expect_equal(pick(state, 5, issue=8)[1]["action"], "launch")


def test_an_unknown_failure_goes_to_june() -> None:
    event = failure(1, outcome="paused")
    state, _ = run_cycle(new_state({"issue": 7}), events=[event], workers=[worker_read(7)])
    expect_equal(open_names(state), ["unknown"])


def test_the_state_never_holds_error_text() -> None:
    text = "token sk-not-a-real-one was refused"
    events = [
        failure(1, text),
        {"kind": "cycle_failed", "source": "gh", "error": text},
        {"kind": "ended", "issue": 7, "thread_id": "t", "outcome": text},
        {"kind": "ended", "issue": 7, "thread_id": "old", "outcome": text},
        failure(2, outcome=text),
        failure(2, outcome=text),
    ]
    for outage in (None, {"at": "x"}):
        before = new_state({"issue": 7, "thread_id": "t"}, quota_outage=outage)
        state, result = run_cycle(before, events=events, workers=[worker_read(7)])
        expect("sk-not" not in json.dumps([state, result]), "the error text is in the output")


@pytest.mark.parametrize(
    ("first", "second", "same"),
    [
        ("Timeout after 30s", "timeout after 31.5 seconds", True),
        ("at 2026-12-29T01:02:03Z", "at 2026-12-30 04:05:06", True),
        ("run 1234567 died", "run 7654321 died", True),
        ("try 1/3 failed", "try 2/3 failed", True),
        ("exit code 1", "exit code 2", False),
        ("HTTP 401", "HTTP 500", False),
        ("no module added", "no module faded", False),
    ],
)
def test_a_signature_ignores_only_volatile_values(first: str, second: str, *, same: bool) -> None:
    expect_equal(rules.signature(first) == rules.signature(second), same)
