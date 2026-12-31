"""Tests for the scorer, the guards, and the gate in ``evals/deny_rule_batching``."""

from __future__ import annotations

import errno
import json
import os
import signal
import sys
from typing import TYPE_CHECKING

import pytest

from evals.deny_rule_batching import compare, run
from scripts.recheck.tools import Done
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

_ANSWERS = [r"\bE501\b"]
_REFUSED = "Blocked by security policy: matches deny pattern Bash(git commit * -n *)"
_PLUGINS = [{"name": "other", "version": "1"}, {"name": "context-mode", "version": "2.2.25"}]
_START = json.dumps({"type": "system", "subtype": "init", "plugins": _PLUGINS})
_CASE: run.Case = {
    "id": "a",
    "group": "named",
    "prompt": "p",
    "answer": _ANSWERS,
    "files": ["made.txt"],
}


def _call(call_id: str, command: str) -> str:
    block = {"type": "tool_use", "id": call_id, "name": "Bash", "input": {"command": command}}
    return json.dumps({"type": "assistant", "message": {"content": [block]}})


def _result(call_id: str, text: str, *, is_error: bool) -> str:
    block = {"type": "tool_result", "tool_use_id": call_id, "is_error": is_error, "content": text}
    return json.dumps({"type": "user", "message": {"content": [block]}})


def _end(answer: str) -> str:
    return json.dumps(
        {
            "type": "result",
            "subtype": "success",
            "result": answer,
            "total_cost_usd": 0.5,
            "duration_ms": 2000,
            "modelUsage": {"m": {}},
        }
    )


def _settings(tmp_path: Path, model: str = "m") -> run.Settings:
    out = tmp_path / "o.json"
    return run.Settings("c", "a", tmp_path / "s", out, 1, 1, model, "low", 1, 1.0)


def test_a_refused_call_counts_with_its_command() -> None:
    stream = [_call("1", "git x"), _result("1", _REFUSED, is_error=True), _end("E501")]
    row = run.score("\n".join(stream), _ANSWERS)
    expect_equal((row["denied"], row["denied_commands"]), (1, ["git x"]))
    expect_equal((row["done"], row["tool_calls"], row["models"]), (True, 1, ["m"]))


def test_a_refusal_by_the_permission_system_counts() -> None:
    text = "Permission to use Bash with command git x has been denied."
    stream = [_call("1", "git x"), _result("1", text, is_error=True), _end("E501")]
    expect_equal(run.score("\n".join(stream), _ANSWERS)["denied"], 1)


@pytest.mark.parametrize(
    ("start", "version"),
    [
        pytest.param(_START, "2.2.25", id="listed"),
        pytest.param(_START.replace("context-mode", "gone"), "", id="not-listed"),
        pytest.param("", "", id="no-start-event"),
    ],
)
def test_the_score_names_the_hook_version(start: str, version: str) -> None:
    expect_equal(run.score(f"{start}\n{_end('E501')}", _ANSWERS)["hook"], version)


def test_other_errors_and_quoted_refusals_do_not_count() -> None:
    stream = [
        "not json",
        _call("1", "false"),
        _result("1", "Exit code 1", is_error=True),
        _call("2", "cat log"),
        _result("2", _REFUSED, is_error=False),
        _end("nothing found"),
    ]
    row = run.score("\n".join(stream), _ANSWERS)
    expect_equal((row["denied"], row["done"], row["valid"]), (0, False, True))


def test_a_stream_without_a_result_is_not_valid() -> None:
    row = run.score(_call("1", "ls"), _ANSWERS)
    expect_equal((row["done"], row["valid"], row["ended"]), (False, False, "no result"))


def test_a_session_gets_no_token_of_the_caller(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("GH_TOKEN", "x")
    monkeypatch.setenv("SSH_AUTH_SOCK", "x")
    monkeypatch.setenv("HOME", "/h")
    env = run.session_env(_settings(tmp_path), tmp_path)
    expect("GH_TOKEN" not in env and "SSH_AUTH_SOCK" not in env, str(sorted(env)))
    expect_equal((env["HOME"], env["GH_CONFIG_DIR"]), ("/h", str(tmp_path)))


def _run_main(tmp_path: Path, sandboxes: Path, *more: str) -> int:
    paths = ["--sandboxes", str(sandboxes), "--out", str(tmp_path / "o.json")]
    return run.main(["--commit", "c", "--arm", "a", *paths, *more])


@pytest.mark.parametrize("name", ["AGENTS.md", "CLAUDE.md", "CLAUDE.local.md"])
def test_a_sandbox_below_an_instruction_file_is_a_config_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], name: str
) -> None:
    (tmp_path / name).write_text("x", encoding="utf-8")
    expect_equal(_run_main(tmp_path, tmp_path / "deep" / "er"), run.EXIT_CONFIG)
    expect(str(tmp_path / name) in capsys.readouterr().err, "the message names the file")


def test_a_commit_of_another_branch_is_a_config_error(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(run, "git", lambda _cwd, verb, *_: {"merge-base": "b"}.get(verb, "c"))
    expect_equal(_run_main(tmp_path, tmp_path / "s"), run.EXIT_CONFIG)
    expect("not on the current branch" in capsys.readouterr().err, "the message names the cause")


def test_a_commit_that_does_not_exist_is_a_config_error(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(run, "run_process", lambda *_, **__: Done(128, "", "fatal: no"))
    expect_equal(_run_main(tmp_path, tmp_path / "s"), run.EXIT_CONFIG)
    expect("does not name a commit" in capsys.readouterr().err, "the message names the cause")


def test_an_unknown_case_is_a_config_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    more = ["--case", "git-only", "--case", "nope"]
    expect_equal(_run_main(tmp_path, tmp_path / "s", *more), run.EXIT_CONFIG)
    expect("nope" in capsys.readouterr().err, "the message names the case")


@pytest.mark.parametrize("option", ["--reps", "--workers", "--timeout"])
def test_a_count_below_one_is_a_config_error(tmp_path: Path, option: str) -> None:
    with pytest.raises(SystemExit) as stop:
        _run_main(tmp_path, tmp_path / "s", option, "0")
    expect_equal(stop.value.code, run.EXIT_CONFIG)


def test_a_clone_has_no_remote_and_ignores_commit_signing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    home, source = tmp_path / "home", tmp_path / "source"
    home.mkdir()
    signing = "[commit]\n\tgpgSign = true\n[gpg]\n\tprogram = false\n[user]\n\tsigningKey = x\n"
    (home / ".gitconfig").write_text(signing, encoding="utf-8")
    monkeypatch.setenv("HOME", str(home))
    for name in run.FIXTURE_FILES:
        (source / name).parent.mkdir(parents=True, exist_ok=True)
        (source / name).write_text("x = 1\n", encoding="utf-8")
    run.git(source, "init", "-q")
    run.git(source, "add", ".")
    who = ("-c", "user.name=t", "-c", "user.email=t@example.invalid")
    run.git(source, *who, "commit", "-q", "-m", "first")
    monkeypatch.setattr(run, "REPO", source)
    clone = tmp_path / "clone"
    run.make_sandbox(clone, run.git(source, "rev-parse", "HEAD"))
    expect_equal(run.git(clone, "remote"), "")
    expect(not (clone / ".git/objects/info/alternates").exists(), "clone owns its git objects")
    subjects = run.git(clone, "log", "--format=%s").splitlines()
    expect_equal(subjects, ["chore(validation): add a fixture line", "first"])


def test_a_failed_git_command_raises(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(run, "run_process", lambda *_, **__: Done(128, "", "fatal: no"))
    with pytest.raises(run.GitError, match="git status failed: fatal: no"):
        run.git(tmp_path, "status")


def _patched_arm(monkeypatch: pytest.MonkeyPatch, answer: str) -> list[Path]:
    clones: list[Path] = []
    stream = "\n".join([_call("1", "git x"), _result("1", _REFUSED, is_error=True), answer])
    monkeypatch.setattr(run, "git", lambda *_: "c")
    monkeypatch.setattr(run, "make_sandbox", lambda path, _commit: clones.append(path))
    monkeypatch.setattr(run, "run_session", lambda *_: run.score(stream, _ANSWERS))
    monkeypatch.setattr(run, "session_problem", lambda: "")
    monkeypatch.setattr("signal.signal", lambda *_: None)
    return clones


def test_an_arm_writes_one_row_for_each_run(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    clones = _patched_arm(monkeypatch, _end("E501"))
    more = ["--case", "body-then-sed", "--case", "git-only", "--reps", "2", "--workers", "1"]
    expect_equal(_run_main(tmp_path, tmp_path / "s", *more), run.EXIT_OK)
    report = json.loads((tmp_path / "o.json").read_text(encoding="utf-8"))
    expect_equal((len(report["rows"]), len(set(clones))), (4, 4))
    expect_equal(report["summary"]["all"]["runs_with_a_denial"], 4)
    expect_equal(report["summary"]["control"]["done"], 2)
    expect_equal(len((tmp_path / "o.jsonl").read_text(encoding="utf-8").splitlines()), 4)


def test_an_invalid_session_runs_once_more_and_fails_the_arm(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    clones = _patched_arm(monkeypatch, "")
    more = ["--case", "git-only", "--reps", "1", "--workers", "1"]
    expect_equal(_run_main(tmp_path, tmp_path / "s", *more), run.EXIT_EXTERNAL)
    expect_equal(len(set(clones)), 2)
    report = json.loads((tmp_path / "o.json").read_text(encoding="utf-8"))
    whole = report["summary"]["all"]
    expect_equal((whole["invalid"], whole["retried"]), (1, 1))


def test_a_stop_signal_starts_no_more_sessions(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    clones = _patched_arm(monkeypatch, _end("E501"))
    run.STOP.set()
    try:
        expect_equal(_run_main(tmp_path, tmp_path / "s"), run.EXIT_EXTERNAL)
    finally:
        run.STOP.clear()
    expect_equal(clones, [])


@pytest.mark.parametrize(
    ("code", "output", "diagnostic"),
    [
        (0, "2.1.357 (Claude Code)", "requires Claude Code"),
        (0, "2.1.358 (Claude Code)", ""),
        (1, "2.1.358 (Claude Code)", "requires Claude Code"),
        (0, "unknown", "requires Claude Code"),
    ],
)
def test_session_cli_must_support_the_sandbox(
    monkeypatch: pytest.MonkeyPatch, code: int, output: str, diagnostic: str
) -> None:
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(run, "run_process", lambda *_, **__: Done(code, output, ""))
    problem = run.session_problem()
    expect_equal(bool(problem), bool(diagnostic))
    expect(diagnostic in problem, problem)


def test_session_cli_requires_linux(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "platform", "darwin")
    problem = run.session_problem()
    expect("Linux Bash sandbox" in problem, problem)


@pytest.mark.parametrize("failure", [FileNotFoundError("no launcher"), TimeoutError("timed out")])
def test_session_cli_reports_probe_failure(
    monkeypatch: pytest.MonkeyPatch, failure: OSError
) -> None:
    def fail(_command: list[str], **_options: dict[str, str] | int) -> Done:
        raise failure

    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(run, "run_process", fail)
    problem = run.session_problem()
    expect(str(failure) in problem, problem)


def test_stop_during_cli_probe_prevents_sessions(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    clones = _patched_arm(monkeypatch, _end("E501"))
    handlers: dict[int, Callable[..., None]] = {}
    monkeypatch.setattr(signal, "signal", handlers.__setitem__)

    def interrupted_probe() -> str:
        handlers[signal.SIGTERM](signal.SIGTERM, None)
        return ""

    monkeypatch.setattr(run, "session_problem", interrupted_probe)
    try:
        expect_equal(_run_main(tmp_path, tmp_path / "s"), run.EXIT_EXTERNAL)
    finally:
        run.STOP.clear()
    expect_equal(clones, [])


def test_session_uses_bash_in_a_fail_closed_sandbox(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def answer(command: list[str], *, env: dict[str, str], cwd: Path, timeout: int) -> Done:
        expect_equal((cwd, timeout), (tmp_path, 1))
        expect("--dangerously-skip-permissions" not in command, "permissions remain enabled")
        expect("--strict-mcp-config" in command, "ambient MCP servers are disabled")
        expect_equal(command[command.index("--tools") + 1], "Bash")
        expect_equal(command[command.index("--allowedTools") + 1], "Bash")
        expect_equal(command[command.index("--permission-mode") + 1], "dontAsk")
        conf = json.loads(command[command.index("--settings") + 1])["sandbox"]
        expect(conf["enabled"] and conf["failIfUnavailable"], "sandbox must be available")
        expect(not conf["allowUnsandboxedCommands"], "unsandboxed fallback is disabled")
        expect_equal(conf["network"], {"allowedDomains": [], "strictAllowlist": True})
        expect_equal(conf["filesystem"]["denyRead"], ["/"])
        expect_equal(conf["filesystem"]["allowRead"][-2:], [str(cwd), env["TMPDIR"]])
        expect_equal(
            {item["name"]: item["mode"] for item in conf["credentials"]["envVars"]},
            {
                "ANTHROPIC_AUTH_TOKEN": "deny",
                "ANTHROPIC_API_KEY": "deny",
                "CLAUDE_CODE_OAUTH_TOKEN": "deny",
            },
        )
        return Done(1, f"{_START}\n{_end('E501')}", "sandbox unavailable")

    monkeypatch.setattr(run, "run_process", answer)
    row = run.run_session(_CASE, tmp_path, _settings(tmp_path))
    expect_equal((row["valid"], row["stderr"]), (False, "sandbox unavailable"))


def test_session_reports_an_unavailable_scratch_directory(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    failure = OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))

    def fail(**_options: str) -> None:
        raise failure

    monkeypatch.setattr("tempfile.TemporaryDirectory", fail)
    row = run.run_session(_CASE, tmp_path, _settings(tmp_path))
    expect_equal((row["valid"], row["ended"], row["stderr"]), (False, "launch error", str(failure)))


def test_session_fails_closed_without_its_policy(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(run, "HERE", tmp_path)
    row = run.run_session(_CASE, tmp_path, _settings(tmp_path))
    expect_equal((row["valid"], row["ended"]), (False, "launch error"))
    expect("sandbox.json" in row["stderr"], row["stderr"])


def _session(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, model: str = "m", start: str = _START
) -> tuple[bool, bool, str]:
    def answer(command: list[str], **_: str) -> Done:
        expect_equal(command[command.index("--max-budget-usd") + 1], "1.0")
        return Done(0, f"{start}\n{_end('E501')}", "late")

    monkeypatch.setattr(run, "run_process", answer)
    row = run.run_session(_CASE, tmp_path, _settings(tmp_path, model))
    return row["valid"], row["done"], row["stderr"]


def test_a_session_is_done_only_with_its_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    expect_equal(_session(monkeypatch, tmp_path), (True, False, ""))
    (tmp_path / "made.txt").write_text("x", encoding="utf-8")
    expect_equal(_session(monkeypatch, tmp_path), (True, True, ""))


def test_a_session_on_another_model_is_not_valid(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    expect_equal(_session(monkeypatch, tmp_path, "other"), (False, False, "late"))


def test_a_session_without_the_hook_is_not_valid(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    expect_equal(_session(monkeypatch, tmp_path, start=""), (False, False, "late"))


def test_a_timeout_is_not_a_valid_run(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    def slow(*_: str, **__: str) -> Done:
        message = "no result after 1 s"
        raise TimeoutError(message)

    monkeypatch.setattr(run, "run_process", slow)
    row = run.run_session(_CASE, tmp_path, _settings(tmp_path))
    expect_equal((row["valid"], row["ended"]), (False, "timeout"))
    expect_equal(row["stderr"], "no result after 1 s")


_GROUPS = {"n1": "named", "h1": "held-out", "h2": "held-out", "c1": "control"}
_BEFORE = {"n1": 1, "h1": 1, "h2": 1, "c1": 0}
_NONE = {"n1": 0, "h1": 0, "h2": 0, "c1": 0}
_WORSE = "no_held_out_or_control_regression"


def _row(name: str, case: str, rep: int, denied: int, answer: str) -> run.Row:
    return {
        **run.score(f"{_START}\n{_end(answer)}", _ANSWERS),
        "denied": denied,
        "case": case,
        "group": _GROUPS[case],
        "rep": rep,
        "commit": name[0],
        "arm": name,
        "model": "m",
        "effort": "e",
        "tries": 1,
    }


def _rows(
    name: str, denied: dict[str, int], cost: float = 1.0, answer: str = "E501"
) -> list[run.Row]:
    rows = [_row(name, case, rep, denied[case], answer) for case in denied for rep in (0, 1)]
    return [{**row, "cost_usd": cost} for row in rows]


def _baselines(denied: dict[str, int]) -> tuple[list[run.Row], list[run.Row]]:
    return _rows("a1", denied), _rows("a2", denied)


def _failed(first: list[run.Row], second: list[run.Row], last: list[run.Row]) -> set[str]:
    checks = compare.judge(first, second, last)["checks"]
    return {name for name, passed in checks.items() if not passed}


@pytest.mark.parametrize(
    ("candidate", "failed"),
    [
        pytest.param((_NONE, 1.0, "E501"), set(), id="refusals-stop"),
        pytest.param((_BEFORE, 1.0, "E501"), {"gain_above_floor"}, id="no-gain"),
        pytest.param(
            (_BEFORE | {"n1": 0}, 1.0, "E501"), {"gain_above_floor"}, id="gain-below-the-floor"
        ),
        pytest.param((_NONE | {"c1": 1}, 1.0, "E501"), {_WORSE}, id="control-gets-worse"),
        pytest.param((_NONE, 1.0, "none"), {_WORSE}, id="fewer-chores-done"),
        pytest.param((_NONE, 1.25, "E501"), set(), id="cost-at-the-limit"),
        pytest.param((_NONE, 1.26, "E501"), {"cost_ratio_in_limit"}, id="cost-grows"),
        pytest.param(
            ({"n1": 0, "h1": 0, "h2": 0}, 1.0, "E501"), {"every_case_ran"}, id="a-case-is-missing"
        ),
    ],
)
def test_the_gate_fails_for_each_reason(
    candidate: tuple[dict[str, int], float, str], failed: set[str]
) -> None:
    expect_equal(_failed(*_baselines(_BEFORE), _rows("b", *candidate)), failed)


@pytest.mark.parametrize(
    "change",
    [
        pytest.param(lambda row: {**row, "model": "other"}, id="model"),
        pytest.param(lambda row: {**row, "effort": "other"}, id="effort"),
        pytest.param(lambda row: {**row, "hook": "other"}, id="hook"),
        pytest.param(lambda row: {**row, "commit": "other"}, id="commit"),
        pytest.param(lambda row: {**row, "arm": "other"}, id="arm"),
    ],
)
def test_the_gate_fails_when_one_run_has_another_setup(
    change: Callable[[run.Row], run.Row],
) -> None:
    first, second = _baselines(_BEFORE)
    second[-1] = change(second[-1])
    expect_equal(_failed(first, second, _rows("b", _NONE)), {"same_setup"})


def test_the_gate_needs_two_baseline_arms_and_another_commit() -> None:
    first, second = _baselines(_BEFORE)
    last = _rows("b", _NONE)
    expect_equal(_failed(first, first, last), {"same_setup"})
    same: list[run.Row] = [{**row, "commit": "a"} for row in last]
    expect_equal(_failed(first, second, same), {"same_setup"})


def test_a_run_that_is_not_valid_does_not_count() -> None:
    first, second = _baselines(_BEFORE)
    broken = _rows("b", {"h1": 1}, cost=99.0)[0]
    broken["valid"] = False
    expect_equal(_failed(first, second, [*_rows("b", _NONE), broken]), set())
    second[-1]["valid"] = False
    expect_equal(_failed(first, second, _rows("b", _NONE)), {"every_case_ran"})


@pytest.mark.parametrize(("worse", "code"), [(1, compare.EXIT_FAIL), (0, 0)])
def test_one_worse_held_out_case_is_a_regression(
    capsys: pytest.CaptureFixture[str], tmp_path: Path, worse: int, code: int
) -> None:
    before = {"n1": 1, "h1": 0, "h2": 1, "c1": 0}
    arms = {"a1": before, "a2": before, "b": _NONE | {"h1": worse}}
    paths = [str(tmp_path / f"{name}.json") for name in arms]
    for name, denied in arms.items():
        text = json.dumps({"rows": _rows(name, denied)})
        (tmp_path / f"{name}.json").write_text(text, encoding="utf-8")
    expect_equal(compare.main(["--baseline", *paths[:2], "--candidate", paths[2]]), code)
    expect_equal(json.loads(capsys.readouterr().out)["regressed"], ["h1"] if worse else [])
