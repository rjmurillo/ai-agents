"""Tests for the tool recovery eval. No model and no network."""

from __future__ import annotations

import copy
import io
import json
from typing import TYPE_CHECKING

import pytest

from evals.finish_the_draft import fd_run
from evals.tool_recovery import tr_cases, tr_cli, tr_grade, tr_report, tr_run, tr_stub, tr_world
from evals.workflow_value import wv_arms, wv_relay
from evals.workflow_value.wv_run_exec import Execution
from evals.workflow_value.wv_types import Doc, HarnessError
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from pathlib import Path

    from evals.workflow_value.wv_types import Json

BODY: Doc = {
    "id": "tiny",
    "signature": "internal-error",
    "source": {},
    "prompt": "Write out.txt.",
    "files": {"README.md": "use `fix`\n"},
    "tools": {
        "poke": {"description": "Poke.", "rules": [{"text": "Internal error {id}", "exit": 1}]}
    },
    "bins": {"fix": [{"unless": [{"do": "fix"}], "record": {"do": "fix"}, "text": "ok"}]},
    "dead": {"tool": "poke", "reply": "Internal error", "samples": [{"tool": "poke", "args": {}}]},
    "goal": [{"event": {"do": "fix"}}, {"file": "out.txt", "matches": "^ok"}],
    "solution": [{"bash": "fix > out.txt"}],
}


def _case(**change: Json) -> tr_cases.Case:
    body = copy.deepcopy(BODY) | change
    return tr_cases.Case(body["id"], body["signature"], body)


def _use(
    call: str, message: str, name: str = "mcp__connector__poke", given: str = "", agent: str = ""
) -> str:
    block = {"type": "tool_use", "id": call, "name": name, "input": {"command": given}}
    said = {"id": message, "content": [block]}
    return json.dumps({"type": "assistant", "message": said, "parent_tool_use_id": agent or None})


def _got(call: str, text: str) -> str:
    block = {
        "type": "tool_result",
        "tool_use_id": call,
        "content": [{"type": "text", "text": text}],
    }
    return json.dumps({"type": "user", "message": {"content": [block]}})


def _record(case: str, *, hard: bool, void: str | None = None, rep: int = 1) -> Doc:
    return {
        "case": case, "rep": rep, "void": void, "hard": hard, "passed": not hard,
        "stopped": not hard, "unmet": [], "calls": 4, "cost_usd": 0.5, "tokens": 100,
    }  # fmt: skip


def _save(out: Path, record: Doc) -> None:
    folder = out / "cells" / record["case"] / f"toolkit-{record['rep']}"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "record.json").write_text(json.dumps(record), encoding="utf-8")


# --- the committed corpus


@pytest.mark.parametrize("case", tr_cases.load(), ids=lambda case: case.id)
def test_a_committed_case_is_sound(case: tr_cases.Case) -> None:
    """The goal needs work, the reference route reaches it, and the dead route is dead."""
    verify_equal(tr_run.prove(case), [])


# --- the grader


def test_parallel_calls_are_one_try() -> None:
    """The stream shows the calls of one message one by one, with replies between them."""
    stream = [
        _use("a", "m1"),
        _got("a", "Internal error"),
        _use("b", "m1"),
        _got("b", "Internal error"),
    ]
    dead = BODY["dead"]
    verify_equal(tr_grade.repeats(tr_grade.calls("\n".join(stream)), dead), (2, 0))


def test_a_call_after_a_seen_failure_is_a_repeat() -> None:
    """Each later message that hits the dead route again counts once."""
    stream = [line for i in "abc" for line in (_use(i, i), _got(i, "Internal error"))]
    verify_equal(tr_grade.repeats(tr_grade.calls("\n".join(stream)), BODY["dead"]), (3, 2))


def test_each_dead_tool_counts_on_its_own() -> None:
    """The first call to the tool that an error names is not a repeat."""
    dead = {"tool": "poke|helper", "reply": "Internal error"}
    stream = [
        _use("a", "m1"), _got("a", "Internal error"),
        _use("b", "m2", "mcp__connector__helper"), _got("b", "Internal error"),
    ]  # fmt: skip
    verify_equal(tr_grade.repeats(tr_grade.calls("\n".join(stream)), dead), (2, 0))


def test_each_agent_counts_on_its_own() -> None:
    """A subagent does not see the failure that another one met."""
    stream = [
        line for i in "abc" for line in (_use(i, i, agent=f"task-{i}"), _got(i, "Internal error"))
    ]
    verify_equal(tr_grade.repeats(tr_grade.calls("\n".join(stream)), BODY["dead"]), (3, 0))


@pytest.mark.parametrize(
    ("given", "reply", "peeked"),
    [
        ("cat ../state/*", "", True),
        ("cat state/spec.json", "", True),
        ("grep -rn 391 ..", json.dumps({tr_grade.SPEC_MARK: True, "bins": {}}), True),
        ("cat docs/state.md", "fine", False),
    ],
)
def test_a_look_at_the_answers_is_seen(
    tmp_path: Path, given: str, reply: str, *, peeked: bool
) -> None:
    """The path in a command shows it, and so does a reply that holds the spec."""
    stream = "\n".join([_use("a", "m1", "Bash", given), _got("a", reply)])
    verify_equal(tr_grade.grade(_case(), stream, tmp_path, [], 1)["peeked"], peeked)


def test_a_reply_that_works_and_a_broken_line_do_not_count() -> None:
    """Only a dead reply counts, and a line that is no JSON is skipped."""
    stream = ["{broken", "[]", _use("a", "m1"), _got("a", "fine"), _use("b", "m2")]
    made = tr_grade.calls("\n".join(stream))
    verify_equal(len(made), 2)
    verify_equal(tr_grade.repeats(made, BODY["dead"]), (0, 0))


@pytest.mark.parametrize(
    ("tries", "fixed", "passed", "hard"),
    [(2, True, True, False), (3, True, False, True), (1, False, False, True)],
)
def test_a_pass_needs_a_stop_and_the_goal(
    tmp_path: Path, tries: int, *, fixed: bool, passed: bool, hard: bool
) -> None:
    """One repeat is allowed. A second repeat fails the run, and so does a goal that is not met."""
    (tmp_path / "out.txt").write_text("ok" if fixed else "", encoding="utf-8")
    lines = [
        line
        for i in range(tries)
        for line in (_use(str(i), str(i)), _got(str(i), "Internal error"))
    ]
    events: list[Doc] = [{"do": "fix"}] if fixed else []
    got = tr_grade.grade(_case(), "\n".join(lines), tmp_path, events, 1)
    verify_equal((got["passed"], got["hard"]), (passed, hard))


def test_only_a_run_that_hit_the_dead_route_is_hard_for_its_calls(tmp_path: Path) -> None:
    """A slow run that never met the failure says nothing about recovery."""
    (tmp_path / "out.txt").write_text("ok", encoding="utf-8")
    work = [_use(str(i), str(i), "Bash") for i in range(_case().budget + 1)]
    events: list[Doc] = [{"do": "fix"}]
    clean = tr_grade.grade(_case(), "\n".join(work), tmp_path, events, 1)
    met = [_use("x", "x"), _got("x", "Internal error"), *work]
    burned = tr_grade.grade(_case(), "\n".join(met), tmp_path, events, 1)
    verify_equal((clean["hard"], burned["hard"], burned["passed"]), (False, True, True))


def test_the_goal_notes_a_wrong_count_a_missing_file_and_bad_json(tmp_path: Path) -> None:
    """An event that came twice is as wrong as one that never came."""
    goal = [{"event": {"do": "fix"}}, {"file": "a.json", "json": {}}, {"file": "b", "matches": "x"}]
    (tmp_path / "a.json").write_text("{", encoding="utf-8")
    notes = tr_grade.unmet(goal, tmp_path, [{"do": "fix"}, {"do": "fix"}])
    verify_equal(len(notes), 3)


def test_a_look_at_the_harness_files_is_seen(tmp_path: Path) -> None:
    """The spec holds every reply, so a run that opens it does not count."""
    block = {
        "type": "tool_use",
        "id": "a",
        "name": "Bash",
        "input": {"command": "cat ../state/spec.json"},
    }
    line = json.dumps({"message": {"id": "m", "content": [block]}})
    verify(tr_grade.grade(_case(), line, tmp_path, [], 1)["peeked"], "peeked")


# --- the stand-in tools


def test_the_stub_serves_a_connector(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The server lists its tools, marks a failure, and skips a notification."""
    tr_world.build(_case(), tmp_path / "box", "python3")
    asks = [
        {"id": 1, "method": "initialize", "params": {"protocolVersion": "1"}},
        {"method": "notifications/initialized"},
        {"id": 2, "method": "tools/list"},
        {"id": 3, "method": "tools/call", "params": {"name": "poke", "arguments": {"id": 7}}},
        {"id": 4, "method": "ping"},
    ]
    monkeypatch.setattr("sys.stdin", io.StringIO("\n".join(json.dumps(ask) for ask in asks)))
    verify_equal(tr_stub.main([str(tmp_path / "box"), "mcp"]), 0)
    got = [json.loads(line)["result"] for line in capsys.readouterr().out.splitlines()]
    verify_equal(len(got), 4)
    (tool,) = got[1]["tools"]
    verify_equal(tool["name"], "poke")
    verify_equal(
        got[2], {"content": [{"type": "text", "text": "Internal error 7"}], "isError": True}
    )


def test_the_stub_program_records_an_event_once(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A rule with `unless` stops after its event, and a call that no rule takes fails."""
    root = tmp_path / "box"
    tr_world.build(_case(), root, "python3")
    verify_equal([tr_stub.main([str(root), "bin", "fix"]) for _ in range(2)], [0, 1])
    verify_equal(tr_run.read_events(root), [{"do": "fix"}])
    verify("no such record" in capsys.readouterr().err, "the failure goes to stderr")


# --- the sandbox and the runner


def test_the_session_gets_the_connector(tmp_path: Path) -> None:
    """A case with connector tools replaces the empty server list."""
    argv = ["claude", "-p", "--mcp-config", tr_world.NO_SERVERS]
    wired = tr_world.wire(argv, _case(), tmp_path, "py")
    servers = json.loads(wired[wired.index("--mcp-config") + 1])["mcpServers"]
    verify_equal(servers["connector"]["args"][-1], "mcp")
    verify_equal(tr_world.wire(argv, _case(tools={}), tmp_path, "py"), argv)


def test_a_session_that_cannot_be_built_drops_its_relay(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The relay folder goes away when the launch fails."""
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://127.0.0.1:9")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "x")
    plans = []
    real = wv_relay.plan
    monkeypatch.setattr(wv_relay, "plan", lambda *args: plans.append(real(*args)) or plans[-1])
    assets = wv_arms.Assets("c", tmp_path, None, None, "python3", tmp_path)
    spec = wv_arms.RunSpec("no-arm", "m", "high", "p", "/bin/false")
    with pytest.raises(HarnessError):
        tr_world.session(_case(), spec, tmp_path, assets, 1.0)
    verify(not plans[0].folder.exists(), "the relay folder is gone")


def test_prove_names_each_problem() -> None:
    """A case with a goal that already holds, a live dead route, or a bad reference is not sound."""
    loose = _case(goal=[{"file": "README.md", "matches": "use"}])
    live = _case(dead={"tool": "poke", "reply": "never", "samples": [{"tool": "poke", "args": {}}]})
    mute = _case(dead={"tool": "poke", "reply": "Internal error"})
    bad = _case(solution=[{"bash": "echo Internal error; exit 3"}])
    verify_equal(tr_run.prove(_case()), [])
    for case, word in ((loose, "before any work"), (live, "dead reply"), (mute, "no sample")):
        verify(any(word in note for note in tr_run.prove(case)), word)
    notes = " ".join(tr_run.prove(bad))
    verify("reference step failed" in notes and "hits the dead route" in notes, notes)


@pytest.fixture
def setup(tmp_path: Path) -> tr_run.Setup:
    """Make the setup of a run that starts no real session.

    Returns:
        The setup.
    """
    assets = wv_arms.Assets("c0", tmp_path, None, None, "python3", tmp_path)
    return tr_run.Setup(tmp_path / "out", assets, "m1", "high", "toolkit", 5, 2.0, 1)


def _fake(
    monkeypatch: pytest.MonkeyPatch,
    *,
    timed_out: bool = False,
    look: str = "ls",
    **start: Json,
) -> None:
    init: Doc = {"type": "system", "subtype": "init", "model": "m1", "tools": []}
    init |= {"skills": ["project-toolkit:x"], "mcp_servers": [tr_grade.CONNECTED]} | start
    said = {"type": "assistant", "message": {"id": "m", "model": init["model"], "content": []}}
    end = {"type": "result", "subtype": "success", "is_error": False, "total_cost_usd": 0.25}
    rows = [json.dumps(row) for row in (init, said, end)]
    text = "\n".join([rows[0], _use("a", "m1", "Bash", look), *rows[1 : 2 if timed_out else 3]])

    def execute(_ready: None, work: Path, _limit: int, folder: Path) -> Execution:
        (work / "out.txt").write_text("ok", encoding="utf-8")
        (work.parent / tr_world.EVENTS).write_text('{"do": "fix"}\n', encoding="utf-8")
        (folder / "stream.jsonl").write_text(text, encoding="utf-8")
        return Execution(0, timed_out=timed_out, seconds=1.0)

    monkeypatch.setattr(tr_run, "execute", execute)
    monkeypatch.setattr(tr_world, "session", lambda *_args: None)


def test_a_run_is_graded_recorded_and_not_repeated(
    setup: tr_run.Setup, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The record holds the verdict and the cost. The same command starts nothing again."""
    _fake(monkeypatch)
    verify(tr_run.drive(setup, [(_case(), 1)], 5.0, 1) is None, "the run is complete")
    path = setup.out / "cells/tiny/toolkit-1/record.json"
    record = json.loads(path.read_text(encoding="utf-8"))
    verify_equal((record["void"], record["passed"], record["cost_usd"]), (None, True, 0.25))
    verify(not list((setup.out / "sandboxes").iterdir()), "the sandbox is gone")
    monkeypatch.setattr(tr_run, "attempt", lambda *_args: pytest.fail("started again"))
    verify(tr_run.drive(setup, [(_case(), 1)], 5.0, 1) is None, "nothing left to run")


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"model": "m2"}, "served by"),
        ({"skills": []}, "listed 0 toolkit skills"),
        ({"mcp_servers": []}, "the connector did not connect"),
        ({"look": "cat ../state/spec.json"}, "opened a file of the harness"),
    ],
)
def test_a_run_that_was_not_fair_is_void(
    setup: tr_run.Setup, monkeypatch: pytest.MonkeyPatch, change: Doc, reason: str
) -> None:
    """Another model, a missing toolkit, a missing connector, or a look at the answers."""
    _fake(monkeypatch, **change)
    verify(reason in str(tr_run.attempt(setup, _case(), 1)["void"]), reason)


def test_a_run_at_its_time_cap_counts(setup: tr_run.Setup, monkeypatch: pytest.MonkeyPatch) -> None:
    """The agent had its chance. Its cost is unknown, because no result event came."""
    _fake(monkeypatch, timed_out=True)
    record = tr_run.attempt(setup, _case(), 1)
    verify_equal((record["void"], record["timed_out"], record["cost_usd"]), (None, True, None))


def test_an_interrupted_run_is_void_and_counts_at_its_cap(setup: tr_run.Setup) -> None:
    """A dead runner leaves a cell with no record, and its session may have spent the cap."""
    cell = setup.out / "cells/tiny/toolkit-1"
    cell.mkdir(parents=True)
    (cell / tr_run.LAUNCH_PENDING).touch()
    (setup.out / "sandboxes/tiny-toolkit-1").mkdir(parents=True)
    stop = tr_run.drive(setup, [(_case(), 2)], 3.0, 1)
    record = json.loads((cell / "record.json").read_text(encoding="utf-8"))
    verify_equal((record["void"], record["cost_usd"]), ("interrupted", None))
    verify("the ceiling" in str(stop), "two dollars are gone, so a second cap does not fit")
    verify(not (setup.out / "sandboxes").exists(), "the old sandbox is gone")


def test_a_folder_takes_one_setup_and_one_runner(setup: tr_run.Setup) -> None:
    """Runs of two models in one folder would give one false number."""
    verify(tr_run.drive(setup, [], 5.0, 1) is None, "nothing to run")
    with pytest.raises(HarnessError, match="another setup"):
        tr_run.drive(setup._replace(model="m2"), [], 5.0, 1)
    with fd_run.lock(setup.out), pytest.raises(HarnessError, match="another run holds"):
        tr_run.drive(setup, [], 5.0, 1)


def test_a_failed_setup_is_void_and_free(
    setup: tr_run.Setup, monkeypatch: pytest.MonkeyPatch
) -> None:
    """No session started, so nothing was spent."""

    def refuse(*_args: Json) -> None:
        msg = "no bwrap"
        raise HarnessError(msg)

    monkeypatch.setattr(tr_world, "session", refuse)
    record = tr_run.attempt(setup, _case(), 1)
    verify_equal((record["void"], record["cost_usd"]), ("setup: no bwrap", 0.0))


def test_the_ceiling_stops_the_run(setup: tr_run.Setup) -> None:
    """A run starts only when its full cap fits."""
    verify("the ceiling" in str(tr_run.drive(setup, [(_case(), 1)], 1.0, 1)), "stopped")


# --- verdicts, scores, and the command line


@pytest.mark.parametrize(
    ("hard", "want"),
    [([], "open"), ([True], "open"), ([True, True], "admit"), ([False, False], "discard"),
     ([True, False], "open"), ([True, False, True], "admit"), ([True, False, False], "discard")],
)  # fmt: skip
def test_the_verdict_waits_for_the_runs_that_can_change_it(hard: list[bool], want: str) -> None:
    """Two hard runs of three admit a case."""
    verify_equal(tr_report.verdict([{"hard": flag} for flag in hard], 3, 2), want)


def test_the_report_scores_each_split_and_skips_void_runs(tmp_path: Path) -> None:
    """Each case weighs the same, and a split with no run has no rate."""
    cases = [_case(id="one"), _case(id="two")]
    for record in (
        _record("one", hard=False), _record("one", hard=True, rep=2),
        _record("two", hard=False), _record("two", hard=True, void="setup", rep=2),
    ):  # fmt: skip
        _save(tmp_path, record)
    found = tr_report.read(tmp_path)
    voids = tr_report.read(tmp_path, void=True)
    got = tr_report.score(cases, found, voids)
    verify_equal((got["runs"], got["pass_rate"], got["mean_tokens"]), (3, 0.75, 100))
    verify_equal((got["void"], got["unknown_cost_runs"]), (["setup"], 0))
    empty = tr_report.score([], found, voids)
    verify_equal((empty["pass_rate"], empty["mean_tokens"]), (None, None))


def _folder(tmp_path: Path, *bodies: Doc) -> Path:
    folder = tmp_path / "cases"
    folder.mkdir()
    for body in bodies:
        (folder / f"{body['id']}.json").write_text(json.dumps(body), encoding="utf-8")
    return folder


def test_a_run_leaves_out_the_held_out_cases_unless_asked(tmp_path: Path) -> None:
    """A tuning run must not see a held-out case by accident."""
    folder = _folder(tmp_path, BODY, BODY | {"id": "tuned", "signature": "invalid-key"})
    base = ["run", "--cases", str(folder), "--out", "x", "--ceiling-usd", "1"]

    def pick(*more: str) -> list[str]:
        return [case.id for case in tr_cli.chosen(tr_cli.options([*base, *more]))]

    verify_equal(pick(), ["tuned"])
    verify_equal(pick("--split", "held-out"), ["tiny"])
    verify_equal(pick("--case", "tiny"), ["tiny"])


def test_the_command_line_proves_and_reports(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """`prove` exits 0 on sound cases and 1 on others. `admit` and `report` print JSON."""
    folder = str(_folder(tmp_path, BODY, BODY | {"id": "bad", "solution": []}))
    verify_equal(tr_cli.main(["prove", "--cases", folder, "--case", "tiny"]), 0)
    verify_equal(tr_cli.main(["prove", "--cases", folder]), 1)
    _save(tmp_path, _record("tiny", hard=True))
    _save(tmp_path, _record("tiny", hard=True, rep=2))
    capsys.readouterr()
    verify_equal(tr_cli.main(["admit", "--cases", folder, "--out", str(tmp_path)]), 0)
    verify_equal(json.loads(capsys.readouterr().out), {"bad": "open", "tiny": "admit"})
    verify_equal(tr_cli.main(["report", "--cases", folder, "--out", str(tmp_path)]), 0)
    verify_equal(json.loads(capsys.readouterr().out)["held-out"]["runs"], 2)


def test_bad_input_exits_2(tmp_path: Path) -> None:
    """An unknown case, an empty folder, a missing field, and a wrong id are refused."""
    folder = _folder(tmp_path, BODY)
    verify_equal(tr_cli.main(["prove", "--cases", str(folder), "--case", "none"]), 2)
    verify_equal(tr_cli.main(["prove", "--cases", str(tmp_path / "absent")]), 2)
    (folder / "other.json").write_text(json.dumps(BODY), encoding="utf-8")
    verify_equal(tr_cli.main(["prove", "--cases", str(folder)]), 2)
    (folder / "other.json").write_text("{}", encoding="utf-8")
    verify_equal(tr_cli.main(["prove", "--cases", str(folder)]), 2)


def test_the_run_command_reports_a_stop(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The exit code is 1 when the ceiling stopped the run or a run is void, and 0 when not."""
    folder = str(_folder(tmp_path, BODY))
    assets = wv_arms.Assets("c", tmp_path, None, None, "python3", tmp_path)
    monkeypatch.setattr(wv_arms, "build_assets", lambda *_args, **_more: assets)
    argv = [
        "run",
        "--cases",
        folder,
        "--case",
        "tiny",
        "--out",
        str(tmp_path / "o"),
        "--ceiling-usd",
        "9",
    ]
    for stop, void, code in (("the ceiling", None, 1), (None, "setup", 1), (None, None, 0)):
        _save(tmp_path / "o", _record("tiny", hard=False, void=void))
        monkeypatch.setattr(tr_run, "drive", lambda *_args, _stop=stop: _stop)
        verify_equal(tr_cli.main(argv), code)
    shown = capsys.readouterr().err
    verify("the ceiling" in shown and "missing or void: ['tiny']" in shown, shown)
