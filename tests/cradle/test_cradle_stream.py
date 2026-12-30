"""Tests for reading a worker copy's stream into actions."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from scripts.cradle.stream import EVIDENCE_CHARS, OUTPUT_CHARS, read_transcript
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from scripts.cradle.record import Record
    from scripts.friction_judge.schema import JsonValue


def encode(*events: JsonValue) -> bytes:
    return b"".join(json.dumps(event, ensure_ascii=False).encode() + b"\n" for event in events)


def call(tool: str, given: JsonValue, key: str = "t1", parent: str | None = None) -> Record:
    block = {"type": "tool_use", "id": key, "name": tool, "input": given}
    return {"type": "assistant", "parent_tool_use_id": parent, "message": {"content": [block]}}


def answer(content: JsonValue, key: str = "t1", *, is_error: bool = False) -> Record:
    block = {
        "type": "tool_result",
        "tool_use_id": key,
        "content": content,
        "is_error": is_error,
    }
    return {"type": "user", "message": {"content": [block]}}


@pytest.mark.parametrize(
    ("name", "want"),
    [("claude-haiku-5-5", "claude-haiku-5-5"), (None, None), ("", None), (7, None)],
)
def test_a_call_names_the_model_that_made_it(name: JsonValue, want: str | None) -> None:
    event = call("Read", {})
    event["message"]["model"] = name
    expect_equal(read_transcript(encode(event)).actions[0]["model"], want)


def one_action(tool: str, content: JsonValue, *, is_error: bool = False) -> Record:
    events = call(tool, {"command": "x"}), answer(content, is_error=is_error)
    return read_transcript(encode(*events)).actions[0]


@pytest.mark.parametrize(
    ("tool", "content", "is_error", "want"),
    [
        ("Bash", "fine", False, (0, "inferred", "none")),
        ("Bash", "Exit code 128\nfatal", True, (128, "reported", "none")),
        ("Bash", "Command timed out", True, (None, "unknown", "none")),
        ("Read", "text", False, (None, "not_applicable", "none")),
        ("Bash", "Exit code 1\ncradle: denied: gh pr create", True, (1, "reported", "github")),
        ("Bash", "curl: (6) Could not resolve host: x", False, (0, "inferred", "network")),
        ("Bash", "Exit code 1\nRead-only file system", True, (1, "reported", "filesystem")),
        ("Read", "docs say: Could not resolve host", False, (None, "not_applicable", "none")),
        ("Bash", "Permission to use Bash was denied", True, (None, "unknown", "permissions")),
    ],
)
def test_exit_codes_and_denials(
    tool: str, content: str, *, is_error: bool, want: tuple[int | None, str, str]
) -> None:
    action = one_action(tool, content, is_error=is_error)
    found = action["exit_code"], action["exit_code_source"], action["denied_by"]
    expect_equal(found, want)
    expect_equal(action["denied"], want[2] != "none")


def test_a_search_for_tools_keeps_the_names_it_found() -> None:
    found: JsonValue = [{"type": "tool_reference", "tool_name": name} for name in ("A", "B")]
    expect_equal(one_action("ToolSearch", found)["output"], "A\nB")


def test_a_picture_shows_that_the_tool_answered() -> None:
    expect_equal(one_action("Read", [{"type": "image", "source": {}}])["output"], "[image]")
    expect_equal(one_action("Read", [{"type": "text", "text": ""}])["output"], "[empty]")
    # The worker writes the stream, so a type can be anything.
    expect_equal(one_action("Read", [{"type": ["x"]}, {"text": "y"}])["output"], "[['x']]\ny")


def test_an_empty_answer_differs_from_no_answer() -> None:
    events = call("Read", {}), call("Read", {}, "t2"), answer("", "t2"), call("Bash", {}, "t3")
    found = read_transcript(encode(*events, answer("", "t3"))).actions
    # The exit code already shows that a command ended.
    expect_equal(
        [(a["output"], a["exit_code"]) for a in found], [("", None), ("[empty]", None), ("", 0)]
    )
    # An empty error shows by its flag, and the Forge reads its text as it is.
    expect_equal(one_action("Read", "", is_error=True)["output"], "")


def test_a_call_with_no_answer_or_in_the_background_has_no_exit_code() -> None:
    background = call("Bash", {"command": "x", "run_in_background": True}, "t2")
    events = call("Bash", {"command": "x"}), background, answer("started", "t2")
    sources = [a["exit_code_source"] for a in read_transcript(encode(*events)).actions]
    expect_equal(sources, ["unknown", "unknown"])


def test_a_command_that_moved_to_the_background_has_no_exit_code() -> None:
    moved = "Command did not complete within 600s and was moved to the background with ID b1."
    action = one_action("Bash", moved)
    expect_equal((action["exit_code"], action["exit_code_source"]), (None, "unknown"))


def test_a_denial_shows_the_line_that_proves_it() -> None:
    line = "curl: (6) Could not resolve host: x"
    expect_equal(one_action("Bash", f"start\n{line}\nend")["denied_evidence"], line)
    expect_equal(one_action("Bash", "fine")["denied_evidence"], "")
    long = one_action("Bash", f"{line} {'y' * 9000}")["denied_evidence"]
    expect_equal((long.startswith(line), len(long)), (True, EVIDENCE_CHARS))


def test_output_that_the_harness_saved_elsewhere_counts_as_cut() -> None:
    saved = one_action("Bash", "<persisted-output>\nOutput too large. Full output saved to: /x")
    expect_equal(saved["output_truncated"], expected=True)
    expect_equal(one_action("Bash", "fine")["output_truncated"], expected=False)


def test_a_cut_stream_keeps_every_whole_event() -> None:
    raw = encode({"type": "system", "subtype": "init", "tools": ["Bash"]}, call("Bash", {}))
    script = read_transcript(raw + raw[: len(raw) // 3])
    expect_equal((len(script.actions), script.start["tools"], script.result), (1, ["Bash"], {}))


def test_a_line_separator_in_output_does_not_split_an_event() -> None:
    expect_equal(one_action("Bash", "a\u2028b\u0085c")["output"], "a\u2028b\u0085c")


def test_a_subagent_action_names_the_call_that_started_it() -> None:
    events = call("Task", {}, "t1"), call("Bash", {}, "t2", parent="t1")
    actors = [a["actor"] for a in read_transcript(encode(*events)).actions]
    expect_equal(actors, ["main", "t1"])


def test_long_output_keeps_both_ends_and_says_so() -> None:
    action = one_action("Bash", [{"type": "text", "text": "s" + "x" * OUTPUT_CHARS + "e"}])
    expect(action["output_truncated"], "the cut is not marked")
    expect_equal((action["output"][0], action["output"][-1]), ("s", "e"))


def test_a_compaction_is_placed_between_actions() -> None:
    mark: Record = {"type": "system", "subtype": "compact_boundary"}
    details: Record = {"compact_metadata": {"trigger": "auto", "pre_tokens": 9}}
    script = read_transcript(encode(call("Bash", {}), mark | details, mark))
    expect_equal(
        script.compactions,
        [
            {"before_action": 1, "trigger": "auto", "tokens_before": 9},
            {"before_action": 1, "trigger": "unknown", "tokens_before": None},
        ],
    )


@pytest.mark.parametrize("raw", [b"", b"\xff\n", b"[1]\n3\nnull\n", encode({"type": "assistant"})])
def test_junk_is_an_empty_transcript(raw: bytes) -> None:
    script = read_transcript(raw)
    expect_equal((script.actions, script.result, script.last_text), ([], {}, ""))
