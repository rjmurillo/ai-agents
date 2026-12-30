"""Tests for the scorer, the guards, and the gate in ``evals/deny_rule_batching``."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from evals.deny_rule_batching import compare, run
from scripts.recheck.tools import Done
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from pathlib import Path

_ANSWERS = [r"\bE501\b"]
_REFUSED = "Blocked by security policy: matches deny pattern Bash(git commit * -n *)"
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


def test_a_sandbox_inside_a_checkout_is_a_config_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "AGENTS.md").write_text("x", encoding="utf-8")
    expect_equal(_run_main(tmp_path, tmp_path / "deep" / "er"), run.EXIT_CONFIG)
    expect("inside a checkout" in capsys.readouterr().err, "the message names the cause")


def test_a_commit_of_another_branch_is_a_config_error(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(run, "git", lambda _cwd, verb, *_: {"merge-base": "b"}.get(verb, "c"))
    expect_equal(_run_main(tmp_path, tmp_path / "s"), run.EXIT_CONFIG)
    expect("not on the current branch" in capsys.readouterr().err, "the message names the cause")


def test_an_unknown_case_is_a_config_error(tmp_path: Path) -> None:
    expect_equal(_run_main(tmp_path, tmp_path / "s", "--case", "nope"), run.EXIT_CONFIG)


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
    expect_equal(report["summary"]["all"]["invalid"], 1)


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


def _session(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, model: str = "m"
) -> tuple[bool, bool, str]:
    monkeypatch.setattr(run, "run_process", lambda *_, **__: Done(0, _end("E501"), "late"))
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


def _arm(path: Path, denied: dict[str, int], cost: float = 1.0, answer: str = "E501") -> str:
    rows = []
    for case, count in denied.items():
        row = run.score(_end(answer), _ANSWERS)
        row["denied"], row["cost_usd"] = count, cost
        rows += [row | {"case": case, "group": _GROUPS[case]}] * 2
    path.write_text(json.dumps({"rows": rows}), encoding="utf-8")
    return str(path)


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
        pytest.param((_NONE, 1.3, "E501"), {"cost_ratio_in_limit"}, id="cost-grows"),
        pytest.param(
            ({"n1": 0, "h1": 0, "h2": 0}, 1.0, "E501"), {"every_case_ran"}, id="a-case-is-missing"
        ),
    ],
)
def test_the_gate_fails_for_each_reason(
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    candidate: tuple[dict[str, int], float, str],
    failed: set[str],
) -> None:
    baseline = [_arm(tmp_path / name, _BEFORE) for name in ("a1.json", "a2.json")]
    last = _arm(tmp_path / "b.json", *candidate)
    code = compare.main(["--baseline", *baseline, "--candidate", last])
    checks = json.loads(capsys.readouterr().out)["checks"]
    expect_equal({name for name, passed in checks.items() if not passed}, failed)
    expect_equal(code, compare.EXIT_FAIL if failed else 0)


def test_one_worse_held_out_case_is_a_regression(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    baseline = [_arm(tmp_path / name, _BEFORE | {"h1": 0}) for name in ("a1.json", "a2.json")]
    last = _arm(tmp_path / "b.json", _NONE | {"h1": 1})
    expect_equal(compare.main(["--baseline", *baseline, "--candidate", last]), compare.EXIT_FAIL)
    expect_equal(json.loads(capsys.readouterr().out)["regressed"], ["h1"])
