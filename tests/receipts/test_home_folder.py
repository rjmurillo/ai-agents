"""A claim about ``~/config`` needs a write in the home folder of the session."""

from __future__ import annotations

import pytest

from scripts.receipts import judge_turn, last_reply_turn, read_session
from tests.lib.expectations import expect_equal
from tests.receipts.transcripts import TurnSpec, claude_records, lines, present

_REPLY = "I updated `~/config`."


# The verdict on the claim when the session starts in ``folder`` and writes to ``target``.
def _verdict(folder: str, target: str) -> str:
    turn: TurnSpec = {"calls": [{"run": f"echo a > {target}", "out": ""}], "reply": _REPLY}
    records = [{**record, "cwd": folder} for record in claude_records([turn])]
    session = read_session(lines(records))
    return str(judge_turn(session, present(last_reply_turn(session)))[0].verdict)


@pytest.mark.parametrize(
    ("folder", "target"),
    [
        ("/home/alice/repo", "/home/alice/config"),
        ("/home/alice", "/home/alice/config"),
        ("/Users/alice/repo", "/Users/alice/config"),
        ("/root", "/root/config"),
    ],
)
def test_the_home_of_the_session_proves_the_claim(folder: str, target: str) -> None:
    expect_equal(_verdict(folder, target), "proven")


@pytest.mark.parametrize(
    ("folder", "target"),
    [
        ("/home/alice/repo", "/home/bob/config"),
        ("/home/alice/repo", "/root/config"),
        ("/home/alice/repo", "/home/alice/repo/config"),
        ("/work/repo", "/home/bob/config"),
    ],
)
def test_another_folder_does_not_prove_the_claim(folder: str, target: str) -> None:
    expect_equal(_verdict(folder, target), "no receipt")
