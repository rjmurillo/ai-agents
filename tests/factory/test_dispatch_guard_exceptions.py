"""Check abandoned issues, failed cycles, reports, and refused input in the dispatch guard.

Issues #8609 and #8610. The dispatcher is prose that a model follows, so these tests hold
the caps, the counts, and the routes in the program that writes the next state.
"""

from __future__ import annotations

import copy
import json
import re
import sys
from datetime import timedelta
from typing import TYPE_CHECKING

import pytest

from scripts.factory import dispatch_guard as guard
from scripts.factory import dispatch_rules as rules
from tests.factory.dispatch_guard_helpers import (
    CONFIG,
    LIMITS,
    ROOT,
    START,
    failure,
    new_state,
    open_names,
    pick,
    pick_capped,
    run_cycle,
    worker_read,
)
from tests.lib.expectations import expect, expect_equal
from tests.run_tool_support import run_tool

if TYPE_CHECKING:
    from pathlib import Path

    from tests.factory.dispatch_guard_helpers import Value

# Abandoned issues.


@pytest.mark.parametrize(
    ("edited", "action"),
    [(None, "refuse"), ("2026-12-23T00:00:00Z", "refuse"), ("2026-12-25T00:00:00Z", "launch")],
)
@pytest.mark.parametrize("archived", [True, False])
def test_an_old_abandon_goes_to_june_until_the_body_changes(
    *, archived: bool, edited: str | None, action: str
) -> None:
    since = "2026-12-24T00:00:00Z"
    entry = {"issue": 7, "outcome": "abandoned", "abandoned_at": since}
    state = new_state(finished=[] if archived else [entry])
    given = since if archived else None
    state, decision = pick(state, 1, body_edited_at=edited, abandoned_at=given)
    expect_equal(decision["action"], action)
    expect_equal(open_names(state), ["abandoned"] if action == "refuse" else [])


def test_a_cleared_abandon_can_launch_and_a_body_edit_clears_it() -> None:
    event = {"kind": "ended", "issue": 7, "thread_id": "t", "outcome": "abandoned"}
    state, _ = run_cycle(new_state({"issue": 7}), events=[event], workers=[])
    old = (START + timedelta(minutes=1)).isoformat()
    expect_equal(pick(state, 2, body_edited_at=old)[1]["action"], "refuse")
    new = (START + timedelta(hours=1)).isoformat()
    state, decision = pick(state, 3, body_edited_at=new)
    expect_equal(decision["action"], "launch")
    [row] = state["exceptions"]
    expect_equal(row["cleared"]["disposition"], "rewrite")
    expect_equal(pick(state, 4, body_edited_at=new)[1]["action"], "launch")


def test_a_clear_does_not_cover_a_later_abandon() -> None:
    end = {"kind": "ended", "issue": 7, "outcome": "abandoned"}
    state, _ = run_cycle(new_state({"issue": 7}), events=[{**end, "thread_id": "t"}], workers=[])
    clear = {"kind": "clear", "id": state["exceptions"][0]["id"], "by": "june"}
    clear = {**clear, "disposition": "relaunch", "evidence": "link"}
    state, _ = run_cycle(state, 2, events=[clear])
    state, decision = pick(state, 3)
    expect_equal(decision["action"], "launch")
    state["active_workers"].append({"issue": 7, "thread_id": "t2"})
    state, _ = run_cycle(state, 4, events=[{**end, "thread_id": "t2"}], workers=[])
    state, _ = run_cycle(state, 5, events=[{"kind": "issue_closed", "issue": 7}])
    expect_equal(open_names(state), [])
    state, decision = pick(state, 6)
    expect_equal(decision["action"], "refuse")
    expect_equal(open_names(state), ["abandoned"])


def test_an_edit_counts_from_the_abandon_and_not_from_the_guard() -> None:
    times = [(START + timedelta(minutes=m)).isoformat() for m in (10, 40)]
    end = {"kind": "ended", "issue": 7, "thread_id": "t", "outcome": "abandoned"}
    state, _ = run_cycle(
        new_state({"issue": 7}), 2, events=[{**end, "abandoned_at": times[0]}], workers=[]
    )
    expect_equal(pick(state, 3, body_edited_at=times[1])[1]["action"], "launch")


def test_a_closed_issue_keeps_the_launch_of_its_live_worker() -> None:
    state, _ = run_cycle(new_state({"issue": 7}), workers=[worker_read(7)])
    state, _ = run_cycle(
        state, 2, events=[{"kind": "issue_closed", "issue": 7}], workers=[worker_read(7)]
    )
    state, _ = run_cycle(state, 3, workers=[worker_read(7)])
    expect_equal(open_names(state), [])


def test_a_closed_issue_closes_its_exceptions() -> None:
    end = {"kind": "ended", "issue": 7, "thread_id": "t", "outcome": "abandoned"}
    state, _ = run_cycle(new_state({"issue": 7}), events=[end], workers=[])
    state, _ = run_cycle(state, 2, events=[{"kind": "issue_closed", "issue": 7}])
    expect_equal(open_names(state), [])


@pytest.mark.parametrize("way", ["edit", "close"])
def test_an_act_that_a_worker_can_do_never_restarts_the_budget(way: str) -> None:
    old = [{"issue": 7, "outcome": "stalled"}] * (LIMITS["worker_attempts_per_issue"] - 1)
    end = {"kind": "ended", "issue": 7, "thread_id": "t", "outcome": "abandoned"}
    state, _ = run_cycle(new_state({"issue": 7}, finished=old), events=[end], workers=[])
    edited = (START + timedelta(hours=2)).isoformat()
    if way == "close":
        state, _ = run_cycle(state, 2, events=[{"kind": "issue_closed", "issue": 7}])
        expect_equal(open_names(state), [])
    state, decision = pick(state, 5, body_edited_at=edited)
    expect_equal(decision["action"], "refuse")
    expect_equal(open_names(state), ["attempt_cap"])


# Failed cycles and reports.


def test_a_failed_cycle_is_reported_even_after_a_healthy_cycle() -> None:
    state, result = run_cycle(new_state(), relay_ok=False)
    expect_equal([row["name"] for row in result["reports"]], ["cycle_failed"])
    for cycle in (1, 2, 2):
        state, _ = run_cycle(state, cycle)
        expect_equal(open_names(state), ["cycle_failed"])
    state, result = run_cycle(state, 3)
    expect_equal(open_names(state), [])
    expect_equal(len(result["reports"]), 1)
    event = {"kind": "reported", "id": result["reports"][0]["id"], "at": "2026-12-29T01:35:00Z"}
    _, result = run_cycle(state, 4, events=[event])
    expect_equal(result["reports"], [])


def _gh(cycle: int) -> dict:
    return {"kind": "cycle_failed", "source": "gh", "error": f"HTTP 502 kind {cycle}"}


def test_a_source_that_stays_broken_keeps_one_row() -> None:
    state = new_state()
    for cycle in range(1, 6):
        state, _ = run_cycle(state, cycle)
        state, _ = run_cycle(state, cycle, events=[_gh(cycle)])
    expect_equal([row["seen"]["cycles"] for row in state["exceptions"]], [5])


def test_a_source_that_flaps_reopens_its_row_for_a_day() -> None:
    state = new_state()
    for cycle in range(1, 31):
        state, _ = run_cycle(state, cycle, events=[_gh(cycle)] if cycle % 3 == 0 else [])
    expect_equal(len(state["exceptions"]), 1)
    for cycle in (100, 101):
        state, _ = run_cycle(state, cycle)
    state, _ = run_cycle(state, 200, events=[_gh(200)])
    expect_equal(len(state["exceptions"]), 2)


def test_another_failed_source_does_not_close_an_open_row() -> None:
    state, _ = run_cycle(new_state(), 1, events=[_gh(1)])
    for cycle in (2, 3, 4):
        state, _ = run_cycle(state, cycle, relay_ok=False)
    expect_equal(open_names(state), ["cycle_failed", "cycle_failed"])


def test_two_exceptions_in_one_call_have_two_ids() -> None:
    kind = {"outcome": "launch_rejected"}
    events = [failure(n, step=step, **kind) for step in "ab" for n in (ord(step), 1, 2)]
    events = [{**row, "id": f"r{n}"} for n, row in enumerate(events)]
    state, _ = run_cycle(new_state(), events=events)
    ids = [row["id"] for row in state["exceptions"]]
    expect_equal(len(set(ids)), 2)
    clear = {"kind": "clear", "by": "june", "disposition": "relaunch", "evidence": "link"}
    state, _ = run_cycle(state, 2, events=[{**clear, "id": name} for name in ids])
    expect_equal(state["issue_bounds"]["7"]["failures"], {})
    expect_equal(pick(state, 3)[1]["action"], "launch")


def test_a_message_about_an_expired_exception_does_not_stop_the_cycle() -> None:
    clear = {"kind": "clear", "by": "june", "disposition": "close", "evidence": "link"}
    events = [{**clear, "id": "gone"}, {"kind": "reported", "id": "gone"}]
    _, result = run_cycle(new_state(), events=events)
    expect_equal([row["action"] for row in result["decisions"]], ["no such exception"] * 2)


def test_an_open_exception_is_reported_each_day_and_a_closed_one_expires() -> None:
    state, result = pick_capped()
    event = {"kind": "reported", "id": state["exceptions"][0]["id"]}
    state, result = run_cycle(state, 2, events=[event])
    expect_equal(result["reports"], [])
    expect_equal(run_cycle(state, 49)[1]["reports"], [])
    expect_equal(len(run_cycle(state, 50)[1]["reports"]), 1)
    state, _ = run_cycle(state, 51, events=[{"kind": "issue_closed", "issue": 7}])
    days = LIMITS["closed_exception_days"] * 48
    expect_equal(len(run_cycle(state, 50 + days)[0]["exceptions"]), 1)
    expect_equal(run_cycle(state, 51 + days)[0]["exceptions"], [])


# Input that breaks the contract.

STALLED = {"kind": "ended", "issue": 7, "thread_id": "t", "outcome": "stalled"}


def test_a_null_field_of_an_end_is_a_field_that_is_not_there() -> None:
    event = {**STALLED, "outcome": "abandoned", "abandoned_at": None, "evidence": None}
    state, _ = run_cycle(new_state({"issue": 7}), events=[event], workers=[])
    entry = state["finished"][0]
    expect_equal((entry["abandoned_at"], entry["evidence"]), (entry["finished_at"], []))


@pytest.mark.parametrize("name", ["active_workers", "finished"])
def test_a_state_that_lost_a_list_is_refused(name: str) -> None:
    state = new_state()
    del state[name]
    with pytest.raises(rules.InputError, match=name):
        run_cycle(state)


@pytest.mark.parametrize("bad", [{"pr": "https://github.com/a/b/pull/9"}, {"head": "c0ffee1"}])
def test_an_end_with_a_bad_pr_or_head_is_refused(bad: dict) -> None:
    [name] = bad
    with pytest.raises(rules.InputError, match=name):
        run_cycle(new_state({"issue": 7, "thread_id": "t"}), events=[{**STALLED, **bad}])


def test_the_example_facts_in_the_guard_reference_run() -> None:
    text = guard.DEFAULT_ROUTES.with_name("dispatch-guard.md").read_text(encoding="utf-8")
    examples = re.findall(r"^```json\n(.*?)^```", text, re.MULTILINE | re.DOTALL)
    facts = next(json.loads(block) for block in examples if '"relay_ok"' in block)
    thread = facts["events"][0]["thread_id"]
    state = new_state({"issue": facts["events"][0]["issue"], "thread_id": thread})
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
        {"workers": [worker_read(7, run_count=None)]},
        {"workers": [worker_read(7, run_count=True)]},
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
    with pytest.raises(rules.InputError):
        run_cycle(new_state({"issue": 7}), **facts)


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
    with pytest.raises(rules.InputError):
        run_cycle({**new_state(), **fields})


# The command line.


def _files(tmp_path: Path, state: Value, facts: dict) -> list[str]:
    for name, value in (("state", state), ("facts", facts)):
        text = value if isinstance(value, str) else json.dumps(value)
        (tmp_path / f"{name}.json").write_text(text, encoding="utf-8")
    pairs = (("--state", "state"), ("--facts", "facts"), ("--out", "out"))
    return [part for flag, name in pairs for part in (flag, str(tmp_path / f"{name}.json"))]


FACTS = {"now": "2026-12-29T00:00:00Z", "cycle": "c1", "relay_ok": True}


def test_the_file_runs_alone_and_writes_the_next_state(tmp_path: Path) -> None:
    command = [sys.executable, "-I", str(ROOT / "scripts/factory/dispatch_guard.py")]
    done = run_tool(*command, *_files(tmp_path, new_state(), FACTS), cwd=tmp_path)
    expect_equal((done.returncode, done.stderr), (guard.EXIT_OK, ""))
    expect_equal(json.loads(done.stdout), {"decisions": [], "reports": []})
    written = json.loads((tmp_path / "out.json").read_text(encoding="utf-8"))
    expect_equal((written["issue_bounds"], written["exceptions"]), ({}, []))
    expect_equal(
        sorted(path.name for path in tmp_path.iterdir()),
        sorted(["state.json", "facts.json", "out.json"]),
    )


def test_the_documented_facts_run(tmp_path: Path) -> None:
    text = (ROOT / ".project-toolkit/factory/dispatcher/dispatch-guard.md").read_text("utf-8")
    facts = json.loads(re.findall(r"```json\n(.*?)```", text, re.DOTALL)[0])
    worker = {"issue": facts["workers"][0]["issue"], "thread_id": "<thread ID>"}
    expect_equal(guard.main(_files(tmp_path, new_state(worker), facts)), guard.EXIT_OK)
    written = json.loads((tmp_path / "out.json").read_text(encoding="utf-8"))
    expect_equal((written["active_workers"], len(written["finished"])), ([], 1))


@pytest.mark.parametrize("mode", ["live", "observe-only"])
def test_a_live_state_holds_no_error_text(mode: str) -> None:
    rows = [{"source": "gh", "error": "secret a"}, {"at": "now", "note": "secret b"}, "secret c"]
    rows += [{"signature": "secret-d"}, {"signature": None, "error_class": {"text": "secret e"}}]
    rows += [{"at": "2026-12-29T18:00:00Z", "count": 3, "routes": ["gh", "t3"], "step": "launch"}]
    state, _ = run_cycle(new_state(mode=mode, failures=copy.deepcopy(rows)), history=[])
    if mode != "live":
        expect_equal(state["failures"], rows)
        return
    expect("secret" not in json.dumps(state), "the public record holds error text")
    expect_equal(state["failures"][0], {"source": "gh", "signature": rules.signature("secret a")})
    expect(all("signature" in row for row in state["failures"][:5]), "a row lost its error")
    expect_equal(state["failures"][5], rows[5])
    again, _ = run_cycle(state, 2)
    expect_equal(again["failures"], state["failures"])
    with pytest.raises(rules.InputError, match="failures"):
        run_cycle(new_state(mode=mode, failures="secret"), history=[])


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("error_class", "PermissionError:/home/example/private-report"),
        ("error_class", "hunter"),
        ("source", "home/example/private-report"),
        ("step", "Zm9vYmFyYmF6cXV4"),
        ("call", "3f9a1c0de77b42aa9d10"),
        ("at", "2026-12-29T18:00:00Z private"),
        ("count", "private"),
        ("routes", ["t3", "private text"]),
    ],
)
def test_a_live_failure_keeps_only_known_shapes(key: str, value: Value) -> None:
    good = {"source": "gh", "error_class": "timeout", "call": "t3_thread_list", "count": 3}
    state, _ = run_cycle(new_state(mode="live", failures=[{**good, key: value}]), history=[])
    kept = {name: good[name] for name in good if name != key}
    expect_equal(state["failures"], [{**kept, "signature": rules.signature(str(value))}])


def test_the_first_run_on_a_live_state_needs_the_archive() -> None:
    with pytest.raises(rules.InputError, match="history"):
        run_cycle(new_state(mode="live"))
    with pytest.raises(rules.InputError, match="history"):
        run_cycle(new_state(mode="live"), history=None)
    state, _ = run_cycle(new_state(mode="live"), history=[])
    run_cycle(state, 2)


def test_a_closed_issue_does_not_reset_the_count_of_its_lost_launch() -> None:
    state, _ = pick(new_state(), 1)
    state["pending_launch"] = {"issue": 7, "clientRequestId": "r", "launch_cycle": 1}
    closed = {"kind": "issue_closed", "issue": 7}
    for cycle in (2, 3, 4):
        lost = failure("r", outcome="launch_unresolved")
        state, result = run_cycle(state, cycle, events=[closed, lost], workers=[])
    # The issue is closed, so its exception closes too, but June still hears of it.
    expect_equal([row["name"] for row in result["reports"]], ["repeat_failure"])
    expect_equal((open_names(state), state["pending_launch"]), ([], None))


def test_an_issue_that_closes_loses_its_failures_and_keeps_its_attempts() -> None:
    state, _ = run_cycle(new_state({"issue": 7}), events=[failure(1)], workers=[worker_read(7)])
    closed = {"kind": "issue_closed", "issue": 7}
    live, _ = run_cycle(state, 2, events=[closed], workers=[worker_read(7)])
    expect_equal(len(live["issue_bounds"]["7"]["failures"]), 1)
    end = {"kind": "ended", "issue": 7, "outcome": "abandoned", "thread_id": "t"}
    state, _ = run_cycle(state, 2, events=[end, closed], workers=[worker_read(7)])
    expect_equal(state["issue_bounds"]["7"], {"worker_attempts": 1, "failures": {}})
    expect_equal(open_names(state), [])


def test_a_cycle_that_fails_before_the_worker_read_still_reaches_june() -> None:
    lost = {"kind": "cycle_failed", "source": "gh", "error": "HTTP 502"}
    state, result = run_cycle(new_state({"issue": 7}), events=[lost])
    expect_equal([row["step"] for row in state["exceptions"]], ["cycle:gh"])
    expect_equal(len(result["reports"]), 1)
    told = {"kind": "reported", "id": result["reports"][0]["id"]}
    _, result = run_cycle(state, events=[told])
    expect_equal(result["reports"], [])
    with pytest.raises(rules.InputError, match="workers"):
        run_cycle(state, 2, events=[told])
    with pytest.raises(rules.InputError, match="workers"):
        run_cycle(new_state({"issue": 7}), events=[lost, {"kind": "pick", "issue": 8}])


@pytest.mark.parametrize("state", ["{", "[]", {"schema": "other"}])
def test_bad_input_exits_2_and_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], state: Value
) -> None:
    expect_equal(guard.main(_files(tmp_path, state, FACTS)), guard.EXIT_CONFIG)
    expect("dispatch_guard:" in capsys.readouterr().err, "the error is silent")
    expect(not (tmp_path / "out.json").exists(), "a refused run wrote a state")


def test_a_file_that_is_not_utf8_exits_2(tmp_path: Path) -> None:
    arguments = _files(tmp_path, new_state(), FACTS)
    (tmp_path / "state.json").write_bytes(b"\xff{}")
    expect_equal(guard.main(arguments), guard.EXIT_CONFIG)


@pytest.mark.parametrize("flag", ["--state", "--out"])
def test_a_path_that_does_not_work_exits_3(tmp_path: Path, flag: str) -> None:
    arguments = _files(tmp_path, new_state(), FACTS)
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
                "Read the [guard reference](dispatch-guard.md) each cycle before the first call",
            ),
        ),
        ("dispatcher/dispatch-guard.md", ("Never add it as an empty object by hand.",)),
        (
            "dispatcher/README.md",
            (
                "Never drop `issue_bounds` or an open exception to save space.",
                "Import `issue_bounds`, `exceptions` and `guard_cycles` unchanged",
            ),
        ),
        ("protocol.md", ("June owns every open exception.", *rules.DISPOSITIONS)),
    ],
)
def test_the_factory_files_run_the_guard(name: str, phrases: tuple[str, ...]) -> None:
    text = _flat(name)
    for phrase in phrases:
        expect(phrase in text, f"{name} lost {phrase!r}")


def test_the_guard_reference_names_every_event_and_reported_outcome() -> None:
    text = _flat("dispatcher/dispatch-guard.md")
    for word in (*guard.EVENT_ORDER, *rules.FAILED, *LIMITS):
        if word not in {"report_hours", "closed_exception_days"}:
            expect(f"`{word}`" in text, f"dispatch-guard.md does not name {word}")
