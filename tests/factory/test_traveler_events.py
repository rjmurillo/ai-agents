"""Tests for the traveler events: their source, their trust rules and their join."""

from __future__ import annotations

import json

import pytest

from scripts.factory import traveler_events as te
from scripts.factory import traveler_state as ts
from scripts.factory.loop_core import LoopError
from tests.factory.dispatcher_state_helpers import record_example
from tests.factory.traveler_helpers import (
    CHANGE,
    HEAD,
    LATER,
    MERGED,
    NOW,
    PR,
    RUN,
    THREAD,
    VERDICT,
    WORKER,
    A,
    B,
    comment,
    event,
    first_time,
    ids,
    project,
)
from tests.lib.expectations import expect, expect_equal

# The poisoned record holds more bad values than this.
MANY = 9
GITHUB_LIMIT = 65_536

LAUNCH = f"mcp:launch:{'0a' * 32}"

# --- events from state ------------------------------------------------------


def test_a_merged_entry_gives_the_whole_evidence_list() -> None:
    events, warnings, _ = project({"finished": [MERGED], "config_changes": [CHANGE]}, NOW)
    expect_equal(warnings, [])
    expect_equal(list(events), [7])
    expect_equal(
        ids(te.fold([comment(te.render(events[7], 7))]).events),
        [
            f"dispatch:{THREAD}",
            f"run_start:{RUN}",
            "config_change:9",
            "pr:1250",
            f"verdict:critic:{HEAD}:{PR}#pullrequestreview-1",
            "merge:1250",
            f"outcome:{THREAD}:merged:2026-12-29T09:30:00Z",
        ],
    )
    by_kind = {row["kind"]: row for row in events[7]}
    expect_equal(by_kind["dispatch"]["at"], "2026-12-28T08:00:00Z")
    expect_equal(by_kind["dispatch"]["config_version"], A)
    expect_equal(by_kind["verdict"]["lane"], "critic")
    expect_equal(by_kind["outcome"]["pointer"], PR)
    expect_equal(by_kind["merge"]["head"], HEAD)
    expect_equal(te.find_gaps(events[7]), [])


@pytest.mark.parametrize("outcome", ["abandoned", "stalled"])
def test_an_unmerged_entry_has_no_merge(outcome: str) -> None:
    events = project({"finished": [{**MERGED, "outcome": outcome}]}, NOW).events[7]
    expect("merge" not in {row["kind"] for row in events}, repr({row["kind"] for row in events}))
    expect_equal(events[-1]["result"], outcome)


def test_an_old_entry_with_few_fields_is_recorded_with_gaps() -> None:
    entry = {"issue": 7, "outcome": "merged", "finished_at": NOW, "attempts": None}
    events, warnings, _ = project({"finished": [entry]}, NOW)
    expect_equal(ids(events[7]), [f"outcome:merged:{NOW}"])
    expect_equal(warnings, [])
    expect_equal(
        te.find_gaps(events[7]),
        [
            "no dispatch: the record starts late",
            "merged with no pr event",
            "merged with no merge event",
        ],
    )


def test_each_run_keeps_the_lane_that_it_started_on() -> None:
    nudges = [{"run": f"{RUN}{n}", "kind": "nudge"} for n in (1, 2)]
    nudges[1]["lane"] = "worker_fallback"
    worker = {**WORKER, "pr": 1, "attempts": [*WORKER["attempts"], *nudges]}
    events = project({"active_workers": [worker]}, NOW).events[7]
    lanes = [(row["kind"], row["lane"]) for row in events]
    expect_equal(
        lanes,
        [
            ("dispatch", "worker"),
            ("run_start", "worker"),
            ("run_start", "worker"),
            ("run_start", "worker_fallback"),
            ("pr", "worker_fallback"),
        ],
    )


@pytest.mark.parametrize("field", ["lane", "result", "detail", "key"])
def test_a_token_with_the_shape_of_a_word_is_refused(field: str) -> None:
    token = "ghp_" + "a1b2" * 9
    values = {"key": f"critic:{HEAD}:{PR}", "lane": "critic", field: token}
    with pytest.raises(LoopError, match="not a public value") as caught:
        te.make_event("verdict", values.pop("key"), values.pop("lane"), NOW, **values)
    expect(token not in str(caught.value), "the error shows the refused value")


def test_exceptions_give_an_entry_and_an_exit() -> None:
    row = {
        "id": "stalled:7:2026-12-29T18:00:00Z:1",
        "issue": 7,
        "name": "stalled",
        "entered_at": NOW,
    }
    rows = [{**row, "exited_at": None, "pointer": THREAD}, {**row, "issue": None}]
    expect_equal(
        ids(project({"exceptions": rows}, NOW).events[7]),
        ["exception_enter:stalled:7:2026-12-29T18:00:00Z:1"],
    )
    rows[0]["exited_at"] = LATER
    expect_equal(
        ids(project({"exceptions": rows}, NOW).events[7]),
        [
            "exception_enter:stalled:7:2026-12-29T18:00:00Z:1",
            "exception_exit:stalled:7:2026-12-29T18:00:00Z:1",
        ],
    )


def test_an_empty_or_odd_state_gives_no_events() -> None:
    expect_equal(project(record_example(), NOW), ts.Projection({}, []))
    odd = {"finished": {}, "active_workers": ["x"], "config_changes": [{"cycle": "1"}]}
    expect_equal(project(odd, NOW), ts.Projection({}, []))
    events, warnings, _ = project({"active_workers": [{**WORKER, "issue": "7"}]}, NOW)
    expect_equal(events, {})
    expect("names no issue number" in warnings[0], repr(warnings[0]))


def test_a_poisoned_state_leaks_nothing() -> None:
    """The comments are public, and the state holds private launch text."""
    token = "ghp_" + "a1B2" * 9
    bad = f"/home/someone/x {token}"
    worker = {
        **WORKER,
        "launched_at": bad,
        "config_version": bad,
        "note": bad,
        "quota_route": bad,
        "fallback_route": bad,
        "attempts": [{"run": bad, "kind": bad}, {"run": RUN, "kind": bad, "at": bad}],
        "verdicts": [
            {"pointer": bad, "head": bad, "result": bad, "by": bad, "at": bad},
            {**VERDICT, "result": bad, "by": "critic"},
            {**VERDICT, "pointer": f"https://example.com/{token}", "by": "critic"},
        ],
    }
    state = {
        "active_workers": [worker, {**WORKER, "issue": 8, "thread_id": bad}],
        "finished": [{**MERGED, "issue": 9, "thread_id": token, "outcome": bad, "evidence": [bad]}],
        "exceptions": [{"id": "e", "issue": 7, "name": bad, "entered_at": bad, "pointer": bad}],
        "config_changes": [{**CHANGE, "from": bad, "to": bad}],
        "pending_launch": {"issue": 7, "prompt": bad},
    }
    events, warnings, _ = project(state, NOW)
    text = json.dumps([events, warnings])
    expect("/home/" not in text, repr(text))
    expect("ghp_" not in text, repr(text))
    expect("example.com" not in text, repr(text))
    expect(f"dispatch:{THREAD}" in ids(events[7]), repr(ids(events[7])))
    expect(len(warnings) > MANY, repr(warnings))


@pytest.mark.parametrize(
    "pointer",
    [
        "https://github.com/other/repo/pull/1",
        f"{te.REPO_URL}/pull/1 x",
        f"{PR}?token=abc",
        f"{PR}\n",
        f"{te.REPO_URL}/pull/1/root/acme",
        f"{PR}#/root/acme",
        "thread:https%3A%2F%2Fgithub.com%2Frjmurillo%2Fai-agents%2Fpull%2F1%2Froot%2Facme",
        "thread:x:-home-jane-src",
        "thread:C--Users-jane-src",
        "thread:-mnt-c-Users-jane-src",
        "thread:-var-home-jane-src",
        "key_AKIAIOSFODNN7EXAMPLE",
        "/etc/passwd",
        "thread:import:codex:%2Fhome%2Fme",
        "run:thread:thread%3Aimport%3Acodex%3A%252Fhome%252Fme",
        "run:thread:x%3A%252Fsrv%252Facme",
        "plain words",
    ],
)
def test_a_pointer_outside_the_allowed_forms_is_refused(pointer: str) -> None:
    with pytest.raises(LoopError, match="pointer"):
        event(pointer=pointer)


@pytest.mark.parametrize(
    "pointer",
    [
        PR,
        f"{PR}#pullrequestreview-12",
        f"{PR}/files",
        f"{te.REPO_URL}/issues/7#issuecomment-1",
        f"{te.REPO_URL}/actions/runs/5/job/6",
        THREAD,
        THREAD[4:],
        LAUNCH,
        RUN,
        A,
        f"thread:delegated-task:command%3A{THREAD.replace(':', '%3A')}%3Adelegate-task%3Afix-home",
        "run:thread:x%3Afix-home-page%3Afix-token:ordinal:1",
    ],
)
def test_an_allowed_pointer_is_kept(pointer: str) -> None:
    expect_equal(event(pointer=pointer)["pointer"], pointer)


def test_a_hidden_path_does_not_reach_any_field() -> None:
    thread = "thread:import:codex:%2Fhome%2Fme%2Fclient"
    entry = {**MERGED, "thread_id": thread, "attempts": [{"run": f"run:{thread}"}]}
    events, warnings, _ = project({"finished": [entry]}, NOW)
    expect("client" not in json.dumps([events, warnings]), "a client name is public")
    kinds = {row["kind"] for row in events[7]}
    expect(kinds >= {"dispatch", "run_start", "outcome"}, repr(kinds))
    expect_equal(events, project({"finished": [entry]}, NOW).events)


def test_two_outcomes_of_one_worker_stay_apart() -> None:
    stalled = {**WORKER, "outcome": "stalled", "attempts": None}
    rows = [{**stalled, "finished_at": NOW}, {**stalled, "abandoned_at": LATER}]
    events, warnings, _ = project({"finished": rows}, NOW)
    expect_equal(ids(events[7])[1:], [f"outcome:{THREAD}:stalled:{at}" for at in (NOW, LATER)])
    expect_equal(warnings, [])


def test_a_row_that_loses_to_another_is_a_warning() -> None:
    verdicts = [{**VERDICT, "by": "critic", "result": r} for r in ("changes", "approve")]
    verdicts.append({**VERDICT, "by": "architect"})
    events, warnings, _ = project({"active_workers": [{**WORKER, "verdicts": verdicts}]}, NOW)
    lanes = [row["lane"] for row in events[7] if row["kind"] == "verdict"]
    expect_equal(lanes, ["critic", "architect"])
    expect(
        [line for line in warnings if "differ in result" in line],
        repr(warnings),
    )


def test_a_cycle_that_is_a_private_run_is_hashed() -> None:
    for cycle, name in (("9", "9"), (RUN, RUN), ("run:thread:import%3Ax:ordinal:1", "hidden-")):
        row = {**CHANGE, "cycle": cycle}
        (found,) = ids(project({"config_changes": [row]}, NOW).events[7])
        expect(found.startswith(f"config_change:{name}"), found)
    expect(te.public_id("\ud800") != te.public_id("x"), "two IDs share one hash")


def test_an_event_with_no_identity_is_left_out() -> None:
    events, warnings, _ = project({"exceptions": [{"issue": 7}]}, NOW)
    expect_equal((events, len(warnings)), ({}, 1))


@pytest.mark.parametrize("time", [None, "2026-12-29T15:00:00", "soon", "0001-01-01T00:00:00+05:00"])
def test_a_finished_entry_waits_for_a_valid_time(time: str | None) -> None:
    entry = {**MERGED, "finished_at": time}
    events, warnings, old = project({"finished": [entry]}, NOW, NOW)
    expect_equal((events, old), ({}, 0))
    expect_equal(warnings, ["finished entries with no valid finish time are left out: 7"])


def test_only_work_that_ended_earlier_is_old() -> None:
    before, after = "2026-12-28T00:00:00Z", LATER
    row = {"issue": 7, "name": "stalled", "entered_at": before}
    state = {
        "finished": [
            {**MERGED, "issue": 1, "finished_at": before},
            {**MERGED, "finished_at": after},
        ],
        "config_changes": [{**CHANGE, "at": before, "issues": [1]}],
        "exceptions": [{**row, "id": "a", "exited_at": before}, {**row, "id": "b"}],
    }
    events, _, old = project(state, NOW, NOW)
    expect_equal((list(events), old), ([7], 1))
    expect("exception_enter:b" in ids(events[7]), repr(ids(events[7])))
    expect("exception_enter:a" not in ids(events[7]), repr(ids(events[7])))


def test_the_record_starts_at_the_oldest_running_worker() -> None:
    workers = [WORKER, {**WORKER, "launched_at": NOW}, {**WORKER, "launched_at": None}]
    expect_equal(first_time({"active_workers": workers}, LATER), "2026-12-28T08:00:00Z")
    expect_equal(first_time({"active_workers": [], "finished": [MERGED]}, LATER), LATER)
    no_launch_time = {**WORKER, "launched_at": None}
    expect_equal(first_time({"active_workers": [no_launch_time]}, NOW), "2026-12-28T08:01:00Z")


SECRET = "ghp%5F" + "a1b2" * 9
# This one also fits the pattern of a word.
WORD_SECRET = "ghp_" + "a" * 36


@pytest.mark.parametrize(
    ("kind", "key"),
    [
        ("exception_enter", "import:codex:private-native-id"),
        ("exception_enter", SECRET),
        ("exception_enter", SECRET.replace("%5F", "_")),
        ("exception_enter", "/.config/private"),
        ("exception_enter", "password:hunter2hunter2"),
        ("config_change", "api_key:hunter2hunter2"),
        ("exception_exit", "stalled 7"),
        ("dispatch", f"thread:{SECRET}"),
        ("dispatch", "thread:x%3A%2F%40private%2Fclient"),
        ("dispatch", "thread:delegated-task:import%3Acodex%3Anative-id"),
        ("exception_enter", "sk-ant-api03-" + "aB3" * 20),
        ("run_start", "plain"),
        ("run_start", "run:thread:glpat-" + "aB3" * 7 + ":ordinal:1"),
        ("config_change", "9:x"),
        ("pr", "1250x"),
        ("verdict", f"critic:{HEAD}"),
        ("verdict", f"{WORD_SECRET}:{A}:{PR}"),
        ("outcome", f"{WORD_SECRET}:{NOW}"),
        ("outcome", f"{THREAD}:merged"),
        ("config_change", "~/cycle"),
    ],
)
def test_a_key_outside_the_form_of_its_kind_is_refused(kind: str, key: str) -> None:
    with pytest.raises(LoopError, match="not a public value in id"):
        event(kind, key)


@pytest.mark.parametrize(
    "detail",
    [
        "one finding",
        "open /@private/client",
        "/home/me",
        "-home-jane-src",
        "~/x",
        "a\nb",
        "password:hunter2hunter2",
        SECRET,
        WORD_SECRET,
        "sk-ant-api03-a1",
    ],
)
def test_detail_is_one_public_name(detail: str) -> None:
    with pytest.raises(LoopError, match="detail"):
        event(detail=detail)
    expect_equal(event(detail="worker_stalled")["detail"], "worker_stalled")


def test_a_lane_or_a_result_that_holds_a_token_is_refused() -> None:
    for name in ("lane", "result"):
        with pytest.raises(LoopError, match=f"not a public value in {name}"):
            te.make_event("pr", "1", **{"lane": "worker", "now": NOW, name: WORD_SECRET})


# --- comments ---------------------------------------------------------------


def test_the_largest_comment_fits_the_github_limit() -> None:
    run = "thread:" + "%" * 390
    detail = "d" * 40
    fields = {"pointer": run, "at": NOW, "result": "r" * 40, "head": A, "config_version": A}
    row = te.make_event("run_start", run, "w" * 40, NOW, detail=detail, thread=run, **fields)
    written = te.bodies([row] * (te.MAX_EVENTS + 1), 123456)
    expect_equal(len(written), 2)
    expect(max(map(len, written)) < GITHUB_LIMIT, repr([len(text) for text in written]))


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"user": {"login": "someone"}}, "author"),
        ({"user": None}, "author"),
        ({"updated_at": LATER}, "edited"),
        ({"created_at": None, "updated_at": None}, "edited"),
        ({"body": f"{te.MARKER}\n"}, "0 json blocks"),
        ({"body": te.render([event()], 7) * 2}, "2 json blocks"),
        ({"body": f"{te.MARKER}\n```json\n[\n```\n"}, "not valid"),
        ({"body": f"{te.MARKER}\n```json\n[]\n```\n"}, "break the schema"),
        ({"body": te.render([{**event(), "extra": 1}], 7)}, "break the schema"),
        ({"body": te.render([{**event(), "detail": "/home/example/private"}], 7)}, "schema"),
        ({"body": te.render([{**event(), "pointer": "thread:import:x"}], 7)}, "not public"),
        ({"body": te.render([{**event("exception_exit", "e"), "id": "exit"}], 7)}, "not public"),
        ({"body": te.render([{**event(), "at": "2026-99-99T99:99:99Z"}], 7)}, "public in at"),
    ],
)
def test_an_untrusted_comment_is_listed_and_not_used(change: dict, reason: str) -> None:
    record = te.fold([{**comment(te.render([event()], 7)), **change}])
    expect_equal(record.events, [])
    row: dict = record.rejected[0]
    expect(reason in row["reason"], repr(row["reason"]))
    expect(row["comment"].endswith("#issuecomment-1"), repr(row["comment"]))


@pytest.mark.parametrize("body", ["hello", f"> {te.MARKER}\nquoted", None, f"x\n{te.MARKER}"])
def test_a_normal_comment_is_ignored(body: str | None) -> None:
    expect_equal(te.fold([{**comment(""), "body": body}]), te.Record([], [], [], None))


def test_a_later_event_fills_and_a_changed_value_is_a_conflict() -> None:
    first = event("merge", "5", pointer=PR)
    second = event("merge", "5", LATER, pointer=PR, head=HEAD)
    third = event("merge", "5", "2026-12-29T14:00:00Z", pointer=PR, head=A)
    comments = [comment(te.render([row], 7), n) for n, row in enumerate((third, first, second))]
    record = te.fold(comments)
    expect_equal(len(record.events), 1)
    expect_equal(record.events[0]["head"], A)
    expect_equal(record.events[0]["recorded_at"], NOW)
    expect_equal(record.conflicts, [{"id": "merge:5", "field": "head", "from": HEAD, "to": A}])
    expect_equal(record.last_recorded_at, "2026-12-29T14:00:00Z")


def test_only_new_evidence_is_unrecorded() -> None:
    known = event("merge", "5", pointer=PR, detail="by-hand")
    record = te.fold([comment(te.render([known], 7))])
    expect_equal(te.unrecorded(record, [event("merge", "5", LATER, pointer=PR)]), [])
    changed = event("merge", "5", LATER, pointer=f"{te.REPO_URL}/pull/6")
    expect_equal(te.unrecorded(record, [changed]), [])
    filled = te.unrecorded(record, [{**changed, "head": HEAD}])
    expect_equal([(row["pointer"], row["head"]) for row in filled], [(PR, HEAD)])


def test_gaps_look_at_each_attempt() -> None:
    other = THREAD.replace("c89d", "d89d")
    first, second = event(at=NOW), event(key=other, at=NOW)
    runs = [event("run_start", f"{RUN}{n}", at=NOW, thread=THREAD) for n in (1, 2)]
    # Two runs of one dispatch do not hide that the other one never started.
    silent = f"no run start for 1 of these: dispatch:{other}"
    expect_equal(te.find_gaps([first, second, *runs]), [silent])
    loose = event("run_start", THREAD, at=NOW)
    expect_equal(te.find_gaps([first, second, *runs, loose]), [])
    # The run ID of T3 names its thread, so these two belong to the first dispatch.
    encoded = THREAD.replace(":", "%3A")
    own = [event("run_start", f"run:thread:{encoded}:ordinal:{n}", at=NOW) for n in (1, 2)]
    expect_equal(te.find_gaps([first, second, *own]), [silent])
    untimed = event("run_start", RUN, thread=other)
    expect_equal(
        te.find_gaps([first, second, *runs, untimed]),
        [f"run_start:{RUN} has no time, so its place in the list is not sure"],
    )
    ended = event("outcome", f"{THREAD}:stalled:{NOW}", at=NOW, result="stalled")
    rows = [first, *runs, ended]
    expect_equal(te.find_gaps([*rows, event("exception_enter", "e", at=LATER)]), [])
    expect(te.find_gaps([*rows, event("exception_enter", "e", at=NOW)]), "the gap is not reported")


def test_only_the_newest_entry_of_a_row_needs_an_exit() -> None:
    row = "unknown:7:2026-12-29T00:30:00Z"
    keys = [row, f"{row}:2026-12-29T01:30:00Z", f"{row}:2026-12-29T02:30:00Z", f"{row}:1"]
    rows = [event("exception_enter", key, at=NOW) for key in keys]
    rows.append(event("outcome", f"{THREAD}:stalled:{NOW}", at=NOW, result="stalled"))
    wanted = [f"exception {key} has no exit, and the work has an outcome" for key in keys]
    gaps = [gap for gap in te.find_gaps(rows) if gap.startswith("exception ")]
    expect_equal(sorted(gaps), sorted(wanted[2:]))
    rows.append(event("exception_exit", keys[2], at=NOW))
    gaps = [gap for gap in te.find_gaps(rows) if gap.startswith("exception ")]
    expect_equal(gaps, wanted[3:])


def test_gaps_name_each_missing_part() -> None:
    expect_equal(te.find_gaps([]), ["no traveler record on this issue"])
    rows = [
        event(),
        event("merge", "1", head=A),
        event("merge", "2"),
        event("verdict", f"critic:{B}:{PR}", head=B),
        event("exception_enter", "stalled:7"),
        event("outcome", f"merged:{NOW}", result="merged"),
    ]
    untimed = (f"dispatch:{THREAD}", "merge:1", "merge:2")
    expect_equal(
        te.find_gaps(rows),
        [
            f"no run start for 1 of these: dispatch:{THREAD}",
            *(f"{name} has no time, so its place in the list is not sure" for name in untimed),
            "merged with no pr event",
            "merge:1 has no verdict for its head commit",
            "merge:2 names no head commit",
            "exception stalled:7 has no exit, and the work has an outcome",
        ],
    )
