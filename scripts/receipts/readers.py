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
from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from typing import Any, BinaryIO

from .budget import Budget, BudgetExceededError
from .model import Session, ToolCall, Turn

MAX_BYTES = 64 * 1024 * 1024
MAX_LINES = 400_000
MAX_OUTPUT_CHARS = 200_000
_CHECK_EVERY = 200
_SKIP_LENGTH = 512
_EXIT_CODE = re.compile(r"(?:Error: )?Exit code (\d{1,3})\b")
_CLAUDE_MARKS = (b'"type":"user"', b'"type":"assistant"', b'"type": "user"', b'"type": "assistant"')


class TranscriptError(Exception):
    """The transcript cannot be read. The message is a fixed reason, never a path."""


def open_transcript(path: str, max_bytes: int = MAX_BYTES) -> BinaryIO:
    """Open ``path`` once, and check type and size on the open handle.

    ``O_NONBLOCK`` keeps a named pipe from hanging the caller. ``O_NOFOLLOW`` is
    used where the platform has it.
    """
    if not path:
        raise TranscriptError("no transcript path")
    flags = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_NOFOLLOW", 0)
    flags |= getattr(os, "O_BINARY", 0)
    try:
        descriptor = os.open(path, flags)
    except (OSError, ValueError) as error:
        raise TranscriptError("transcript missing or unreadable") from error
    status = os.fstat(descriptor)
    if not stat.S_ISREG(status.st_mode) or status.st_size > max_bytes:
        os.close(descriptor)
        regular = stat.S_ISREG(status.st_mode)
        raise TranscriptError("transcript over the byte cap" if regular else "not a regular file")
    return os.fdopen(descriptor, "rb")


@dataclass(slots=True)
class _Builder:
    """Collects turns in reading order."""

    turns: list[Turn] = field(default_factory=list)
    calls: dict[str, ToolCall] = field(default_factory=dict)
    done: dict[str, ToolCall] = field(default_factory=dict)
    text: list[str] = field(default_factory=list)
    directories: dict[str, None] = field(default_factory=dict)
    started: bool = False
    count: int = 0
    cwd: str = ""

    def open_turn(self) -> None:
        self.close_turn()
        self.started = True

    def close_turn(self) -> None:
        if not self.started:
            return
        done = tuple(sorted(self.done.values(), key=lambda call: call.index))
        reply = "\n\n".join(self.text)
        self.turns.append(Turn(len(self.turns) + 1, done, reply, len(self.done) < len(self.calls)))
        self.calls, self.done, self.text = {}, {}, []

    def say(self, text: str) -> None:
        if self.started and text.strip():
            self.text.append(text)

    def start_call(self, call_id: str, name: str, args: object) -> None:
        if not self.started or not call_id or call_id in self.calls:
            return
        self.count += 1
        self.text = []
        self.calls[call_id] = ToolCall(
            call_id,
            name,
            args if isinstance(args, dict) else {},
            "",
            index=self.count,
            turn=len(self.turns) + 1,
            cwd=self.cwd,
        )

    def finish_call(self, call_id: str, output: str, facts: dict[str, Any]) -> None:
        call = self.calls.get(call_id)
        if call is None:
            return
        cut = len(output) > MAX_OUTPUT_CHARS
        if cut:
            half = MAX_OUTPUT_CHARS // 2
            output = f"{output[:half]}\n{output[-half:]}"
        self.done[call_id] = replace(call, output=output, truncated=cut, **facts)

    def move(self, cwd: object) -> None:
        if isinstance(cwd, str) and cwd:
            self.cwd = cwd
            self.directories[cwd] = None


def _text(content: object) -> str:
    """The text of a message body: a string, or the text parts of a list."""
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return ""
    parts = [
        part["text"]
        for part in content
        if isinstance(part, dict) and isinstance(part.get("text"), str)
    ]
    return "\n".join(parts)


def _strings(value: object) -> tuple[str, ...]:
    if not isinstance(value, list):
        return ()
    return tuple(item for item in value if isinstance(item, str))


def _claude_facts(part: dict[str, Any], result: object, output: str) -> dict[str, Any]:
    failed = part.get("is_error") is True
    code = _EXIT_CODE.match(output)
    facts: dict[str, Any] = {
        "success": not failed,
        "exit_code": int(code.group(1)) if failed and code else None if failed else 0,
    }
    if not isinstance(result, dict):
        return facts
    diff = result.get("bashEditDiff")
    if isinstance(diff, dict):
        facts["changed"] = _strings(diff.get("changedFiles"))
        facts["created"] = _strings(diff.get("createdFiles"))
    path = result.get("filePath")
    if isinstance(path, str) and not failed:
        facts["changed"] = (path,)
        facts["created"] = (path,) if result.get("type") == "create" else ()
    log = result.get("backgroundOutputPath")
    facts["log_path"] = log if isinstance(log, str) else ""
    return facts


def _claude_user(record: dict[str, Any], content: object, builder: _Builder) -> None:
    parts = content if isinstance(content, list) else []
    results = [p for p in parts if isinstance(p, dict) and p.get("type") == "tool_result"]
    for part in results:
        output = _text(part.get("content"))
        facts = _claude_facts(part, record.get("toolUseResult"), output)
        builder.finish_call(str(part.get("tool_use_id", "")), output, facts)
    if not results and not record.get("isMeta") and not record.get("isCompactSummary"):
        builder.open_turn()


def _claude_record(record: dict[str, Any], builder: _Builder) -> None:
    message = record.get("message")
    if record.get("isSidechain") or not isinstance(message, dict):
        return
    builder.move(record.get("cwd"))
    content = message.get("content")
    if record.get("type") == "user":
        _claude_user(record, content, builder)
    elif record.get("type") == "assistant" and not record.get("isApiErrorMessage"):
        if isinstance(content, str):
            builder.say(content)
        for part in content if isinstance(content, list) else []:
            if not isinstance(part, dict):
                continue
            if part.get("type") == "text":
                builder.say(str(part.get("text", "")))
            elif part.get("type") == "tool_use":
                builder.start_call(str(part.get("id")), str(part.get("name")), part.get("input"))


def _copilot_facts(data: dict[str, Any], result: object) -> dict[str, Any]:
    success = data.get("success") is True
    shell = result.get("shellExecution") if isinstance(result, dict) else None
    shell = shell if isinstance(shell, dict) else data.get("shellExecution")
    code = shell.get("exitCode") if isinstance(shell, dict) else None
    code = code if isinstance(code, int) else None
    return {"success": success and code in (None, 0), "exit_code": code}


def _copilot_record(record: dict[str, Any], builder: _Builder) -> None:
    data = record.get("data")
    if not isinstance(data, dict) or record.get("agentId"):
        return
    if data.get("parentToolCallId") or data.get("parentAgentTaskId"):
        return
    kind = record.get("type")
    if kind == "session.start":
        context = data.get("context")
        builder.move(context.get("cwd") if isinstance(context, dict) else None)
    elif kind == "user.message":
        builder.open_turn()
    elif kind == "assistant.message":
        builder.say(_text(data.get("content")))
    elif kind == "tool.execution_start":
        name = str(data.get("toolName"))
        builder.start_call(str(data.get("toolCallId")), name, data.get("arguments"))
    elif kind == "tool.execution_complete":
        result = data.get("result")
        output = _text(result.get("content")) if isinstance(result, dict) else ""
        call_id = str(data.get("toolCallId"))
        builder.finish_call(call_id, output, _copilot_facts(data, result))


def _skippable(raw: bytes) -> bool:
    """A long line that is no message record of either format. Saves the parse."""
    if len(raw) < _SKIP_LENGTH or b'"data"' in raw[:200]:
        return False
    return not any(mark in raw for mark in _CLAUDE_MARKS)


def _feed(raw: bytes, builder: _Builder) -> None:
    try:
        record = json.loads(raw)
    except (ValueError, RecursionError):
        return
    if not isinstance(record, dict):
        return
    if isinstance(record.get("data"), dict):
        _copilot_record(record, builder)
    elif record.get("type") in ("user", "assistant"):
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
    """
    budget = budget or Budget()
    builder = _Builder()
    size = 0
    for number, raw in enumerate(handle):
        size += len(raw)
        if size > max_bytes or number >= MAX_LINES:
            raise BudgetExceededError("size")
        if number % _CHECK_EVERY == 0 or len(raw) > MAX_OUTPUT_CHARS:
            budget.check()
        if raw.strip() and not _skippable(raw):
            _feed(raw, builder)
    builder.close_turn()
    turns = builder.turns
    if last_message.strip() and turns:
        turns[-1] = replace(turns[-1], reply=last_message)
    return Session(tuple(turns), tuple(builder.directories))
