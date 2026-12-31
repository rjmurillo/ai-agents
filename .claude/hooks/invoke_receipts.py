#!/usr/bin/env python3
"""Show the user which claims of the last reply a tool result settles.

Hook Type: Stop (advisory, fail-open, Claude Code only)
Exit Codes:
    0 = always. The hook never emits a decision, so it cannot block a stop.

Customer value: a claim that a tool result contradicts shows up at once, and a
proven claim names its call. Off: AI_AGENTS_RECEIPTS=0 or AI_AGENTS_RECEIPTS=off.

Not registered, so it stays in this repository and ships in no plugin: see the
``repo_only`` list in ``templates/platforms/binplace.yaml``. REQ-050 gates the
registration on AC-24 and AC-25, and on the owner's decision about ADR-084 rule
2b and its condition g.

Firing bound: at most one ``systemMessage`` per Stop event, and only when a
stamp is ``proven`` or ``contradicted``. The hook keeps no state.

It reads the off switch first, then the payload on stdin, then the one file that
``transcript_path`` names. It writes no file and starts no process. The message
goes to the user, not to the model. It holds at most 80 characters of claim text
per stamp and no tool output. A run that cannot finish in DEADLINE_SECONDS, or
cannot read the transcript, prints nothing and gives one reason on stderr. A
timer ends the process when the payload never ends.
"""

from __future__ import annotations

import importlib
import json
import os
import sys
import threading
import time
from contextlib import suppress
from pathlib import Path
from typing import IO, TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping
    from types import TracebackType
    from typing import NoReturn, Self

# Hooks run from repo and plugin trees: write no __pycache__ beside them.
sys.dont_write_bytecode = True

OFF_SWITCH = "AI_AGENTS_RECEIPTS"
OFF_VALUES = frozenset({"0", "off"})
DEADLINE_SECONDS = 5.0
# Python starts before the timer and stops after it.
STOP_SECONDS = DEADLINE_SECONDS - 0.4
JUDGE_SECONDS = DEADLINE_SECONDS - 0.6
NOTE_SECONDS = 0.2
MAX_STDIN_BYTES = 1024 * 1024


def is_off(env: Mapping[str, str]) -> bool:
    """Whether the user turned the hook off.

    Returns:
        True for an off value of the switch.
    """
    return env.get(OFF_SWITCH, "").strip().lower() in OFF_VALUES


def _skip(stderr: IO[str], reason: str) -> int:
    print(f"receipts: skipped, {reason}", file=stderr)
    return 0


def _read_payload(stdin: IO[str]) -> dict[str, str]:
    # The string fields of the payload. Nothing else in it is used.
    raw = stdin.read(MAX_STDIN_BYTES + 1)
    try:
        payload = json.loads(raw) if len(raw) <= MAX_STDIN_BYTES else None
    except (ValueError, RecursionError):
        payload = None
    fields = payload if isinstance(payload, dict) else {}
    return {key: value for key, value in fields.items() if isinstance(value, str)}


class _FailOpen:
    # Reports and suppresses any Exception. A crash must not trap the session.
    def __init__(self, stderr: IO[str]) -> None:
        self._stderr = stderr

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        traceback: TracebackType | None,
    ) -> bool:
        if kind is None or not issubclass(kind, Exception):
            return False
        _skip(self._stderr, f"internal error {kind.__name__}")
        return True


def run(
    stdin: IO[str],
    stdout: IO[str],
    stderr: IO[str],
    env: Mapping[str, str],
    *,
    clock: Callable[[], float] = time.monotonic,
) -> int:
    """Judge the last reply and print at most one message.

    Returns:
        Always 0.
    """
    if is_off(env):
        return 0
    # Imported here: the off switch is read before anything else is opened.
    hooks = next(folder for folder in Path(__file__).resolve().parents if folder.name == "hooks")
    sys.path.insert(0, str(hooks.parent / "lib"))
    receipts = importlib.import_module("receipts")
    readers = importlib.import_module("receipts.readers")

    budget = receipts.Budget(JUDGE_SECONDS, clock=clock)
    payload = _read_payload(stdin)
    reply = payload.get("last_assistant_message", "")
    try:
        with readers.open_transcript(payload.get("transcript_path", "")) as handle:
            session = receipts.read_session(handle, budget=budget, last_message=reply)
        stamps = receipts.judge_turn(session, session.turns[-1], budget) if session.turns else []
    except receipts.TranscriptError as error:
        return _skip(stderr, str(error))
    except receipts.BudgetExceededError as error:
        return _skip(stderr, f"over the {error} budget")
    message = receipts.advisory_message(stamps)
    if message:
        stdout.write(json.dumps({"systemMessage": message}) + "\n")
    return 0


# Ends the process with 0, also when the host closed stdout or stderr.
def _leave() -> NoReturn:
    for stream in (sys.stdout, sys.stderr):
        with suppress(OSError, ValueError):
            stream.flush()
    os._exit(0)


# Ends the process with 0 at the deadline. A full pipe can hold a write, so the note gets
# its own thread and nothing here touches stdout.
def _expire() -> None:
    note = threading.Thread(target=_skip, args=(sys.stderr, "over the time budget"), daemon=True)
    note.start()
    note.join(NOTE_SECONDS)
    os._exit(0)


def main() -> int:
    """Entry point. Any internal error exits 0 and names only the error type.

    Returns:
        Always 0.
    """
    with _FailOpen(sys.stderr):
        return run(sys.stdin, sys.stdout, sys.stderr, os.environ)
    return 0


if __name__ == "__main__":
    try:
        if not is_off(os.environ):
            timer = threading.Timer(STOP_SECONDS, _expire)
            timer.daemon = True
            timer.start()
        main()
    finally:
        _leave()
