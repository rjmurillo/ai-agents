"""Read a Claude Code or Copilot CLI transcript into the evidence model.

Both formats are JSON lines. A line that does not parse, or a record type this
module does not know, is skipped: a changed format gives fewer stamps, never a
wrong one. Sub-agent records are left out, because their text is not the
main-thread reply and their calls are not the main thread's evidence.
"""

from __future__ import annotations

import json
import os
import re
import stat
from typing import TYPE_CHECKING, BinaryIO, NamedTuple

from .budget import SIZE, Budget, BudgetExceededError
from .model import JsonObject, JsonValue, Session, ToolCall, Turn

if TYPE_CHECKING:
    from collections.abc import Iterable

MAX_BYTES = 64 * 1024 * 1024
MAX_LINES = 400_000
MAX_OUTPUT_CHARS = 200_000
_CHECK_EVERY = 200
_SKIP_LENGTH = 512
_EXIT_CODE = re.compile(r"(?:Error: )?Exit code (\d{1,3})\b")
# Some records name the log of a background command only in the text of the result.
_LOG_NOTE = re.compile(
    r"Command (?:running in background|did not complete)\b[^\n]{0,400}?"
    r"Output is being written to: (\S{1,1000}?)\.?(?:\s|$)"
)
_BACKGROUND = re.compile(
    r"Command (?:running in background|was (?:manually )?backgrounded|did not complete)\b"
)
# Copilot CLI writes the exit status of some commands only in the last line of the result.
_COPILOT_EXIT = re.compile(r"completed with exit code (\d{1,3})>\s{0,9}$")
_CLAUDE_MARKS = (b'"type":"user"', b'"type":"assistant"', b'"type": "user"', b'"type": "assistant"')


class TranscriptError(Exception):
    """The transcript cannot be read. The reason is a fixed text, never a path."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def open_transcript(path: str, max_bytes: int = MAX_BYTES) -> BinaryIO:
    """Open ``path`` once, and check type and size on the open handle.

    ``O_NONBLOCK`` keeps a named pipe from hanging the caller. ``O_NOFOLLOW`` is
    used where the platform has it.

    Returns:
        A binary handle. The caller closes it.

    Raises:
        TranscriptError: The file is missing, unreadable, too large, or no regular file.
    """
    reason = "no transcript path"
    if not path:
        raise TranscriptError(reason)
    flags = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_NOFOLLOW", 0)
    flags |= getattr(os, "O_BINARY", 0)
    try:
        descriptor = os.open(path, flags)
    except (OSError, ValueError) as error:
        reason = "transcript missing or unreadable"
        raise TranscriptError(reason) from error
    status = os.fstat(descriptor)
    if not stat.S_ISREG(status.st_mode) or status.st_size > max_bytes:
        os.close(descriptor)
        regular = stat.S_ISREG(status.st_mode)
        reason = "transcript over the byte cap" if regular else "not a regular file"
        raise TranscriptError(reason)
    return os.fdopen(descriptor, "rb")


class _Facts(NamedTuple):
    """What a completion record says about its call."""

    success: bool = True
    exit_code: int | None = None
    changed: tuple[str, ...] = ()
    created: tuple[str, ...] = ()
    log_path: str = ""
    unfinished: bool = False


class _Builder:
    """Collects turns in reading order."""

    def __init__(self) -> None:
        self.turns: list[Turn] = []
        self.calls: dict[str, ToolCall] = {}
        self.done: dict[str, ToolCall] = {}
        self.text: list[str] = []
        self.directories: dict[str, None] = {}
        self.started = False
        self.count = 0
        self.size = 0
        self.cwd = ""

    def open_turn(self) -> None:
        self.close_turn()
        self.started = True

    def close_turn(self) -> None:
        if not self.started:
            return
        done = tuple(sorted(self.done.values(), key=lambda call: call.number))
        reply = "\n\n".join(self.text)
        self.turns.append(Turn(len(self.turns) + 1, done, reply, len(self.done) < len(self.calls)))
        self.calls, self.done, self.text = {}, {}, []

    def say(self, text: str) -> None:
        if self.started and text.strip():
            self.text.append(text)

    def start_call(self, call_id: str, name: str, args: JsonValue) -> None:
        if not self.started or not call_id or call_id in self.calls:
            return
        self.count += 1
        self.text = []
        turn = len(self.turns) + 1
        self.calls[call_id] = ToolCall(
            call_id, name, _object(args), "", number=self.count, turn=turn, cwd=self.cwd
        )

    def finish_call(self, call_id: str, output: str, facts: _Facts) -> None:
        if call_id not in self.calls:
            return
        cut = len(output) > MAX_OUTPUT_CHARS
        if cut:
            half = MAX_OUTPUT_CHARS // 2
            output = f"{output[:half]}\n{output[-half:]}"
        self.done[call_id] = self.calls[call_id]._replace(
            output=output,
            truncated=cut,
            success=facts.success,
            exit_code=facts.exit_code,
            changed=facts.changed,
            created=facts.created,
            log_path=facts.log_path,
            unfinished=facts.unfinished,
        )

    def move(self, cwd: JsonValue) -> None:
        if isinstance(cwd, str) and cwd:
            self.cwd = cwd
            self.directories[cwd] = None


def _object(value: JsonValue) -> JsonObject:
    return value if isinstance(value, dict) else {}


def _items(value: JsonValue) -> list[JsonValue]:
    return value if isinstance(value, list) else []


def _strings(value: JsonValue) -> tuple[str, ...]:
    return tuple(item for item in _items(value) if isinstance(item, str))


# The text of a message body: a string, or the text parts of a list.
def _text(content: JsonValue) -> str:
    parts = [_object(part).get("text") for part in _items(content)]
    return content if isinstance(content, str) else "\n".join(_strings(parts))


def _claude_facts(part: JsonObject, result: JsonObject, output: str) -> _Facts:
    failed = bool(part.get("is_error"))
    code = _EXIT_CODE.match(output) if failed else None
    diff = _object(result.get("bashEditDiff"))
    written = () if failed else _strings([result.get("filePath")])
    made = written if result.get("type") == "create" else ()
    note = _LOG_NOTE.match(output)
    logs = _strings([result.get("backgroundOutputPath")]) or (note.groups() if note else ())
    started = result.get("backgroundTaskId") or _BACKGROUND.match(output)
    return _Facts(
        success=not failed,
        exit_code=int(code.group(1)) if code else None if failed else 0,
        changed=written or _strings(diff.get("changedFiles")),
        created=made if written else _strings(diff.get("createdFiles")),
        log_path="".join(logs),
        unfinished=bool(logs or started),
    )


def _claude_user(record: JsonObject, content: JsonValue, builder: _Builder) -> None:
    parts = map(_object, _items(content))
    results = [part for part in parts if part.get("type") == "tool_result"]
    for part in results:
        output = _text(part.get("content"))
        facts = _claude_facts(part, _object(record.get("toolUseResult")), output)
        builder.finish_call(str(part.get("tool_use_id", "")), output, facts)
    if not results and not record.get("isMeta") and not record.get("isCompactSummary"):
        builder.open_turn()


def _claude_record(record: JsonObject, builder: _Builder) -> None:
    message = _object(record.get("message"))
    if record.get("isSidechain") or not message:
        return
    builder.move(record.get("cwd"))
    content = message.get("content")
    if record.get("type") == "user":
        _claude_user(record, content, builder)
    elif not record.get("isApiErrorMessage"):
        _claude_reply(content, builder)


def _claude_reply(content: JsonValue, builder: _Builder) -> None:
    if isinstance(content, str):
        builder.say(content)
    for part in map(_object, _items(content)):
        if part.get("type") == "text":
            builder.say(str(part.get("text", "")))
        elif part.get("type") == "tool_use":
            builder.start_call(str(part.get("id")), str(part.get("name")), part.get("input"))


def _copilot_facts(data: JsonObject, result: JsonObject, output: str) -> _Facts:
    shell = _object(result.get("shellExecution")) or _object(data.get("shellExecution"))
    code = shell.get("exitCode")
    shown = _COPILOT_EXIT.search(output[-100:])
    exit_code = code if isinstance(code, int) else int(shown.group(1)) if shown else None
    good = bool(data.get("success")) and not exit_code
    # Without an exit status, a command can still run in the background.
    return _Facts(success=good, exit_code=exit_code, unfinished=exit_code is None)


# Whether Copilot CLI put this message into a running turn. The user did not write it.
def _is_injected(data: JsonObject) -> bool:
    source = data.get("source")
    typed = not isinstance(source, str) or source in {"", "user"}
    return not typed and data.get("delivery") != "idle"


def _copilot_record(record: JsonObject, builder: _Builder) -> None:
    data = _object(record.get("data"))
    if record.get("agentId") or data.get("parentToolCallId") or data.get("parentAgentTaskId"):
        return
    kind = record.get("type")
    if kind == "session.start":
        builder.move(_object(data.get("context")).get("cwd"))
    elif kind == "user.message":
        if not _is_injected(data):
            builder.open_turn()
    elif kind == "assistant.message":
        builder.say(_text(data.get("content")))
    elif kind == "tool.execution_start":
        name = str(data.get("toolName"))
        builder.start_call(str(data.get("toolCallId")), name, data.get("arguments"))
    elif kind == "tool.execution_complete":
        result = _object(data.get("result"))
        call_id, output = str(data.get("toolCallId")), _text(result.get("content"))
        builder.finish_call(call_id, output, _copilot_facts(data, result, output))


# A long line that is no message record of either format. Saves the parse.
def _skippable(raw: bytes) -> bool:
    if len(raw) < _SKIP_LENGTH or b'"data"' in raw[:200]:
        return False
    return not any(mark in raw for mark in _CLAUDE_MARKS)


def _feed(raw: bytes, builder: _Builder) -> None:
    try:
        record = _object(json.loads(raw))
    except (ValueError, RecursionError):
        return
    if isinstance(record.get("data"), dict):
        _copilot_record(record, builder)
    elif str(record.get("type")) in {"user", "assistant"}:
        _claude_record(record, builder)


def read_session(
    handle: Iterable[bytes],
    *,
    budget: Budget | None = None,
    max_bytes: int = MAX_BYTES,
    last_message: str = "",
) -> Session:
    """Read every turn from ``handle``.

    ``last_message`` is the final reply that the Stop payload carries. Claude
    Code writes the transcript asynchronously, so the file can lack it. When
    given, it replaces the reply of the last turn.

    Returns:
        The finished turns and the directories of the session.

    Raises:
        BudgetExceededError: The transcript is over the byte, line, or time limit.
    """
    budget = budget or Budget()
    builder = _Builder()
    for number, raw in enumerate(handle):
        builder.size += len(raw)
        if builder.size > max_bytes or number >= MAX_LINES:
            raise BudgetExceededError(SIZE)
        if number % _CHECK_EVERY == 0 or len(raw) > MAX_OUTPUT_CHARS:
            budget.check()
        if raw.strip() and not _skippable(raw):
            _feed(raw, builder)
    builder.close_turn()
    turns = builder.turns
    if last_message.strip() and turns:
        turns[-1] = turns[-1]._replace(reply=last_message)
    return Session(tuple(turns), tuple(builder.directories))
