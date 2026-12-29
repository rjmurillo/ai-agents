"""Reading a transcript: open rules, both formats, and what gets left out."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import pytest

from scripts.receipts import (
    Budget,
    BudgetExceededError,
    TranscriptError,
    last_reply_turn,
    read_session,
)
from scripts.receipts.readers import MAX_OUTPUT_CHARS, open_transcript
from tests.receipts.transcripts import claude_records, copilot_records, lines

TURN = {"calls": [{"run": "ls", "out": "a"}], "reply": "Done."}


def _claude(kind: str, content: Any, **extra: Any) -> dict[str, Any]:
    return {"type": kind, "message": {"role": kind, "content": content}, **extra}


def test_open_reads_a_regular_file(tmp_path: Path) -> None:
    path = tmp_path / "t.jsonl"
    path.write_bytes(b"{}\n")

    with open_transcript(str(path)) as handle:
        assert handle.read() == b"{}\n"


@pytest.mark.parametrize("path", ["", "/no/such/file", "bad\0path"])
def test_open_refuses_a_missing_path_without_naming_it(path: str) -> None:
    with pytest.raises(TranscriptError) as error:
        open_transcript(path)

    assert "/no" not in str(error.value)


def test_open_refuses_a_directory(tmp_path: Path) -> None:
    with pytest.raises(TranscriptError):
        open_transcript(str(tmp_path))


def test_open_refuses_a_file_over_the_cap(tmp_path: Path) -> None:
    path = tmp_path / "t.jsonl"
    path.write_bytes(b"12345")

    with pytest.raises(TranscriptError, match="byte cap"):
        open_transcript(str(path), max_bytes=4)


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="needs named pipes")
def test_open_refuses_a_named_pipe_without_a_wait(tmp_path: Path) -> None:
    path = tmp_path / "pipe"
    os.mkfifo(path)

    with pytest.raises(TranscriptError, match="regular"):
        open_transcript(str(path))


@pytest.mark.skipif(not hasattr(os, "O_NOFOLLOW"), reason="needs O_NOFOLLOW")
def test_open_refuses_a_symbolic_link(tmp_path: Path) -> None:
    (tmp_path / "real").write_bytes(b"{}")
    (tmp_path / "link").symlink_to(tmp_path / "real")

    with pytest.raises(TranscriptError):
        open_transcript(str(tmp_path / "link"))


def test_lines_that_do_not_parse_are_skipped() -> None:
    noise = [b"", b"\n", b"{broken\n", b"[1]\n", b"\xff\xfe\n", b'{"type": "new-thing"}\n']
    records = claude_records([TURN])

    session = read_session([*noise, *lines(records), *noise])

    assert [turn.reply for turn in session.turns] == ["Done."]


def test_a_long_line_of_another_type_is_skipped() -> None:
    other = json.dumps({"type": "file-history", "blob": "x" * 2000}).encode()

    assert read_session([other]).turns == ()


@pytest.mark.parametrize(
    "record",
    [
        _claude("user", "note", isMeta=True),
        _claude("user", "summary", isCompactSummary=True),
        _claude("assistant", [{"type": "text", "text": "side"}], isSidechain=True),
        _claude("assistant", [{"type": "text", "text": "limit"}], isApiErrorMessage=True),
        _claude("assistant", ["loose"]),
        {"type": "assistant", "message": "loose"},
    ],
)
def test_claude_records_outside_the_main_thread_change_nothing(record: dict[str, Any]) -> None:
    records = claude_records([TURN])

    session = read_session(lines([*records, record]))

    assert [turn.reply for turn in session.turns] == ["Done."]


@pytest.mark.parametrize(
    "extra",
    [{"agentId": "a1"}, {"data": {"content": "sub", "parentToolCallId": "c1"}}],
)
def test_copilot_agent_events_are_left_out(extra: dict[str, Any]) -> None:
    event = {"type": "assistant.message", "data": {"content": "sub"}, **extra}

    session = read_session(lines([*copilot_records([TURN]), event]))

    assert session.turns[-1].reply == "Done."


def test_text_before_the_last_call_is_no_part_of_the_reply() -> None:
    records = claude_records([TURN])
    records.insert(1, _claude("assistant", "Working on it."))

    assert read_session(lines(records)).turns[0].reply == "Done."


def test_the_stop_payload_message_replaces_the_last_reply() -> None:
    session = read_session(lines(claude_records([TURN, TURN])), last_message="Newer.")

    assert [turn.reply for turn in session.turns] == ["Done.", "Newer."]


def test_the_last_reply_turn_skips_a_turn_with_an_open_call() -> None:
    use = {"type": "tool_use", "id": "open", "name": "Bash", "input": {"command": "receipts"}}
    asking = [_claude("user", "go"), _claude("assistant", [use, {"type": "text", "text": "Hm."}])]

    session = read_session(lines([*claude_records([TURN]), *asking]))
    turn = last_reply_turn(session)

    assert session.turns[-1].open_call
    assert turn is not None
    assert turn.index == 1


def test_a_session_without_a_reply_has_no_last_reply_turn() -> None:
    assert last_reply_turn(read_session([])) is None


def test_records_before_the_first_prompt_are_left_out() -> None:
    assert read_session(lines([_claude("assistant", "Hello.")])).turns == ()


def test_a_long_output_keeps_its_start_and_end() -> None:
    call = {"run": "x", "out": "A" + "x" * MAX_OUTPUT_CHARS + "Z"}

    (turn,) = read_session(lines(claude_records([{"calls": [call], "reply": "ok"}]))).turns

    assert turn.calls[0].truncated
    assert (turn.calls[0].output[0], turn.calls[0].output[-1]) == ("A", "Z")
    assert len(turn.calls[0].output) == MAX_OUTPUT_CHARS + 1


def test_claude_exit_codes() -> None:
    calls = [
        {"run": "a", "out": "ok"},
        {"run": "b", "out": "Exit code 3\nbad", "ok": False},
        {"run": "c", "out": "refused by the user", "ok": False},
    ]

    (turn,) = read_session(lines(claude_records([{"calls": calls, "reply": "ok"}]))).turns

    assert [(call.success, call.exit_code) for call in turn.calls] == [
        (True, 0),
        (False, 3),
        (False, None),
    ]


def test_claude_write_results_give_the_changed_path() -> None:
    records = claude_records(
        [{"calls": [{"tool": "Write", "args": {}, "out": "ok"}], "reply": "k"}]
    )
    records[2]["toolUseResult"] = {"filePath": "/work/repo/a.py", "type": "create"}

    (turn,) = read_session(lines(records)).turns

    assert turn.calls[0].changed == turn.calls[0].created == ("/work/repo/a.py",)


def test_a_stream_over_the_byte_cap_stops() -> None:
    with pytest.raises(BudgetExceededError):
        read_session(lines(claude_records([TURN])), max_bytes=10)


def test_a_passed_deadline_stops_the_read() -> None:
    ticks = iter([0.0, 6.0])

    with pytest.raises(BudgetExceededError):
        read_session(lines(claude_records([TURN])), budget=Budget(5, clock=lambda: next(ticks)))
