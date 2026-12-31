"""Build commands with thousands of words are judged in bounded time (REQ-050 AC-7)."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

import pytest

from scripts.receipts import judge_turn, last_reply_turn, read_session
from tests.lib.expectations import expect, expect_equal
from tests.receipts.transcripts import claude_records, lines, present

if TYPE_CHECKING:
    from tests.receipts.transcripts import CallSpec, TurnSpec

WORDS = 9_500
CALLS = 25
CLAIMS = 50
JUDGE_SECONDS = 3.0


@pytest.mark.parametrize("command", ["turbo a", "npm a", "make a", "gradle -k", "docker a"])
def test_long_build_commands_are_judged_in_bounded_time(command: str) -> None:
    """Many claims read the same long commands, and each command is read once."""
    program, word = command.split()
    call: CallSpec = {"run": " ".join([program, *[word] * WORDS])[:19_000], "out": "ok"}
    reply = "\n\n".join(["The build passes."] * CLAIMS)
    turn: TurnSpec = {"calls": [call] * CALLS, "reply": reply}
    session = read_session(lines(claude_records([turn])))
    start = time.perf_counter()
    stamps = judge_turn(session, present(last_reply_turn(session)))
    seconds = time.perf_counter() - start
    expect_equal(len(stamps), CLAIMS)
    expect(seconds < JUDGE_SECONDS, f"{command} took {seconds:.1f} s")
