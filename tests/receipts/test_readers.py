"""Reading a transcript: open rules, both formats, and what gets left out."""

from __future__ import annotations

import json
import os
from typing import TYPE_CHECKING

import pytest

from scripts.receipts import (
    Budget,
    BudgetExceededError,
    TranscriptError,
    judge_turn,
    last_reply_turn,
    read_session,
)
from scripts.receipts.readers import MAX_OUTPUT_CHARS, open_transcript
from tests.lib.expectations import expect, expect_equal
from tests.receipts.transcripts import (
    CallSpec,
    Record,
    TurnSpec,
    claude_records,
    copilot_records,
    lines,
    present,
)

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.receipts.model import JsonValue

TURN: TurnSpec = {"calls": [{"run": "ls", "out": "a"}], "reply": "Done."}


def _claude(kind: str, content: JsonValue, **extra: bool) -> Record:
    return {"type": kind, "message": {"role": kind, "content": content}, **extra}


def test_open_reads_a_regular_file(tmp_path: Path) -> None:
    path = tmp_path / "t.jsonl"
    path.write_bytes(b"{}\n")

    with open_transcript(str(path)) as handle:
        expect_equal(handle.read(), b"{}\n")


@pytest.mark.parametrize("path", ["", "/no/such/file", "bad\0path"])
def test_open_refuses_a_missing_path_without_naming_it(path: str) -> None:
    with pytest.raises(TranscriptError) as error:
        open_transcript(path)

    expect("/no" not in str(error.value), "the error names the path")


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

    expect_equal([turn.reply for turn in session.turns], ["Done."])


def test_a_long_line_of_another_type_is_skipped() -> None:
    other = json.dumps({"type": "file-history", "blob": "x" * 2000}).encode()

    expect_equal(read_session([other]).turns, ())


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
def test_claude_records_outside_the_main_thread_change_nothing(record: Record) -> None:
    records = claude_records([TURN])

    session = read_session(lines([*records, record]))

    expect_equal([turn.reply for turn in session.turns], ["Done."])


@pytest.mark.parametrize(
    "extra",
    [{"agentId": "a1"}, {"data": {"content": "sub", "parentToolCallId": "c1"}}],
)
def test_copilot_agent_events_are_left_out(extra: Record) -> None:
    event: Record = {"type": "assistant.message", "data": {"content": "sub"}, **extra}

    session = read_session(lines([*copilot_records([TURN]), event]))

    expect_equal(session.turns[-1].reply, "Done.")


def test_text_before_the_last_call_is_no_part_of_the_reply() -> None:
    records = claude_records([TURN])
    records.insert(1, _claude("assistant", "Working on it."))

    expect_equal(read_session(lines(records)).turns[0].reply, "Done.")


def test_the_stop_payload_message_replaces_the_last_reply() -> None:
    session = read_session(lines(claude_records([TURN, TURN])), last_message="Newer.")

    expect_equal([turn.reply for turn in session.turns], ["Done.", "Newer."])


def test_the_last_reply_turn_skips_a_turn_with_an_open_call() -> None:
    use: Record = {
        "type": "tool_use",
        "id": "open",
        "name": "Bash",
        "input": {"command": "receipts"},
    }
    asking = [_claude("user", "go"), _claude("assistant", [use, {"type": "text", "text": "Hm."}])]

    session = read_session(lines([*claude_records([TURN]), *asking]))
    turn = last_reply_turn(session)

    expect(session.turns[-1].open_call, "the last turn has no open call")
    expect_equal(present(turn).number, 1)


def test_a_session_without_a_reply_has_no_last_reply_turn() -> None:
    expect(last_reply_turn(read_session([])) is None, "a turn without a reply")


def test_records_before_the_first_prompt_are_left_out() -> None:
    expect_equal(read_session(lines([_claude("assistant", "Hello.")])).turns, ())


def test_a_long_output_keeps_its_start_and_end() -> None:
    call: CallSpec = {"run": "x", "out": "A" + "x" * MAX_OUTPUT_CHARS + "Z"}

    (turn,) = read_session(lines(claude_records([{"calls": [call], "reply": "ok"}]))).turns

    expect(turn.calls[0].truncated, "the output is not marked truncated")
    expect_equal((turn.calls[0].output[0], turn.calls[0].output[-1]), ("A", "Z"))
    expect_equal(len(turn.calls[0].output), MAX_OUTPUT_CHARS + 1)


def test_claude_exit_codes() -> None:
    calls: list[CallSpec] = [
        {"run": "a", "out": "ok"},
        {"run": "b", "out": "Exit code 3\nbad", "ok": False},
        {"run": "c", "out": "refused by the user", "ok": False},
    ]

    (turn,) = read_session(lines(claude_records([{"calls": calls, "reply": "ok"}]))).turns

    expect_equal(
        [(call.success, call.exit_code) for call in turn.calls],
        [
            (True, 0),
            (False, 3),
            (False, None),
        ],
    )


@pytest.mark.parametrize(
    ("output", "path"),
    [
        (
            "Command running in background with ID: b1. "
            "Output is being written to: /tmp/b1.output. You will be notified.",
            "/tmp/b1.output",
        ),
        (
            "Command did not complete within its 120s timeout (ID: b1). "
            "Output is being written to: /tmp/b1.output",
            "/tmp/b1.output",
        ),
        ("note\nCommand running in background. Output is being written to: /tmp/x", ""),
        ("Command running in background with ID: b1.", ""),
    ],
)
def test_the_result_text_names_the_log_of_a_background_command(output: str, path: str) -> None:
    records = claude_records([{"calls": [{"run": "pytest", "out": output}], "reply": "k"}])

    (turn,) = read_session(lines(records)).turns

    expect_equal(turn.calls[0].log_path, path)


def test_a_log_of_an_unfinished_background_command_proves_nothing() -> None:
    note = "Command running in background with ID: b1. Output is being written to: /tmp/b1.output."
    calls: list[CallSpec] = [
        {"run": "(pytest -q && npx jest) > t.log 2>&1", "out": note},
        {"run": "tail -5 t.log", "out": "5 passed in 1.00s"},
    ]
    session = read_session(lines(claude_records([{"calls": calls, "reply": "All tests pass."}])))

    (stamp,) = judge_turn(session, present(last_reply_turn(session)))

    expect_equal(stamp.verdict, "no receipt")


def test_claude_write_results_give_the_changed_path() -> None:
    records = claude_records(
        [{"calls": [{"tool": "Write", "args": {}, "out": "ok"}], "reply": "k"}]
    )
    records[2]["toolUseResult"] = {"filePath": "/work/repo/a.py", "type": "create"}

    (turn,) = read_session(lines(records)).turns

    expect_equal(turn.calls[0].changed, ("/work/repo/a.py",))
    expect_equal(turn.calls[0].created, ("/work/repo/a.py",))


def test_a_stream_over_the_byte_cap_stops() -> None:
    with pytest.raises(BudgetExceededError):
        read_session(lines(claude_records([TURN])), max_bytes=10)


def test_a_passed_deadline_stops_the_read() -> None:
    ticks = iter([0.0, 6.0])

    with pytest.raises(BudgetExceededError):
        read_session(lines(claude_records([TURN])), budget=Budget(5, clock=lambda: next(ticks)))
