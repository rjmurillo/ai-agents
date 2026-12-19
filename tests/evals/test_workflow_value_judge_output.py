"""Tests for wv_judge.py: reading the judge output and building the judge command.

No live call, no network.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import wv_judge as judge
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from evals.workflow_value.wv_types import Doc, Json

from tests.evals.workflow_value_judge_support import MODEL


def _out(result: str, usage: Doc | None = None, **extra: Json) -> str:
    data = {"is_error": False, "modelUsage": usage or {MODEL: {}}, "result": result, **extra}
    return json.dumps(data)


def test_good_reply_is_accepted() -> None:
    stdout = _out('{"items": {"a": true, "b": false}}')
    verify_equal(judge.read_judge_output(stdout, MODEL, ["a", "b"]), ({"a": True, "b": False}, ""))


def test_foreign_model_in_usage_is_rejected() -> None:
    stdout = _out('{"items": {"a": true}}', {MODEL: {}, "claude-sonnet-5-5": {}})
    items, fault = judge.read_judge_output(stdout, MODEL, ["a"])
    verify(items is None)
    verify_equal(fault, f"judge served by {['claude-opus-5-5', 'claude-sonnet-5-5']}, not {MODEL}")


def test_only_a_foreign_model_is_rejected() -> None:
    stdout = _out('{"items": {"a": true}}', {"gpt-6.2-sol": {}})
    items, fault = judge.read_judge_output(stdout, MODEL, ["a"])
    verify(items is None)
    verify("gpt-6.2-sol" in fault)


def test_error_flag_is_rejected() -> None:
    stdout = _out('{"items": {"a": true}}', is_error=True)
    items, fault = judge.read_judge_output(stdout, MODEL, ["a"])
    verify(items is None)
    verify(fault.startswith("judge call failed"))


def test_non_json_stdout_is_rejected() -> None:
    verify_equal(judge.read_judge_output("oops", MODEL, ["a"]), (None, "judge output is not JSON"))


def test_unusable_reply_text_is_rejected() -> None:
    items, fault = judge.read_judge_output(_out("no json here"), MODEL, ["a"])
    verify(items is None)
    verify_equal(fault, "judge reply is not the required JSON object")


def test_notes_are_read_and_cut_to_600_characters() -> None:
    reply = json.dumps({"items": {}, "notes": "n" * 700})
    verify_equal(judge.reply_notes(json.dumps({"result": f"ok {reply}"})), "n" * 600)


@pytest.mark.parametrize("stdout", ["oops", "[1]", '{"result": "none"}', '{"result": "{}"}'])
def test_unusable_output_gives_empty_notes(stdout: str) -> None:
    verify_equal(judge.reply_notes(stdout), "")


def test_model_effort_empty_tools_and_system_text() -> None:
    argv = judge.judge_argv(MODEL, "high")
    verify_equal(argv[:3], ["claude", "-p", "--output-format"])
    verify_equal(argv[argv.index("--model") + 1], MODEL)
    verify_equal(argv[argv.index("--effort") + 1], "high")
    verify_equal(argv[argv.index("--tools") + 1], "")
    system = argv[argv.index("--system-prompt") + 1]
    verify(system.startswith("You grade one deliverable"))
    verify("DELIVERABLE markers" in system)
    verify("--no-session-persistence" in argv)
    verify_equal(argv[argv.index("--mcp-config") + 1], '{"mcpServers":{}}')
