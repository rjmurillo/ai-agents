#!/usr/bin/env python3
"""Print every receipt stamp for one reply of a session.

Usage:
    receipts_report.py [--transcript PATH] [--turn N]

Without ``--transcript`` the script reads the current Claude Code session. It
finds the file from ``CLAUDE_CODE_SESSION_ID`` below ``CLAUDE_CONFIG_DIR``, or
below ``~/.claude``. Copilot CLI sessions need the path of ``events.jsonl``.
Without ``--turn`` it judges the last finished reply, not the turn that runs
this script.

EXIT CODES (ADR-035):
    0 - Stamps printed, or the reply holds no claim
    2 - Bad input: turn out of range, no session to read, or a transcript that is
        missing, unreadable, or over the size limit
    3 - The time limit ended the work

Stdlib only, plus this plugin's own ``lib/``. It writes no file.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path
from typing import TYPE_CHECKING

# ADR-047 keeps this bootstrap inline because imports need sys.path first.
# The skill directory sits at <plugin root>/skills/receipts/scripts/. This file's own
# plugin comes first, so the root of another plugin in the environment cannot hide the
# engine. That root serves a script that was copied out of its plugin.
sys.path.insert(
    0,
    str(
        Path(
            os.environ.get("COPILOT_PLUGIN_ROOT")
            or os.environ.get("CLAUDE_PLUGIN_ROOT")
            or Path(__file__).resolve().parents[3]
        )
        / "lib"
    ),
)
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))

from receipts import (
    Budget,
    BudgetExceededError,
    Session,
    TranscriptError,
    Turn,
    judge_turn,
    last_reply_turn,
    read_session,
    stamp_lines,
)
from receipts.budget import TIME
from receipts.readers import open_transcript

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

DEADLINE_SECONDS = 60.0
_SESSION_ID = re.compile(r"[A-Za-z0-9-]{8,64}")


class UsageError(Exception):
    """The arguments or the environment name no reply to judge."""

    def __init__(self, problem: str, *, needs_path: bool = False) -> None:
        super().__init__(f"{problem}. Pass --transcript PATH" if needs_path else problem)


def current_transcript(env: Mapping[str, str], home: Path) -> Path:
    """The transcript of the Claude Code session that runs this script.

    Returns:
        The path of the session's JSONL file.

    Raises:
        UsageError: The environment names no session, or no file holds it.
    """
    session_id = env.get("CLAUDE_CODE_SESSION_ID", "")
    if not _SESSION_ID.fullmatch(session_id):
        message = "no current Claude Code session found"
        raise UsageError(message, needs_path=True)
    root = Path(env.get("CLAUDE_CONFIG_DIR") or home / ".claude") / "projects"
    found = sorted(root.glob(f"*/{session_id}.jsonl"))
    if not found:
        message = "no transcript found for this session"
        raise UsageError(message, needs_path=True)
    return found[0]


def select_turn(session: Session, number: int | None) -> Turn:
    """Turn ``number``, or the last finished reply.

    Returns:
        The turn to judge.

    Raises:
        UsageError: The number is out of range, or no reply is finished.
    """
    if number is None:
        turn = last_reply_turn(session)
        if turn is not None:
            return turn
        message = "the session holds no finished reply"
        raise UsageError(message)
    if 1 <= number <= len(session.turns):
        return session.turns[number - 1]
    message = f"--turn {number} is out of range. The session has {len(session.turns)}"
    raise UsageError(message)


def report(path: Path, number: int | None) -> list[str]:
    """The heading and one line per stamp.

    Returns:
        The lines to print.
    """
    budget = Budget(DEADLINE_SECONDS)
    with open_transcript(str(path)) as handle:
        session = read_session(handle, budget=budget)
    turn = select_turn(session, number)
    lines = stamp_lines(judge_turn(session, turn, budget))
    heading = f"Turn {turn.number} of {len(session.turns)}: {len(lines)} claims checked."
    return [heading, *(f"- {line}" for line in lines)]


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point.

    Returns:
        The exit code from the module docstring.
    """
    parser = argparse.ArgumentParser(description="Print the receipt stamps for one reply.")
    parser.add_argument("--transcript", type=Path, help="Claude Code or Copilot CLI JSONL file")
    parser.add_argument("--turn", type=int, help="turn number, counted from 1")
    args = parser.parse_args(argv)
    try:
        path = args.transcript or current_transcript(os.environ, Path.home())
        print("\n".join(report(path, args.turn)))
    except (UsageError, TranscriptError) as error:
        print(f"receipts: {error}", file=sys.stderr)
        return 2
    except BudgetExceededError as error:
        print(f"receipts: over the {error} budget", file=sys.stderr)
        return 3 if error.limit == TIME else 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
