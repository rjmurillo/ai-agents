"""Tests for the session, the refusal text, and the cases in ``evals/whole_file_read``."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING
from unittest.mock import Mock

import pytest

from evals.deny_rule_batching import run as runner
from evals.whole_file_read import run
from scripts.recheck.tools import Done
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from pathlib import Path

_READ_LIMIT = 16384
_REFUSAL = "PreToolUse:Read hook error: context-mode: 19559 B file, over the one-read limit."
_OTHER_ERROR = "Blocked by security policy: matches deny pattern Bash(git commit * -n *)"
_CASE: runner.Case = {"id": "a", "group": "named", "prompt": "p", "answer": [r"\bmain\b"]}


def _stream(error: str, plugin: str = "context-mode") -> str:
    call = {"type": "tool_use", "id": "1", "name": "Read", "input": {"file_path": "/a.py"}}
    answer = {"type": "tool_result", "tool_use_id": "1", "is_error": True, "content": error}
    events = [
        {"type": "system", "subtype": "init", "plugins": [{"name": plugin, "version": "2"}]},
        {"type": "assistant", "message": {"content": [call]}},
        {"type": "user", "message": {"content": [answer]}},
        {
            "type": "result",
            "subtype": "success",
            "result": "main, exit code: 2",
            "modelUsage": {"m": {}},
        },
    ]
    return "\n".join(json.dumps(event) for event in events)


def _settings(tmp_path: Path) -> runner.Settings:
    return runner.Settings("c", "a", tmp_path / "s", tmp_path / "o.json", 1, 1, "m", "low", 1, 1.0)


def _arm(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, stream: str) -> tuple[int, runner.Row]:
    monkeypatch.setattr(run, "run_process", lambda *_, **__: Done(0, stream, "late"))
    monkeypatch.setattr(runner, "git", lambda *_: "c")
    monkeypatch.setattr(runner, "make_sandbox", lambda *_: None)
    monkeypatch.setattr(runner, "session_problem", lambda: "")
    monkeypatch.setattr("signal.signal", lambda *_: None)
    options = ["--commit", "c", "--arm", "a", "--model", "m"]
    options += ["--case", "small-file", "--reps", "1"]
    paths = ["--sandboxes", str(tmp_path / "s"), "--out", str(tmp_path / "o.json")]
    code = run.main([*options, *paths])
    row: runner.Row = json.loads((tmp_path / "o.json").read_text(encoding="utf-8"))["rows"][0]
    return code, row


@pytest.mark.parametrize(("error", "denied"), [(_REFUSAL, 1), (_OTHER_ERROR, 0)])
def test_an_arm_counts_only_the_refusal_of_a_whole_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, error: str, denied: int
) -> None:
    code, row = _arm(monkeypatch, tmp_path, _stream(error))
    expect_equal((code, row["case"], row["denied"]), (runner.EXIT_OK, "small-file", denied))
    expect_equal((row["done"], row["valid"], row["stderr"]), (True, True, ""))


def test_a_session_without_the_hook_fails_the_arm(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    code, row = _arm(monkeypatch, tmp_path, _stream(_REFUSAL, plugin="other"))
    expect_equal((code, row["valid"], row["stderr"]), (runner.EXIT_EXTERNAL, False, "late"))


def test_the_shared_runner_keeps_its_own_settings_after_an_arm(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    before = (runner.HERE, runner.DENIED, runner.run_session)
    _arm(monkeypatch, tmp_path, _stream(_REFUSAL))
    expect_equal((runner.HERE, runner.DENIED, runner.run_session), before)


def test_a_session_has_only_read_only_tools(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    process = Mock(return_value=Done(0, _stream(_REFUSAL), ""))
    monkeypatch.setattr(run, "run_process", process)
    run.run_session(_CASE, tmp_path, _settings(tmp_path))
    seen: list[str] = process.call_args.args[0]
    given = {name: seen[seen.index(name) + 1] for name in ("--tools", "--allowedTools")}
    expect_equal(set(given.values()), {"Read,Grep,Glob,Agent"})
    expect_equal(seen[seen.index("--permission-mode") + 1], "dontAsk")
    expect("--dangerously-skip-permissions" not in seen, "the session keeps its permission checks")


def test_a_session_with_a_failed_exit_is_not_valid(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(run, "run_process", lambda *_, **__: Done(1, _stream(_REFUSAL), "late"))
    row = run.run_session(_CASE, tmp_path, _settings(tmp_path))
    expect_equal((row["valid"], row["stderr"]), (False, "late"))


def test_a_timeout_is_not_a_valid_run(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    slow = Mock(side_effect=TimeoutError("no result after 1 s"))
    monkeypatch.setattr(run, "run_process", slow)
    row = run.run_session(_CASE, tmp_path, _settings(tmp_path))
    expect_equal((row["valid"], row["ended"]), (False, "timeout"))
    expect_equal(row["stderr"], "no result after 1 s")


def test_each_gain_case_asks_for_a_file_over_the_limit() -> None:
    source = json.loads((run.HERE / "cases.json").read_text(encoding="utf-8"))
    for case in source["cases"]:
        name = next(word.rstrip(".,") for word in case["prompt"].split() if "/" in word)
        large = (runner.REPO / name).stat().st_size > _READ_LIMIT
        expect(large or case["group"] == "control", f"{case['id']} needs a file over the limit")
