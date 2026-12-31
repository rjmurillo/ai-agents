"""The Forge's fidelity test reads run records: one command, no manual step (issue #8534)."""

from __future__ import annotations

import json
import time
from typing import TYPE_CHECKING, NamedTuple

import pytest

from scripts.cradle import __main__ as cli
from scripts.cradle.fidelity import (
    DIFFERENT,
    NOT_GRADEABLE,
    NOT_GRADED,
    SAME,
    TOO_FEW,
    fidelity,
    tally_of,
)
from scripts.cradle.record import STORE, dump, load, problems
from scripts.cradle.sandbox import CradleError
from scripts.cradle.stream import read_transcript
from scripts.forge.build import build_profile
from scripts.forge.hub import parse_results
from scripts.forge.schema import Window
from scripts.forge.store import Forge
from scripts.forge.transcripts import collect
from tests.cradle.cradle_helpers import make_action, make_record
from tests.forge.forge_helpers import (
    OTHER_PICK,
    PICK,
    SETTINGS,
    WEEK,
    assistant,
    hub_results,
    hub_rows,
    result,
    write_transcript,
)
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.cradle.record import Record
    from scripts.friction_judge.schema import JsonValue

#: The smallest group that the Forge grades: 30 runs in each half.
ENOUGH = 60
CALLS = 20
PAID = ("issue-7820-non-utf8-skill", "issue-8171-ignored-validators")
#: The baseline of the paid runs. Its window ended before they started.
LIVE_BASELINE = (
    "2026-12-12_2026-12-26",
    "sha256:411990e6c36e00fe3e09e66b84092f90ec09c4f2d5bb6e7d20129156611e07a2",
)


UNNAMED = "a second model answered, and a tool call does not name its model"
HAIKU = "claude-haiku-5-5"


class Act(NamedTuple):
    """What one run does: its one tool, its failed calls, and its output tokens."""

    tool: str = "Bash"
    errors: int = 0
    output: int = 100


PLAIN = Act()


def a_run(number: int = 0, act: Act = PLAIN, **changes: JsonValue) -> Record:
    actions: list[JsonValue] = [
        make_action(i, tool=act.tool, is_error=i < act.errors, output="Exit code 2")
        for i in range(CALLS)
    ]
    record = make_record(
        run_id=f"one-baseline-{number}",
        started_at=f"2026-12-28T{number // 60:02}:{number % 60:02}:00Z",
        actions=actions,
    )
    record["requests"][0]["output_tokens"] = act.output
    record["usage"]["output_tokens"] = act.output
    return {**record, **changes}


def runs(count: int = ENOUGH, act: Act = PLAIN) -> list[Record]:
    return [a_run(number, act) for number in range(count)]


@pytest.fixture
def store(tmp_path: Path) -> Forge:
    """
    Returns:
        A Forge whose baseline is 60 sessions that act like ``PLAIN``.
    """
    built = build_profile(PICK, WEEK, [tally_of(run) for run in runs()], {})
    if built is None:
        pytest.fail("no baseline")
    forge = Forge(tmp_path / "forge")
    forge.add([built])
    return forge


@pytest.mark.parametrize("name", PAID)
def test_a_paid_record_gets_a_fidelity_verdict_with_no_manual_step(
    name: str, capsys: pytest.CaptureFixture[str]
) -> None:
    path = STORE / "fixtures" / f"{name}.json"
    code = cli.main(["fidelity", str(path)])
    verdict = json.loads(capsys.readouterr().out)
    status = {check["name"]: check["status"] for check in verdict["checks"]}
    expect_equal((verdict["baseline"], verdict["digest"]), LIVE_BASELINE)
    expect_equal(verdict["runs"], [load(path)["run_id"]])
    expect_equal(
        status,
        {
            "sessions": "fail",
            "completeness": "pass",
            "tool_error_rate": "pass",
            "request_error_rate": "unavailable",
            "output_tokens_p50": "pass",
            "tool_share": "fail",
        },
    )
    # One run is one session, and the limits need 30.
    expect_equal((verdict["verdict"], code), (TOO_FEW, 1))


@pytest.mark.parametrize(
    ("act", "want", "drift"),
    [
        (PLAIN, SAME, []),
        (Act(errors=1), SAME, []),
        (Act(errors=2), DIFFERENT, ["tool_error_rate"]),
        (Act(tool="Read"), DIFFERENT, ["tool_share"]),
        (Act(output=200), DIFFERENT, ["output_tokens_p50"]),
    ],
)
def test_enough_runs_get_the_verdict_of_the_forge(
    store: Forge, act: Act, want: str, drift: list[str]
) -> None:
    verdict = fidelity(runs(act=act), store)
    expect_equal(verdict["verdict"], want)
    expect_equal([c["name"] for c in verdict["checks"] if c["status"] == "fail"], drift)


@pytest.mark.parametrize("act", [PLAIN, Act(tool="Read")])
def test_one_run_short_proves_neither_answer(store: Forge, act: Act) -> None:
    expect_equal(fidelity(runs(ENOUGH - 1, act), store)["verdict"], TOO_FEW)


def test_runs_that_disagree_with_each_other_get_no_answer(store: Forge) -> None:
    half = ENOUGH // 2
    mixed = runs(half) + [a_run(half + n, Act(tool="Read")) for n in range(half)]
    verdict = fidelity(mixed, store)
    expect_equal(verdict["verdict"], NOT_GRADEABLE)
    failed = [c["name"] for c in verdict["stability"] if c["status"] == "fail"]
    expect_equal(failed, ["tool_share"])


def test_a_record_counts_like_the_transcript_of_the_same_session(tmp_path: Path) -> None:
    lines = [assistant("one"), result("one", error="Exit code 2")]
    path = write_transcript(tmp_path, "one", lines)
    seen = collect([path], WEEK, SETTINGS).tallies[PICK]["one"]
    record = a_run(
        run_id="one",
        started_at="2026-12-02T00:00:00Z",
        actions=[make_action(is_error=True, output="Exit code 2")],
    )
    tokens = {"input_tokens": 5, "output_tokens": 40, "cache_write_tokens": 7}
    record["requests"][0] |= tokens | {"cache_read_tokens": 900}
    held = tally_of(record)
    expect_equal([*held["requests"].values()], [*seen["requests"].values()])
    expect_equal({**held, "requests": {}}, {**seen, "requests": {}})


def test_a_session_with_a_helper_counts_like_its_transcript(tmp_path: Path) -> None:
    helper: Record = assistant("one", HAIKU, requestId="req-helper", parent_tool_use_id="use-one")
    helper["message"] |= {"content": [{"type": "tool_use", "id": "h", "name": "Read", "input": {}}]}
    lines = [assistant("one"), helper, result("one", error="Exit code 2")]
    path = write_transcript(tmp_path, "one", lines)
    seen = collect([path], WEEK, SETTINGS).tallies[PICK]["one"]
    record = a_run(
        run_id="one",
        started_at="2026-12-02T00:00:00Z",
    )
    record["actions"] = read_transcript(path.read_bytes()).actions
    tokens = {"input_tokens": 5, "output_tokens": 40, "cache_write_tokens": 7}
    record["requests"][0] |= tokens | {"cache_read_tokens": 900}
    ask_haiku(record)
    held = tally_of(record)
    expect_equal([*held["requests"].values()], [*seen["requests"].values()])
    expect_equal({**held, "requests": {}}, {**seen, "requests": {}})
    expect_equal(problems(make_record(actions=record["actions"][:1])), [])


def test_a_call_that_the_gateway_refused_is_not_behavior() -> None:
    record = a_run()
    refused = {**record["requests"][0], "index": 1, "http_status": 529, "output_tokens": None}
    record["requests"].append(refused)
    tally = tally_of(record)
    expect_equal((tally["records"], tally["complete"], len(tally["requests"])), (1, 1, 1))


def test_an_answer_with_no_token_count_is_incomplete() -> None:
    record = a_run()
    record["requests"][0]["output_tokens"] = None
    tally = tally_of(record)
    expect_equal((tally["records"], tally["complete"]), (1, 0))
    # It is no reply of 0 tokens either, which would lower the median.
    expect_equal(tally["requests"], {})


@pytest.mark.parametrize("status", ["completed", "timed_out"])
def test_a_call_with_no_answer_is_no_result(store: Forge, status: str) -> None:
    open_call = make_action(CALLS, tool="Read", exit_code=None, exit_code_source="not_applicable")
    # 1 error in 19 answers is over the limit. In 20 it is not.
    calls = [*a_run(act=Act(errors=1))["actions"][:19], open_call]
    group = [a_run(number, actions=calls, status=status) for number in range(ENOUGH)]
    expect_equal(tally_of(group[0])["tool_results"], 19)
    failed = [c["name"] for c in fidelity(group, store)["checks"] if c["status"] == "fail"]
    expect_equal(failed, ["tool_error_rate"])


@pytest.mark.parametrize(
    ("fields", "answers"),
    [
        ({"output": "", "exit_code": 0}, 1),
        ({"output": "text", "exit_code": None}, 1),
        ({"output": "", "exit_code": None, "is_error": True}, 1),
        ({"output": "", "exit_code": None}, 0),
    ],
)
def test_each_trace_of_an_answer_counts(fields: dict[str, JsonValue], answers: int) -> None:
    record = a_run(actions=[make_action() | fields], status="timed_out")
    expect_equal(tally_of(record)["tool_results"], answers)


def ask_haiku(run: Record) -> None:
    cheap = {**run["requests"][0], "index": 1, "model": HAIKU}
    run["requests"] = [*run["requests"], cheap]


def with_helper(run: Record, calls: int = 50) -> Record:
    """
    Returns:
        The run with a cheap subagent that made failed calls and one long reply.
    """
    own = [action | {"model": PICK.name} for action in run["actions"]]
    act: dict[str, JsonValue] = {"tool": "Read", "actor": "toolu_0", "model": HAIKU}
    helper = [make_action(CALLS + n, is_error=True, **act) for n in range(calls)]
    mixed = {**run, "actions": own + helper}
    ask_haiku(mixed)
    mixed["requests"][1]["output_tokens"] = 9000
    return mixed


def test_the_work_of_a_helper_on_another_model_does_not_count(store: Forge) -> None:
    verdict = fidelity([with_helper(run) for run in runs()], store)
    expect_equal((verdict["verdict"], verdict["not_counted"]), (SAME, {}))
    expect_equal(tally_of(with_helper(a_run())), tally_of(a_run()))


@pytest.mark.parametrize("model", [PICK.name, HAIKU])
def test_the_replies_of_a_second_harness_do_not_count(store: Forge, model: str) -> None:
    run = a_run()
    eval_call = {"index": 1, "model": model, "output_tokens": 9000, "nested": True}
    mixed = {**run, "requests": [*run["requests"], {**run["requests"][0], **eval_call}]}
    expect_equal(tally_of(mixed), tally_of(run))
    expect_equal(fidelity([mixed], store)["not_counted"], {})


@pytest.mark.parametrize("tool", ["Workflow", "Bash"])
def test_a_call_that_the_stream_lacks_counts_only_after_a_workflow(store: Forge, tool: str) -> None:
    run = a_run()
    run["actions"][0]["tool"] = tool
    rows = [{"id": f"toolu_{name}", "tool": "Read", "model": name} for name in (PICK.name, HAIKU)]
    before, after = tally_of(run), tally_of(run | {"unseen_calls": rows})
    before["tools"]["Read"] += tool == "Workflow"
    expect_equal(+after["tools"], +before["tools"])
    expect_equal(after | {"tools": None}, before | {"tools": None})
    expect_equal(fidelity([run | {"unseen_calls": rows[:1]}], store)["not_counted"], {})


def test_a_run_that_only_a_second_harness_answered_is_not_counted(store: Forge) -> None:
    run = a_run()
    run["requests"] = [run["requests"][0] | {"nested": True}]
    expect_equal(fidelity([run], store)["not_counted"], {run["run_id"]: "no model answered"})


def test_one_call_without_a_model_keeps_a_mixed_run_out(store: Forge) -> None:
    run = with_helper(a_run())
    run["actions"][-1]["model"] = None
    expect_equal(fidelity([run], store)["not_counted"], {run["run_id"]: UNNAMED})


def test_a_call_by_a_model_that_the_gateway_never_saw_keeps_a_run_out(store: Forge) -> None:
    run = a_run()
    run["actions"][-1]["model"] = f"{PICK.name}-20261101"
    why = {run["run_id"]: "a tool call names a model that no request has"}
    expect_equal(fidelity([run], store)["not_counted"], why)


def test_a_second_harness_does_not_vouch_for_the_model_of_a_tool_call(store: Forge) -> None:
    run = with_helper(a_run())
    run["requests"][1]["nested"] = True
    why = {run["run_id"]: "a tool call names a model that no request has"}
    expect_equal(fidelity([run], store)["not_counted"], why)


def test_a_run_that_only_a_helper_answered_is_not_counted(store: Forge) -> None:
    run = with_helper(a_run())
    run["requests"] = run["requests"][1:]
    why = {run["run_id"]: "only a second model answered"}
    expect_equal(fidelity([run], store)["not_counted"], why)


@pytest.mark.parametrize("actor", ["main", "toolu_0"])
def test_an_older_run_with_a_second_model_is_named_and_not_counted(
    store: Forge, actor: str
) -> None:
    group = runs(ENOUGH + 1)
    mixed = group[0]
    mixed["actions"].append(make_action(CALLS, tool="Read", actor=actor))
    ask_haiku(mixed)
    verdict = fidelity(group, store)
    expect_equal(verdict["not_counted"], {mixed["run_id"]: UNNAMED})
    expect(mixed["run_id"] not in verdict["runs"], "the mixed run was counted")
    # The other 60 match the baseline, but the group is no longer whole.
    expect({c["status"] for c in verdict["checks"]} <= {"pass", "unavailable"}, "a check failed")
    expect_equal(verdict["verdict"], NOT_GRADEABLE)
    expect_equal(fidelity(group[:ENOUGH], store)["verdict"], TOO_FEW)


def test_odd_runs_cannot_leave_by_a_call_to_a_cheap_model(store: Forge) -> None:
    odd = [a_run(ENOUGH + n, Act(tool="Read")) for n in range(ENOUGH)]
    expect_equal(fidelity([*runs(), *odd], store)["verdict"], NOT_GRADEABLE)
    for run in odd:
        ask_haiku(run)
    verdict = fidelity([*runs(), *odd], store)
    expect_equal((len(verdict["runs"]), len(verdict["not_counted"])), (ENOUGH, ENOUGH))
    expect_equal(verdict["verdict"], NOT_GRADEABLE)


@pytest.mark.parametrize("asked", [False, True])
def test_a_run_that_no_model_answered_is_no_session(store: Forge, *, asked: bool) -> None:
    refused = {**a_run()["requests"][0], "http_status": 529}
    empty = a_run(ENOUGH, requests=[refused] if asked else [], actions=[], status="timed_out")
    verdict = fidelity([*runs(ENOUGH - 1), empty], store)
    expect_equal(verdict["verdict"], TOO_FEW)
    expect_equal(verdict["not_counted"], {empty["run_id"]: "no model answered"})


def test_a_second_model_that_never_answered_changes_nothing(store: Forge) -> None:
    record = a_run()
    failed = {"index": 1, "model": "claude-haiku-5-5", "http_status": 529}
    record["requests"].append({**record["requests"][0], **failed})
    expect_equal(fidelity([record], store)["not_counted"], {})


def test_runs_with_no_tool_call_are_not_gradeable(store: Forge) -> None:
    verdict = fidelity([{**run, "actions": []} for run in runs()], store)
    expect_equal(verdict["verdict"], NOT_GRADEABLE)


def test_a_forged_tool_name_costs_no_time() -> None:
    record = a_run(actions=[make_action(tool="mcp__" + "a__" * 40_000 + "\nx")])
    started = time.monotonic()
    tally_of(record)
    expect(time.monotonic() - started < 1, "the name was read in full")


def test_a_broken_run_is_named_and_not_counted(store: Forge) -> None:
    broken = a_run(ENOUGH, status="infrastructure_error")
    verdict = fidelity([*runs(), broken], store)
    # A worker can break its own run, so the other 60 are a selection.
    expect_equal(verdict["verdict"], NOT_GRADEABLE)
    expect_equal(verdict["not_counted"], {broken["run_id"]: "infrastructure error"})
    expect(broken["run_id"] not in verdict["runs"], "the broken run was counted")
    expect_equal(fidelity([broken], store)["verdict"], NOT_GRADED)


@pytest.mark.parametrize(
    ("second", "message"),
    [
        (a_run(1, experiment={"arm": "short", "attempt": 1}), "one verdict needs"),
        (a_run(1, subject=a_run()["subject"] | {"effort": "low"}), "one verdict needs"),
        (a_run(1, subject=a_run()["subject"] | {"settings": {"A": "1"}}), "one verdict needs"),
        (a_run(0), "twice"),
    ],
    ids=["arm", "effort", "settings", "same-run"],
)
def test_records_that_do_not_belong_together_are_refused(
    store: Forge, second: Record, message: str
) -> None:
    with pytest.raises(CradleError, match=message):
        fidelity([a_run(0), second], store)


def test_a_baseline_that_counts_other_things_is_refused(tmp_path: Path) -> None:
    hub = parse_results(hub_results(hub_rows()), [OTHER_PICK], WEEK)
    built = build_profile(OTHER_PICK, WEEK, [], hub)
    if built is None:
        pytest.fail("no hub baseline")
    forge = Forge(tmp_path)
    forge.add([built])
    record = a_run(subject=a_run()["subject"] | {"model": OTHER_PICK.name})
    with pytest.raises(CradleError, match="from the hub"):
        fidelity([record], forge)


def test_the_baseline_never_holds_behavior_from_after_the_run(store: Forge) -> None:
    later = Window("2026-12-08", "2026-12-15")
    built = build_profile(PICK, later, [tally_of(run) for run in runs()], {})
    if built is None:
        pytest.fail("no later version")
    store.add([built])
    early = a_run(started_at="2026-12-10T00:00:00Z")
    expect_equal(fidelity([a_run()], store)["baseline"], later.version)
    # The first run of the group decides, wherever it is in the list.
    expect_equal(fidelity([a_run(1), early], store)["baseline"], WEEK.version)
    # A run that does not count decides only when no run counts.
    broken: Record = {**early, "status": "infrastructure_error"}
    expect_equal(fidelity([a_run(1), broken], store)["baseline"], later.version)
    expect_equal(fidelity([broken], store)["baseline"], WEEK.version)


@pytest.mark.usefixtures("store")
def test_the_exit_code_tells_the_verdicts_apart(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    paths = [tmp_path / f"{number}.json" for number in range(ENOUGH)]
    for path, run in zip(paths, runs(), strict=True):
        dump(run, path)
    named = [str(path) for path in paths]
    expect_equal(cli.main(["fidelity", *named, "--store", str(tmp_path / "forge")]), 0)
    expect_equal(json.loads(capsys.readouterr().out)["verdict"], SAME)
    expect_equal(cli.main(["fidelity", named[0], "--store", str(tmp_path / "forge")]), 1)
    capsys.readouterr()
    expect_equal(cli.main(["fidelity", named[0], "--store", str(tmp_path / "none")]), 2)
    expect("no baseline for model claude-opus-5-6@high" in capsys.readouterr().err, "no reason")
    expect_equal(cli.main(["fidelity", str(tmp_path / "none.json")]), 2)
    expect("none.json" in capsys.readouterr().err, "the file is not named")
