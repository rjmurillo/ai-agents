"""Check that the dispatch guard routes every outcome and bounds every issue.

Issues #8609 and #8610. The dispatcher is prose that a model follows, so these tests hold
the caps, the counts, and the routes in the program that writes the next state.
"""

from __future__ import annotations

import copy
import json
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from scripts.factory import dispatch_guard as guard
from tests.lib.expectations import expect, expect_equal

ROOT = Path(__file__).resolve().parents[2]
CONFIG = json.loads(guard.DEFAULT_ROUTES.read_text(encoding="utf-8"))
LIMITS = CONFIG["limits"]
START = datetime(2026, 12, 29, tzinfo=timezone.utc)
LOST = "mcp:97c4afcf-4a6d-447e-b51f-944d6cc227f6"


def _state(*workers: dict, **fields: object) -> dict:
    return {
        "schema": guard.STATE_SCHEMA,
        "active_workers": [dict(row) for row in workers],
        "finished": [],
        **fields,
    }


def _run(state: dict, cycle: int = 1, **facts: object) -> tuple[dict, dict]:
    """Apply one cycle of facts, 30 minutes after the one before it.

    Returns:
        The next state and the printed result.
    """
    now = (START + timedelta(minutes=30 * int(cycle or 1))).isoformat()
    applied = guard.Guard(
        state, {"now": now, "cycle": cycle, "relay_ok": True, **facts}, copy.deepcopy(CONFIG)
    )
    result = applied.run()
    return applied.state, result


def _read(issue: int, **fields: object) -> dict:
    return {"issue": issue, "readable": True, "run_count": 1, "progress": None, **fields}


def _failure(number: object, error: str = "boom", **fields: object) -> dict:
    row = {"kind": "failure", "issue": 7, "id": f"run-{number}", "error": error}
    return {**row, "outcome": "failed", "step": "launch", **fields}


def _open(state: dict) -> list[str]:
    return [row["name"] for row in state["exceptions"] if row["exited_at"] is None]


def _outcomes(result: dict) -> list[str]:
    return [row["outcome"] for row in result["decisions"] if "route" in row]


def _pick(state: dict, cycle: int, issue: int = 7, **event: object) -> tuple[dict, dict]:
    workers = [_read(row["issue"], progress=cycle) for row in state["active_workers"]]
    state, result = _run(
        state, cycle, workers=workers, events=[{"kind": "pick", "issue": issue, **event}]
    )
    return state, result["decisions"][-1]


# The config.


def test_the_shipped_config_is_valid() -> None:
    guard.check_routes(CONFIG)


def test_every_route_names_a_section_that_exists() -> None:
    folder = guard.DEFAULT_ROUTES.parent
    for name, row in CONFIG["outcomes"].items():
        target, _, anchor = row["to"].partition("#")
        text = (folder / target).read_text(encoding="utf-8")
        headings = re.findall(r"^#+ (.+)$", text, re.MULTILINE)
        slugs = {re.sub(r"[^\w\- ]", "", h.lower()).replace(" ", "-") for h in headings}
        expect(anchor in slugs, f"{name} goes to {row['to']}, which has no such section")


@pytest.mark.parametrize("outcome", sorted(guard.OUTCOMES))
def test_a_missing_outcome_stops_the_guard(outcome: str) -> None:
    config = copy.deepcopy(CONFIG)
    del config["outcomes"][outcome]
    with pytest.raises(guard.InputError, match=outcome):
        guard.check_routes(config)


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
    with pytest.raises(guard.InputError):
        guard.check_routes(_broken(change))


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
    worker = {"issue": 7, "thread_id": "t", "attempts": [{"run": "r", "kind": "launch"}]}
    event = {"kind": "ended", "issue": 7, "thread_id": "t", "outcome": said, "evidence": ["link"]}
    state, result = _run(_state(worker), events=[event], workers=[])
    expect_equal(state["active_workers"], [])
    expect_equal(state["finished"][0]["outcome"], recorded)
    expect_equal(state["finished"][0]["attempts"], worker["attempts"])
    expect_equal(_open(state), opened)
    expect_equal(len(_outcomes(result)), 1)


def test_a_replayed_end_changes_nothing() -> None:
    event = {"kind": "ended", "issue": 7, "thread_id": "t", "outcome": "stalled"}
    state, _ = _run(_state({"issue": 7}), events=[event], workers=[])
    again, _ = _run(state, events=[event], workers=[])
    expect_equal(again["issue_bounds"], state["issue_bounds"])
    expect_equal(len(again["finished"]), 1)


def test_the_guard_keeps_the_fields_it_does_not_own() -> None:
    other = {"quota_reports": [1], "cycle": 9, "tier_b_incidents": {"a": 1}, "new_field": "x"}
    before = _state({"issue": 7, "saved_route": {"m": 1}}, **other)
    unchanged = copy.deepcopy(before)
    state, _ = _run(before, workers=[_read(7)])
    expect_equal({key: state[key] for key in other}, other)
    expect_equal(state["active_workers"][0]["saved_route"], {"m": 1})
    expect_equal(before, unchanged)


# The attempt cap.


def test_the_cap_counts_workers_across_cycles_and_then_refuses_a_pick() -> None:
    state = _state()
    for cycle in range(1, LIMITS["worker_attempts_per_issue"] + 1):
        state, decision = _pick(state, cycle * 10)
        expect_equal(decision["action"], "launch")
        state["active_workers"].append({"issue": 7, "thread_id": f"t{cycle}"})
        end = {"kind": "ended", "issue": 7, "thread_id": f"t{cycle}", "outcome": "stalled"}
        state, _ = _run(state, cycle * 10 + 1, events=[end], workers=[])
    expect_equal(_open(state), ["attempt_cap"])
    state, decision = _pick(state, 90)
    expect_equal(decision["action"], "refuse")
    expect_equal(decision["exceptions"], [state["exceptions"][0]["id"]])


def test_attempts_from_before_the_guard_count_once() -> None:
    old = [{"issue": 7, "outcome": word} for word in ("stalled", "merged", "stalled", "stalled")]
    state, decision = _pick(_state(finished=old), 1)
    expect_equal(decision["action"], "refuse")
    expect_equal(_open(state), ["attempt_cap"])
    state, _ = _pick(state, 2)
    expect_equal(state["issue_bounds"]["7"]["worker_attempts"], 3)


def test_a_clear_gives_a_new_budget_and_a_new_launch() -> None:
    state, _ = _pick(_state(finished=[{"issue": 7, "outcome": "stalled"}] * 3), 1)
    clear = {"kind": "clear", "id": state["exceptions"][0]["id"], "by": "june"}
    event = {**clear, "disposition": "relaunch", "evidence": "link"}
    state, _ = _run(state, 2, events=[event])
    row = state["exceptions"][0]
    expect_equal(row["cleared"], {"by": "june", "disposition": "relaunch", "evidence": "link"})
    expect_equal(_pick(state, 3)[1]["action"], "launch")


@pytest.mark.parametrize("field", ["by", "evidence", "disposition", "id"])
def test_a_clear_needs_an_owner_a_disposition_and_evidence(field: str) -> None:
    state, _ = _pick(_state(finished=[{"issue": 7, "outcome": "stalled"}] * 3), 1)
    event = {"by": "june", "disposition": "relaunch", "evidence": "link"}
    event = {"kind": "clear", "id": state["exceptions"][0]["id"], **event, field: ""}
    with pytest.raises(guard.InputError):
        _run(state, 2, events=[event])


def test_a_merge_removes_the_bounds() -> None:
    state, _ = _run(_state({"issue": 7}), events=[_failure(1)], workers=[_read(7)])
    event = {"kind": "ended", "issue": 7, "thread_id": "t", "outcome": "merged"}
    state, _ = _run(state, 2, events=[event], workers=[])
    expect_equal(state["issue_bounds"], {})


# The same failure three times.


def test_the_third_equal_failure_ends_the_worker_and_requeues_in_one_cycle() -> None:
    state = _state({"issue": 7, "thread_id": "t"})
    for number, error in enumerate(["exit 1 after 12s", "exit 1 after 90s"], start=1):
        state, _ = _run(state, number, events=[_failure(number, error)], workers=[_read(7)])
        expect_equal(len(state["active_workers"]), 1)
    pick = {"kind": "pick", "issue": 7}
    state, result = _run(state, 3, events=[_failure(3, "exit 1 after 4s"), pick], workers=[])
    expect_equal(state["active_workers"], [])
    expect_equal(state["finished"][0]["reason"], "same_failure")
    expect_equal(result["decisions"][0]["route"], "fresh_worker")
    expect_equal(result["decisions"][-1]["action"], "launch")
    expect_equal(result["decisions"][-1]["earlier_threads"], ["t"])


@pytest.mark.parametrize(
    "events",
    [
        [_failure(1), _failure(1), _failure(1)],
        [_failure(1, "a"), _failure(2, "b"), _failure(3, "c")],
        [_failure(1, step="read"), _failure(2, step="send"), _failure(3, step="merge")],
    ],
    ids=["one run", "three errors", "three steps"],
)
def test_failures_that_differ_do_not_end_a_worker(events: list[dict]) -> None:
    state, _ = _run(_state({"issue": 7}), events=events, workers=[_read(7)])
    expect_equal(len(state["active_workers"]), 1)


def test_a_fresh_worker_does_not_restart_the_failure_count() -> None:
    state, _ = _run(_state({"issue": 7}), events=[_failure(n) for n in (1, 2, 3)], workers=[])
    state["active_workers"].append({"issue": 7})
    state, _ = _run(state, 2, events=[_failure(4)], workers=[])
    expect_equal(state["active_workers"], [])
    expect_equal(state["issue_bounds"]["7"]["worker_attempts"], 2)


@pytest.mark.parametrize("event", ["ended", "failure"])
def test_an_event_from_an_earlier_thread_never_ends_the_new_worker(event: str) -> None:
    facts = (
        _failure(3, thread_id="old")
        if event == "failure"
        else {"kind": "ended", "issue": 7, "thread_id": "old", "outcome": "stalled"}
    )
    before = [_failure(1, thread_id="old"), _failure(2, thread_id="old")]
    state = _state({"issue": 7, "thread_id": "new"})
    state, _ = _run(state, events=[*before, facts], workers=[_read(7)])
    expect_equal([row["thread_id"] for row in state["active_workers"]], ["new"])
    expect_equal(state["finished"], [])


def test_a_late_failure_of_an_ended_thread_leaves_the_fresh_launch_alone() -> None:
    state = _state({"issue": 7, "thread_id": "old"})
    events = [_failure(n, thread_id="old") for n in (1, 2, 3)]
    state, _ = _run(state, events=events, workers=[_read(7)])
    state, result = _run(state, 1, events=[{"kind": "pick", "issue": 7}])
    expect_equal(result["decisions"][-1]["action"], "launch")
    state["pending_launch"] = {"issue": 7, "clientRequestId": "q"}
    state, result = _run(state, 1, events=[_failure(4, thread_id="old")])
    expect_equal(result["decisions"][-1]["action"], "counted")
    expect_equal(state["pending_launch"]["clientRequestId"], "q")
    expect_equal(_open(state), [])


@pytest.mark.parametrize("fresh", [True, False])
def test_a_late_merge_of_an_ended_thread_changes_its_entry(fresh: bool) -> None:
    end = {"kind": "ended", "issue": 7, "thread_id": "old", "outcome": "stalled"}
    before = _state({"issue": 7, "thread_id": "old"})
    state, _ = _run(before, events=[{**end, "evidence": ["why"]}], workers=[])
    if fresh:
        state, _ = _pick(state, 2)
        state["active_workers"].append({"issue": 7, "thread_id": "new"})
    merge = {**end, "outcome": "merged", "pr": 9}
    reads = [_read(7)] if fresh else []
    for cycle in (3, 4):
        state, result = _run(state, cycle, events=[merge], workers=reads)
    expect_equal(result["decisions"][0]["action"], "ignored")
    entry = state["finished"][0]
    expect_equal((entry["outcome"], entry["pr"], entry["evidence"]), ("merged", 9, ["why"]))
    expect("reason" not in entry, "the merged entry keeps the reason of the stall")
    expect_equal(len(state["active_workers"]), int(fresh))
    expect_equal(_open(state), [])
    expect_equal(state["issue_bounds"].get("7", {}).get("worker_attempts", 0), 0)


def test_new_work_forgets_old_provider_failures_but_not_old_errors() -> None:
    state = _state({"issue": 7})
    for number, cycle in enumerate((1, 15, 30)):
        failures = [_failure(number, outcome="never_started")]
        state, _ = _run(state, cycle, events=failures, workers=[_read(7, progress=f"a{cycle}")])
        state, _ = _run(state, cycle + 1, workers=[_read(7, progress=f"b{cycle}")])
    expect_equal(len(state["active_workers"]), 1)
    for number, cycle in enumerate((40, 50, 60)):
        push = [_read(7, progress=f"c{cycle}")]
        state, _ = _run(state, cycle, events=[_failure(f"e{number}")], workers=push)
    expect_equal(state["active_workers"], [])


def test_an_unknown_failure_that_repeats_ends_the_worker() -> None:
    state = _state({"issue": 7})
    for number in (1, 2, 3):
        state, _ = _run(
            state,
            number,
            events=[_failure(number, outcome="paused")],
            workers=[_read(7)] if number < 3 else [],
        )
    expect_equal(state["active_workers"], [])
    expect_equal(state["finished"][0]["reason"], "unknown")
    expect_equal([row["name"] for row in state["exceptions"]], ["unknown"])


def test_a_failure_in_the_cycle_that_ended_a_worker_does_not_open_an_exception() -> None:
    events = [_failure(n) for n in (1, 2, 3, 4)]
    state, _ = _run(_state({"issue": 7}), events=events, workers=[])
    expect_equal(_open(state), [])


def test_a_launch_that_never_resolves_leaves_the_queue() -> None:
    state, _ = _pick(_state(), 1)
    state["pending_launch"] = {"issue": 7, "clientRequestId": "q"}
    for cycle in range(2, 5):
        expect(state["pending_launch"] is not None, "the reservation left the queue too early")
        event = _failure(0, f"timeout kind {cycle}", outcome="launch_unresolved", id="q")
        state, _ = _run(state, cycle, events=[event, event])
    expect_equal(state["pending_launch"], None)
    expect_equal(_open(state), ["repeat_failure"])
    expect_equal(state["exceptions"][0]["pending_launch"]["clientRequestId"], "q")
    expect_equal(_pick(state, 5)[1]["action"], "refuse")
    expect_equal(_pick(state, 5, issue=8)[1]["action"], "launch")


def test_an_unknown_failure_goes_to_june() -> None:
    event = _failure(1, outcome="paused")
    state, _ = _run(_state({"issue": 7}), events=[event], workers=[_read(7)])
    expect_equal(_open(state), ["unknown"])


def test_the_state_never_holds_error_text() -> None:
    secret = "token sk-not-a-real-one was refused"
    events = [
        _failure(1, secret),
        {"kind": "cycle_failed", "source": "gh", "error": secret},
        {"kind": "ended", "issue": 7, "thread_id": "t", "outcome": secret},
        {"kind": "ended", "issue": 7, "thread_id": "old", "outcome": secret},
        _failure(2, outcome=secret),
        _failure(2, outcome=secret),
    ]
    for outage in (None, {"at": "x"}):
        before = _state({"issue": 7, "thread_id": "t"}, quota_outage=outage)
        state, result = _run(before, events=events, workers=[_read(7)])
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
def test_a_signature_ignores_only_volatile_values(first: str, second: str, same: bool) -> None:
    expect_equal(guard.signature(first) == guard.signature(second), same)


# Workers that say nothing.


def _silent(state: dict, cycles: int, start: int = 1, **read: object) -> tuple[dict, dict]:
    result: dict = {}
    row = {"issue": 7, "readable": False, **read}
    for cycle in range(start, start + cycles):
        state, result = _run(state, cycle, workers=[row])
    return state, result


def test_worker_7597_frees_its_slot_and_requeues() -> None:
    limit = LIMITS["unreadable_cycles"]
    worker = {"issue": 7597, "thread_id": LOST}
    row = {"issue": 7597, "readable": False, "progress": "comment of 2026-12-26"}
    state = _state(worker)
    for cycle in range(1, limit):
        state, _ = _run(state, cycle, workers=[row])
    expect_equal(len(state["active_workers"]), 1)
    pick = {"kind": "pick", "issue": 7597}
    state, result = _run(state, limit, workers=[row], events=[pick])
    expect_equal(state["active_workers"], [])
    entry = state["finished"][0]
    expect_equal((entry["outcome"], entry["reason"]), ("stalled", "unreadable"))
    expect(LOST in entry["evidence"][0], "the evidence does not name the lost thread")
    expect_equal([row.get("route") for row in result["decisions"]], ["fresh_worker", None])
    expect_equal(result["decisions"][-1]["action"], "launch")
    expect_equal(result["decisions"][-1]["earlier_threads"], [LOST])


def test_an_unreadable_worker_with_an_open_pr_gets_a_takeover() -> None:
    _, result = _silent(_state({"issue": 7}), LIMITS["unreadable_cycles"], open_pr=9)
    expect_equal(result["decisions"][0]["route"], "takeover")


@pytest.mark.parametrize(
    "between",
    [
        {"workers": [_read(7)]},
        {"workers": [{"issue": 7, "readable": False, "progress": "new push"}]},
    ],
    ids=["a good read", "new work on GitHub"],
)
def test_a_sign_of_life_restarts_the_unreadable_count(between: dict) -> None:
    limit = LIMITS["unreadable_cycles"]
    state, _ = _silent(_state({"issue": 7}), limit - 1)
    state, _ = _run(state, limit, **between)
    state, _ = _run(state, limit + 1, workers=[{"issue": 7, "readable": False}])
    expect_equal(len(state["active_workers"]), 1)


def test_a_second_call_in_one_cycle_does_not_count_twice() -> None:
    state = _state({"issue": 7})
    for _ in range(LIMITS["unreadable_cycles"] + 1):
        state, _ = _run(state, 1, workers=[{"issue": 7, "readable": False}])
    expect_equal(state["active_workers"][0]["silence"]["cycles"], 1)


def test_one_cause_that_hides_every_worker_is_a_failed_cycle_with_a_longer_bound() -> None:
    state = _state({"issue": 7}, {"issue": 8})
    rows = [{"issue": issue, "readable": False} for issue in (7, 8)]
    for cycle in range(1, LIMITS["all_unreadable_cycles"]):
        state, _ = _run(state, cycle, workers=rows)
    expect_equal(len(state["active_workers"]), 2)
    expect_equal([row["step"] for row in state["exceptions"]], ["cycle:t3_read"])
    state, _ = _run(state, LIMITS["all_unreadable_cycles"], workers=rows)
    expect_equal(state["active_workers"], [])


def _hidden_for(cycles: int, *issues: int) -> dict:
    state = _state(*({"issue": issue, "thread_id": f"t{issue}"} for issue in issues))
    for cycle in range(1, cycles + 1):
        rows = [{"issue": issue, "readable": False} for issue in issues]
        state, _ = _run(state, cycle, workers=rows)
    return state


def test_one_worker_that_comes_back_does_not_end_the_others() -> None:
    hidden, limit = LIMITS["unreadable_cycles"] + 8, LIMITS["unreadable_cycles"]
    state = _hidden_for(hidden, 1, 2, 3, 4, 5, 6)
    rows = [_read(1), *({"issue": issue, "readable": False} for issue in range(2, 7))]
    for cycle in range(hidden + 1, hidden + limit):
        state, _ = _run(state, cycle, workers=rows)
    expect_equal(len(state["active_workers"]), 6)
    state, _ = _run(state, hidden + limit, workers=rows)
    expect_equal([row["issue"] for row in state["active_workers"]], [1])


def test_a_merge_does_not_end_the_other_worker_that_the_same_cause_hid() -> None:
    hidden = LIMITS["unreadable_cycles"] + 8
    state = _hidden_for(hidden, 7, 8)
    end = {"kind": "ended", "issue": 8, "thread_id": "t8", "outcome": "merged"}
    state, _ = _run(state, hidden + 1, events=[end], workers=[{"issue": 7, "readable": False}])
    expect_equal([row["issue"] for row in state["active_workers"]], [7])


@pytest.mark.parametrize(
    "facts",
    [
        {"relay_ok": False, "workers": [{"issue": 7, "readable": False}]},
        {"workers": [{"issue": 7, "readable": False}]},
    ],
)
def test_an_outage_never_ends_a_worker(facts: dict) -> None:
    state = _state({"issue": 7}, quota_outage=None if "relay_ok" in facts else {"at": "x"})
    for cycle in range(1, LIMITS["unreadable_cycles"] + 2):
        state, _ = _run(state, cycle, **facts)
    expect_equal(len(state["active_workers"]), 1)


def test_an_outage_stops_the_failure_count_and_removes_what_it_caused() -> None:
    events = [_failure(1, outcome="never_started"), _failure(2, outcome="never_started")]
    events.append(_failure(3, "a real error"))
    state, _ = _run(_state({"issue": 7}), events=events, workers=[_read(7)])
    state["quota_outage"] = {"at": "x"}
    state, _ = _run(state, 2, events=[_failure(n, outcome="never_started") for n in (4, 5, 6)])
    kept = [entry["outcome"] for entry in state["issue_bounds"]["7"]["failures"].values()]
    expect_equal(kept, ["failed"])


def test_a_pick_waits_for_the_end_of_an_outage() -> None:
    state, decision = _pick(_state(quota_outage={"at": "x"}), 1)
    expect_equal(decision["action"], "refuse")


def test_a_cycle_that_never_reads_its_workers_is_refused() -> None:
    with pytest.raises(guard.InputError, match="needs 'workers'"):
        _run(_state({"issue": 7}))
    state, _ = _run(_state({"issue": 7}), workers=[_read(7)])
    _run(state, 1)
    with pytest.raises(guard.InputError, match="needs 'workers'"):
        _run(state, 2)


def test_a_worker_that_the_runner_leaves_out_stops_the_cycle() -> None:
    with pytest.raises(guard.InputError, match="8"):
        _run(_state({"issue": 7}, {"issue": 8}), workers=[_read(7)])


# Workers that run and hand nothing off.


@pytest.mark.parametrize(("short", "active"), [(1, 1), (0, 0)])
def test_runs_with_no_new_work_reach_a_bound(short: int, active: int) -> None:
    runs = LIMITS["runs_without_handoff"] - short
    state, _ = _run(_state({"issue": 7}), workers=[_read(7, run_count=runs)])
    expect_equal(len(state["active_workers"]), active)
    expect_equal(_open(state), [] if active else ["no_handoff"])


def test_new_work_restarts_the_run_count() -> None:
    limit = LIMITS["runs_without_handoff"]
    state, _ = _run(_state({"issue": 7}), workers=[_read(7, run_count=limit - 1, progress="a")])
    state, _ = _run(state, 2, workers=[_read(7, run_count=2 * limit - 2, progress="a")])
    expect_equal(len(state["active_workers"]), 1)
    state, _ = _run(state, 3, workers=[_read(7, run_count=2 * limit - 1, progress="a")])
    expect_equal(_open(state), ["no_handoff"])


def test_a_push_seen_while_unreadable_does_not_count_the_old_runs() -> None:
    old = LIMITS["runs_without_handoff"] + 10
    state, _ = _run(_state({"issue": 7}), workers=[_read(7, run_count=old, progress="a")])
    silent = {"issue": 7, "readable": False, "progress": "b"}
    state, _ = _run(state, 2, workers=[silent])
    state, _ = _run(state, 3, workers=[_read(7, run_count=old + 1, progress="b")])
    expect_equal(len(state["active_workers"]), 1)
    expect_equal(state["active_workers"][0]["stillness"]["run"], old + 1)


def test_a_null_progress_is_never_new_work() -> None:
    state = _state({"issue": 7})
    for cycle in range(1, LIMITS["unreadable_cycles"] + 1):
        row = {"issue": 7, "readable": False, "progress": "a" if cycle % 2 else None}
        state, _ = _run(state, cycle, workers=[row])
    expect_equal(state["active_workers"], [])


def test_a_read_that_shows_no_open_pr_beats_the_saved_pr() -> None:
    _, result = _silent(_state({"issue": 7, "pr": 9}), LIMITS["unreadable_cycles"], open_pr=None)
    expect_equal(result["decisions"][0]["route"], "fresh_worker")


def test_one_hung_run_reaches_a_bound_unless_it_waits_for_the_train() -> None:
    limit = LIMITS["cycles_without_progress"]
    train = {"waiting": [{"issue": 8, "pr": 9}], "active": None}
    state = _state({"issue": 7}, {"issue": 8}, merge_train=train)
    for cycle in range(1, limit):
        state, _ = _run(state, cycle, workers=[_read(7), _read(8, progress="sha")])
    expect_equal(len(state["active_workers"]), 2)
    state, _ = _run(state, limit, workers=[_read(7), _read(8, progress="sha")])
    expect_equal([row["issue"] for row in state["active_workers"]], [8])


def test_the_worker_that_holds_the_train_keeps_its_slot() -> None:
    train = {"waiting": [], "active": {"issue": 7}}
    state = _state({"issue": 7}, merge_train=train)
    state, _ = _silent(state, LIMITS["unreadable_cycles"])
    expect_equal(len(state["active_workers"]), 1)
    expect_equal(_open(state), ["unknown"])


def test_a_stuck_worker_that_holds_the_train_reaches_june_and_keeps_its_slot() -> None:
    state = _state({"issue": 7}, merge_train={"waiting": [], "active": {"issue": 7}})
    runs = LIMITS["runs_without_handoff"]
    state, _ = _run(state, workers=[_read(7, run_count=runs - 1)])
    expect_equal(_open(state), [])
    state, _ = _run(state, 2, workers=[_read(7, run_count=runs)])
    expect_equal(len(state["active_workers"]), 1)
    expect_equal(_open(state), ["unknown"])


def test_an_abandon_keeps_the_slot_of_the_worker_that_holds_the_train() -> None:
    state = _state({"issue": 7}, merge_train={"waiting": [], "active": {"issue": 7}})
    end = {"kind": "ended", "issue": 7, "thread_id": "t", "outcome": "abandoned"}
    state, _ = _run(state, 2, events=[end], workers=[_read(7)])
    expect_equal(len(state["active_workers"]), 1)
    expect_equal(_open(state), ["unknown"])


def test_an_issue_that_holds_the_train_is_not_launched() -> None:
    state = _state(merge_train={"waiting": [], "active": {"issue": 7}})
    expect_equal(_pick(state, 1)[1]["action"], "refuse")


def test_a_stall_takes_the_worker_out_of_the_train_queue() -> None:
    train = {"waiting": [{"issue": 7}, {"issue": 8}], "active": None}
    event = {"kind": "ended", "issue": 7, "thread_id": "t", "outcome": "stalled"}
    state, _ = _run(_state({"issue": 7}, merge_train=train), events=[event], workers=[])
    expect_equal(state["merge_train"]["waiting"], [{"issue": 8}])


# Launches.


def test_a_launch_that_the_guard_did_not_allow_reaches_june_once() -> None:
    state, _ = _run(_state({"issue": 7}), workers=[_read(7)])
    expect_equal(_open(state), [])
    state["active_workers"].append({"issue": 8, "thread_id": "t8"})
    for cycle in (2, 3):
        state, _ = _run(state, cycle, workers=[_read(7), _read(8)])
    expect_equal([row["name"] for row in state["exceptions"]], ["unguarded_launch"])
    expect_equal(state["exceptions"][0]["pointer"], "t8")


def test_a_launch_that_the_guard_allowed_raises_nothing() -> None:
    state, _ = _pick(_state(), 1)
    state["pending_launch"] = {"issue": 7}
    state, _ = _run(state, 2)
    state["pending_launch"] = None
    state["active_workers"].append({"issue": 7})
    state, _ = _run(state, 3, workers=[_read(7)])
    expect_equal(state["exceptions"], [])


@pytest.mark.parametrize("where", ["active_workers", "pending_launch"])
def test_an_issue_with_an_owner_is_not_launched_again(where: str) -> None:
    row = {"issue": 7}
    state = _state(**{where: [row] if where == "active_workers" else row})
    expect_equal(_pick(state, 1)[1]["action"], "refuse")


def test_a_pick_needs_a_live_relay() -> None:
    _, result = _run(_state(), relay_ok=False, events=[{"kind": "pick", "issue": 9}])
    expect_equal(result["decisions"][-1]["action"], "refuse")


def test_a_refused_pick_allows_no_launch() -> None:
    state, _ = _pick_capped()
    state["active_workers"].append({"issue": 7})
    state, _ = _run(state, 2, workers=[_read(7)])
    expect_equal(_open(state), ["attempt_cap", "unguarded_launch"])


def test_one_launch_decision_covers_one_worker() -> None:
    state, _ = _pick(_state(), 1)
    state["active_workers"].append({"issue": 7})
    state, _ = _run(state, 2, workers=[_read(7)])
    end = {"kind": "ended", "issue": 7, "thread_id": "t", "outcome": "stalled"}
    state, _ = _run(state, 3, events=[end], workers=[])
    state["active_workers"].append({"issue": 7})
    state, _ = _run(state, 4, workers=[_read(7)])
    expect_equal(_open(state), ["unguarded_launch"])


def test_a_second_worker_for_one_issue_leaves_its_slot_and_reaches_june() -> None:
    state, _ = _run(_state({"issue": 7, "thread_id": "a"}), workers=[_read(7)])
    for rows in (["b", "a"], ["a", "b"]):
        both = copy.deepcopy(state)
        both["active_workers"] = [{"issue": 7, "thread_id": thread} for thread in rows]
        both, _ = _run(both, 2, workers=[_read(7)])
        expect_equal([row["thread_id"] for row in both["active_workers"]], ["a"])
        entry = both["finished"][0]
        expect_equal((entry["thread_id"], entry["reason"]), ("b", "unguarded_launch"))
        expect_equal(_open(both), ["unguarded_launch"])
        expect_equal(both["exceptions"][0]["pointer"], "b")
        expect_equal(both["issue_bounds"]["7"]["worker_attempts"], 1)
        again, _ = _run(both, 3, workers=[_read(7)])
        expect_equal(len(again["exceptions"]), 1)


def test_a_worker_that_the_runner_swapped_counts_and_reaches_june() -> None:
    state, _ = _run(_state({"issue": 7, "thread_id": "a"}), workers=[_read(7)])
    state["active_workers"] = [{"issue": 7, "thread_id": "b"}]
    state, _ = _run(state, 2, workers=[_read(7)])
    expect_equal(state["issue_bounds"]["7"]["worker_attempts"], 1)
    expect_equal(_open(state), ["unguarded_launch"])


def test_a_refusal_takes_back_a_launch_that_nobody_used() -> None:
    state, decision = _pick(_state(), 1)
    expect_equal(decision["action"], "launch")
    state, result = _run(state, 2, relay_ok=False, events=[{"kind": "pick", "issue": 7}])
    expect_equal(result["decisions"][-1]["action"], "refuse")
    state["active_workers"].append({"issue": 7, "thread_id": "t"})
    state, _ = _run(state, 3, workers=[_read(7)])
    expect("unguarded_launch" in _open(state), "the old launch decision still counts")


def test_an_end_that_the_runner_wrote_itself_still_counts() -> None:
    state = _state()
    for number in range(LIMITS["worker_attempts_per_issue"]):
        cycle = 3 * number + 1
        state, decision = _pick(state, cycle)
        expect_equal(decision["action"], "launch")
        state["active_workers"].append({"issue": 7})
        state, _ = _run(state, cycle + 1, workers=[_read(7)])
        state["finished"].append({"issue": 7, "outcome": "stalled"})
        state["active_workers"] = []
    expect_equal(_pick(state, 90)[1]["action"], "refuse")


# Abandoned issues.


@pytest.mark.parametrize(
    ("edited", "action"),
    [(None, "refuse"), ("2026-12-23T00:00:00Z", "refuse"), ("2026-12-25T00:00:00Z", "launch")],
)
@pytest.mark.parametrize("archived", [True, False])
def test_an_old_abandon_goes_to_june_until_the_body_changes(
    archived: bool, edited: str | None, action: str
) -> None:
    since = "2026-12-24T00:00:00Z"
    entry = {"issue": 7, "outcome": "abandoned", "abandoned_at": since}
    state = _state(finished=[] if archived else [entry])
    event = {"abandoned_at": since} if archived else {}
    state, decision = _pick(state, 1, body_edited_at=edited, **event)
    expect_equal(decision["action"], action)
    expect_equal(_open(state), ["abandoned"] if action == "refuse" else [])


def test_a_cleared_abandon_can_launch_and_a_body_edit_clears_it() -> None:
    event = {"kind": "ended", "issue": 7, "thread_id": "t", "outcome": "abandoned"}
    state, _ = _run(_state({"issue": 7}), events=[event], workers=[])
    old = (START + timedelta(minutes=1)).isoformat()
    expect_equal(_pick(state, 2, body_edited_at=old)[1]["action"], "refuse")
    new = (START + timedelta(hours=1)).isoformat()
    state, decision = _pick(state, 3, body_edited_at=new)
    expect_equal(decision["action"], "launch")
    expect_equal(state["exceptions"][0]["cleared"]["disposition"], "rewrite")
    expect_equal(_pick(state, 4, body_edited_at=new)[1]["action"], "launch")


def test_a_clear_does_not_cover_a_later_abandon() -> None:
    end = {"kind": "ended", "issue": 7, "outcome": "abandoned"}
    state, _ = _run(_state({"issue": 7}), events=[{**end, "thread_id": "t"}], workers=[])
    clear = {"kind": "clear", "id": state["exceptions"][0]["id"], "by": "june"}
    clear = {**clear, "disposition": "relaunch", "evidence": "link"}
    state, _ = _run(state, 2, events=[clear])
    state, decision = _pick(state, 3)
    expect_equal(decision["action"], "launch")
    state["active_workers"].append({"issue": 7, "thread_id": "t2"})
    state, _ = _run(state, 4, events=[{**end, "thread_id": "t2"}], workers=[])
    state, _ = _run(state, 5, events=[{"kind": "issue_closed", "issue": 7}])
    expect_equal(_open(state), [])
    state, decision = _pick(state, 6)
    expect_equal(decision["action"], "refuse")
    expect_equal(_open(state), ["abandoned"])


def test_an_edit_counts_from_the_abandon_and_not_from_the_guard() -> None:
    times = [(START + timedelta(minutes=m)).isoformat() for m in (10, 40)]
    end = {"kind": "ended", "issue": 7, "thread_id": "t", "outcome": "abandoned"}
    state, _ = _run(_state({"issue": 7}), 2, events=[{**end, "abandoned_at": times[0]}], workers=[])
    expect_equal(_pick(state, 3, body_edited_at=times[1])[1]["action"], "launch")


def test_a_closed_issue_keeps_the_launch_of_its_live_worker() -> None:
    state, _ = _run(_state({"issue": 7}), workers=[_read(7)])
    state, _ = _run(state, 2, events=[{"kind": "issue_closed", "issue": 7}], workers=[_read(7)])
    state, _ = _run(state, 3, workers=[_read(7)])
    expect_equal(_open(state), [])


def test_a_closed_issue_closes_its_exceptions() -> None:
    end = {"kind": "ended", "issue": 7, "thread_id": "t", "outcome": "abandoned"}
    state, _ = _run(_state({"issue": 7}), events=[end], workers=[])
    state, _ = _run(state, 2, events=[{"kind": "issue_closed", "issue": 7}])
    expect_equal(_open(state), [])


@pytest.mark.parametrize("way", ["edit", "close"])
def test_an_act_that_a_worker_can_do_never_restarts_the_budget(way: str) -> None:
    old = [{"issue": 7, "outcome": "stalled"}] * (LIMITS["worker_attempts_per_issue"] - 1)
    end = {"kind": "ended", "issue": 7, "thread_id": "t", "outcome": "abandoned"}
    state, _ = _run(_state({"issue": 7}, finished=old), events=[end], workers=[])
    edited = (START + timedelta(hours=2)).isoformat()
    if way == "close":
        state, _ = _run(state, 2, events=[{"kind": "issue_closed", "issue": 7}])
        expect_equal(_open(state), [])
    state, decision = _pick(state, 5, body_edited_at=edited)
    expect_equal(decision["action"], "refuse")
    expect_equal(_open(state), ["attempt_cap"])


# Failed cycles and reports.


def test_a_failed_cycle_is_reported_even_after_a_healthy_cycle() -> None:
    state, result = _run(_state(), relay_ok=False)
    expect_equal([row["name"] for row in result["reports"]], ["cycle_failed"])
    for cycle in (1, 2, 2):
        state, _ = _run(state, cycle)
        expect_equal(_open(state), ["cycle_failed"])
    state, result = _run(state, 3)
    expect_equal(_open(state), [])
    expect_equal(len(result["reports"]), 1)
    event = {"kind": "reported", "id": result["reports"][0]["id"], "at": "2026-12-29T01:35:00Z"}
    _, result = _run(state, 4, events=[event])
    expect_equal(result["reports"], [])


def _gh(cycle: int) -> dict:
    return {"kind": "cycle_failed", "source": "gh", "error": f"HTTP 502 kind {cycle}"}


def test_a_source_that_stays_broken_keeps_one_row() -> None:
    state = _state()
    for cycle in range(1, 6):
        state, _ = _run(state, cycle)
        state, _ = _run(state, cycle, events=[_gh(cycle)])
    expect_equal([row["seen"]["cycles"] for row in state["exceptions"]], [5])


def test_a_source_that_flaps_reopens_its_row_for_a_day() -> None:
    state = _state()
    for cycle in range(1, 31):
        state, _ = _run(state, cycle, events=[_gh(cycle)] if cycle % 3 == 0 else [])
    expect_equal(len(state["exceptions"]), 1)
    for cycle in (100, 101):
        state, _ = _run(state, cycle)
    state, _ = _run(state, 200, events=[_gh(200)])
    expect_equal(len(state["exceptions"]), 2)


def test_another_failed_source_does_not_close_an_open_row() -> None:
    state, _ = _run(_state(), 1, events=[_gh(1)])
    for cycle in (2, 3, 4):
        state, _ = _run(state, cycle, relay_ok=False)
    expect_equal(_open(state), ["cycle_failed", "cycle_failed"])


def test_two_exceptions_in_one_call_have_two_ids() -> None:
    kind = {"outcome": "launch_rejected"}
    events = [_failure(n, step=step, **kind) for step in "ab" for n in (ord(step), 1, 2)]
    events = [{**row, "id": f"r{n}"} for n, row in enumerate(events)]
    state, _ = _run(_state(), events=events)
    ids = [row["id"] for row in state["exceptions"]]
    expect_equal(len(set(ids)), 2)
    clear = {"kind": "clear", "by": "june", "disposition": "relaunch", "evidence": "link"}
    state, _ = _run(state, 2, events=[{**clear, "id": name} for name in ids])
    expect_equal(state["issue_bounds"]["7"]["failures"], {})
    expect_equal(_pick(state, 3)[1]["action"], "launch")


def test_a_message_about_an_expired_exception_does_not_stop_the_cycle() -> None:
    clear = {"kind": "clear", "by": "june", "disposition": "close", "evidence": "link"}
    events = [{**clear, "id": "gone"}, {"kind": "reported", "id": "gone"}]
    _, result = _run(_state(), events=events)
    expect_equal([row["action"] for row in result["decisions"]], ["no such exception"] * 2)


def test_an_open_exception_is_reported_each_day_and_a_closed_one_expires() -> None:
    state, result = _pick_capped()
    event = {"kind": "reported", "id": state["exceptions"][0]["id"]}
    state, result = _run(state, 2, events=[event])
    expect_equal(result["reports"], [])
    expect_equal(_run(state, 49)[1]["reports"], [])
    expect_equal(len(_run(state, 50)[1]["reports"]), 1)
    state, _ = _run(state, 51, events=[{"kind": "issue_closed", "issue": 7}])
    days = LIMITS["closed_exception_days"] * 48
    expect_equal(len(_run(state, 50 + days)[0]["exceptions"]), 1)
    expect_equal(_run(state, 51 + days)[0]["exceptions"], [])


def _pick_capped() -> tuple[dict, dict]:
    old = [{"issue": 7, "outcome": "stalled"}] * LIMITS["worker_attempts_per_issue"]
    return _run(_state(finished=old), events=[{"kind": "pick", "issue": 7}])


# Input that breaks the contract.

STALLED = {"kind": "ended", "issue": 7, "thread_id": "t", "outcome": "stalled"}


def test_a_null_field_of_an_end_is_a_field_that_is_not_there() -> None:
    event = {**STALLED, "outcome": "abandoned", "abandoned_at": None, "evidence": None}
    state, _ = _run(_state({"issue": 7}), events=[event], workers=[])
    entry = state["finished"][0]
    expect_equal((entry["abandoned_at"], entry["evidence"]), (entry["finished_at"], []))


def test_a_state_with_no_workers_field_is_refused() -> None:
    state = _state()
    del state["active_workers"]
    with pytest.raises(guard.InputError, match="active_workers"):
        _run(state)


def test_the_example_facts_in_the_dispatcher_run() -> None:
    text = guard.DEFAULT_ROUTES.with_name("dispatcher.md").read_text(encoding="utf-8")
    examples = re.findall(r"^```json\n(.*?)^```", text, re.MULTILINE | re.DOTALL)
    facts = next(json.loads(block) for block in examples if '"relay_ok"' in block)
    thread = facts["events"][0]["thread_id"]
    state = _state({"issue": facts["events"][0]["issue"], "thread_id": thread})
    applied = guard.Guard(state, facts, copy.deepcopy(CONFIG))
    applied.run()
    expect_equal(applied.state["active_workers"], [])


@pytest.mark.parametrize(
    "facts",
    [
        {"now": "soon"},
        {"now": None},
        {"cycle": ""},
        {"relay_ok": None},
        {"workers": {}},
        {"workers": [{"issue": "7"}]},
        {"workers": [_read(7, run_count=None)]},
        {"workers": [_read(7, run_count=True)]},
        {"events": ["x"]},
        {"events": [{"kind": "snooze"}]},
        {"events": [{"kind": "ended", "issue": 0}]},
        {"events": [{**STALLED, "log": "x"}]},
        {"events": [{**STALLED, "finished_at": "soon"}]},
        {"events": [{**STALLED, "abandoned_at": 5}]},
        {"events": [{"kind": "failure", "issue": 7, "id": "r", "error": " "}]},
        {"events": [{"kind": "cycle_failed", "source": "Raw Text!", "error": "x"}]},
        {"events": [{"kind": "ended", "issue": 7, "outcome": "stalled"}]},
    ],
)
def test_facts_that_break_the_contract_are_refused(facts: dict) -> None:
    with pytest.raises(guard.InputError):
        _run(_state({"issue": 7}), **facts)


@pytest.mark.parametrize(
    "fields",
    [
        {"schema": "other/v1"},
        {"active_workers": [{"number": 7}]},
        {"finished": {}},
        {"issue_bounds": []},
        {"pending_launch": "x"},
        {"pending_launch": {"thread": "x"}},
        {"exceptions": [{"id": "x"}]},
        {"issue_bounds": {"7": {}}},
        {"issue_bounds": {"7": {"worker_attempts": 1, "failures": {"a": ["r"]}}}},
        {"merge_train": [1]},
        {"merge_train": {"active": "x"}},
        {"merge_train": {"waiting": ["x"]}},
    ],
)
def test_a_state_that_breaks_the_contract_is_refused(fields: dict) -> None:
    with pytest.raises(guard.InputError):
        _run({**_state(), **fields})


# The command line.


def _files(tmp_path: Path, state: object, facts: object) -> list[str]:
    for name, value in (("state", state), ("facts", facts)):
        text = value if isinstance(value, str) else json.dumps(value)
        (tmp_path / f"{name}.json").write_text(text, encoding="utf-8")
    pairs = (("--state", "state"), ("--facts", "facts"), ("--out", "out"))
    return [part for flag, name in pairs for part in (flag, str(tmp_path / f"{name}.json"))]


FACTS = {"now": "2026-12-29T00:00:00Z", "cycle": "c1", "relay_ok": True}


def test_the_file_runs_alone_and_writes_the_next_state(tmp_path: Path) -> None:
    command = [sys.executable, "-I", str(ROOT / "scripts/factory/dispatch_guard.py")]
    done = subprocess.run(
        [*command, *_files(tmp_path, _state(), FACTS)],
        capture_output=True,
        check=False,
        cwd=tmp_path,
        encoding="utf-8",
        errors="replace",
        timeout=60,
    )
    expect_equal((done.returncode, done.stderr), (guard.EXIT_OK, ""))
    expect_equal(json.loads(done.stdout), {"decisions": [], "reports": []})
    written = json.loads((tmp_path / "out.json").read_text(encoding="utf-8"))
    expect_equal((written["issue_bounds"], written["exceptions"]), ({}, []))
    expect_equal(
        sorted(path.name for path in tmp_path.iterdir()),
        sorted(["state.json", "facts.json", "out.json"]),
    )


@pytest.mark.parametrize("state", ["{", "[]", {"schema": "other"}])
def test_bad_input_exits_2_and_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], state: object
) -> None:
    expect_equal(guard.main(_files(tmp_path, state, FACTS)), guard.EXIT_CONFIG)
    expect("dispatch_guard:" in capsys.readouterr().err, "the error is silent")
    expect(not (tmp_path / "out.json").exists(), "a refused run wrote a state")


def test_a_file_that_is_not_utf8_exits_2(tmp_path: Path) -> None:
    arguments = _files(tmp_path, _state(), FACTS)
    (tmp_path / "state.json").write_bytes(b"\xff{}")
    expect_equal(guard.main(arguments), guard.EXIT_CONFIG)


@pytest.mark.parametrize("flag", ["--state", "--out"])
def test_a_path_that_does_not_work_exits_3(tmp_path: Path, flag: str) -> None:
    arguments = _files(tmp_path, _state(), FACTS)
    arguments[arguments.index(flag) + 1] = str(tmp_path / "missing" / "x.json")
    expect_equal(guard.main(arguments), guard.EXIT_IO)


# The prose that runs the program.


def _flat(name: str) -> str:
    return " ".join((ROOT / ".project-toolkit/factory" / name).read_text(encoding="utf-8").split())


@pytest.mark.parametrize(
    ("name", "phrases"),
    [
        (
            "dispatcher/dispatcher.md",
            (
                "Then run the [dispatch guard](#dispatch-guard) on what you read",
                "Launch an issue only on the decision `launch`",
                "An abandoned issue is not a skip",
                "No failed cycle ends silently.",
                "launch and nudge nothing in this cycle, and report a failed cycle to June",
                "that count does not restart",
            ),
        ),
        (
            "dispatcher/README.md",
            (
                "Never drop `issue_bounds` or an open exception to save space.",
                "Import `issue_bounds`, `exceptions` and `guard_cycles` unchanged",
                "Never add it as an empty object by hand.",
            ),
        ),
        ("protocol.md", ("June owns every open exception.", *guard.DISPOSITIONS)),
    ],
)
def test_the_factory_files_run_the_guard(name: str, phrases: tuple[str, ...]) -> None:
    text = _flat(name)
    for phrase in phrases:
        expect(phrase in text, f"{name} lost {phrase!r}")


def test_the_dispatcher_names_every_event_and_reported_outcome() -> None:
    text = _flat("dispatcher/dispatcher.md")
    for word in (*guard.EVENT_ORDER, *guard.FAILED, *LIMITS):
        if word not in {"report_hours", "closed_exception_days"}:
            expect(f"`{word}`" in text, f"dispatcher.md does not name {word}")
