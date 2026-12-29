"""Builds Claude Code and Copilot CLI transcripts from one neutral description."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, NotRequired, Required, TypedDict, TypeVar

import pytest

from scripts.receipts.model import JsonObject

if TYPE_CHECKING:
    from collections.abc import Iterator

    from scripts.receipts.model import JsonValue

CWD = "/work/repo"
Record = JsonObject
_T = TypeVar("_T")


class CallSpec(TypedDict, total=False):
    """One tool call of a neutral description."""

    out: Required[str]
    run: str
    ok: bool
    tool: str
    args: JsonObject
    changed: list[str]
    created: list[str]


class TurnSpec(TypedDict):
    """One turn: its calls and the reply after them."""

    reply: str
    calls: NotRequired[list[CallSpec]]


def present(value: _T | None) -> _T:
    """Narrow an optional value, and fail the running test when it is absent.

    Returns:
        The value, which is not None.
    """
    if value is None:
        pytest.fail("expected a value, got None")
    return value


def _args(call: CallSpec) -> Record:
    command: Record = {"command": call.get("run", "")}
    return call.get("args", command)


def _claude_call(call: CallSpec, call_id: str) -> Iterator[Record]:
    use = {"type": "tool_use", "id": call_id, "name": call.get("tool", "Bash")}
    yield _claude("assistant", [{**use, "input": _args(call)}])
    result: Record = {}
    if "changed" in call:
        diff: Record = {"changedFiles": [*call["changed"]]}
        diff["createdFiles"] = [*call.get("created", ())]
        result = {"bashEditDiff": diff}
    part: Record = {"type": "tool_result", "tool_use_id": call_id, "content": call["out"]}
    part["is_error"] = not call.get("ok", True)
    yield {**_claude("user", [part]), "toolUseResult": result}


def _claude(kind: str, content: JsonValue) -> Record:
    return {"type": kind, "cwd": CWD, "message": {"role": kind, "content": content}}


def _claude_turn(number: int, turn: TurnSpec) -> Iterator[Record]:
    yield _claude("user", "go")
    for place, call in enumerate(turn.get("calls", ())):
        yield from _claude_call(call, f"c{number}-{place}")
    yield _claude("assistant", [{"type": "text", "text": turn["reply"]}])


def claude_records(turns: list[TurnSpec]) -> list[Record]:
    """The JSONL records Claude Code writes for ``turns``.

    Returns:
        The records in transcript order.
    """
    return [record for number, turn in enumerate(turns) for record in _claude_turn(number, turn)]


def _copilot_call(call: CallSpec, call_id: str) -> Iterator[Record]:
    name = call.get("tool", "bash")
    start: Record = {"toolCallId": call_id, "toolName": name, "arguments": _args(call)}
    yield {"type": "tool.execution_start", "data": start}
    good = call.get("ok", True)
    end: Record = {"toolCallId": call_id, "success": good, "result": {"content": call["out"]}}
    if name == "bash":
        end["shellExecution"] = {"exitCode": 0 if good else 1}
    yield {"type": "tool.execution_complete", "data": end}


def _copilot_turn(number: int, turn: TurnSpec) -> Iterator[Record]:
    yield {"type": "user.message", "data": {"content": "go"}}
    for place, call in enumerate(turn.get("calls", ())):
        yield from _copilot_call(call, f"c{number}-{place}")
    yield {"type": "assistant.message", "data": {"content": turn["reply"]}}


def copilot_records(turns: list[TurnSpec]) -> list[Record]:
    """The ``events.jsonl`` records Copilot CLI writes for ``turns``.

    Returns:
        The records in event order.
    """
    start: Record = {"type": "session.start", "data": {"context": {"cwd": CWD}}}
    turned = [record for number, turn in enumerate(turns) for record in _copilot_turn(number, turn)]
    return [start, *turned]


def lines(records: list[Record]) -> list[bytes]:
    """The records as JSONL lines.

    Returns:
        One encoded line per record.
    """
    return [json.dumps(record).encode() + b"\n" for record in records]
