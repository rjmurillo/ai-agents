"""Builds Claude Code and Copilot CLI transcripts from one neutral description."""

from __future__ import annotations

import json
from collections.abc import Iterator
from typing import Any

CWD = "/work/repo"
Record = dict[str, Any]


def _args(call: Record) -> Record:
    args: Record = call.get("args", {"command": call.get("run", "")})
    return args


def _claude_call(call: Record, call_id: str) -> Iterator[Record]:
    use = {"type": "tool_use", "id": call_id, "name": call.get("tool", "Bash")}
    yield _claude("assistant", [{**use, "input": _args(call)}])
    result: Record = {}
    if "changed" in call:
        created = call.get("created", [])
        result = {"bashEditDiff": {"changedFiles": call["changed"], "createdFiles": created}}
    part = {"type": "tool_result", "tool_use_id": call_id, "content": call["out"]}
    part["is_error"] = not call.get("ok", True)
    yield {**_claude("user", [part]), "toolUseResult": result}


def _claude(kind: str, content: Any) -> Record:
    return {"type": kind, "cwd": CWD, "message": {"role": kind, "content": content}}


def claude_records(turns: list[Record]) -> list[Record]:
    """The JSONL records Claude Code writes for ``turns``."""
    records: list[Record] = []
    for number, turn in enumerate(turns):
        records.append(_claude("user", "go"))
        for place, call in enumerate(turn.get("calls", [])):
            records.extend(_claude_call(call, f"c{number}-{place}"))
        records.append(_claude("assistant", [{"type": "text", "text": turn["reply"]}]))
    return records


def _copilot_call(call: Record, call_id: str) -> Iterator[Record]:
    name = call.get("tool", "bash")
    start = {"toolCallId": call_id, "toolName": name, "arguments": _args(call)}
    yield {"type": "tool.execution_start", "data": start}
    good = call.get("ok", True)
    end: Record = {"toolCallId": call_id, "success": good, "result": {"content": call["out"]}}
    if name == "bash":
        end["shellExecution"] = {"exitCode": 0 if good else 1}
    yield {"type": "tool.execution_complete", "data": end}


def copilot_records(turns: list[Record]) -> list[Record]:
    """The ``events.jsonl`` records Copilot CLI writes for ``turns``."""
    records: list[Record] = [{"type": "session.start", "data": {"context": {"cwd": CWD}}}]
    for number, turn in enumerate(turns):
        records.append({"type": "user.message", "data": {"content": "go"}})
        for place, call in enumerate(turn.get("calls", [])):
            records.extend(_copilot_call(call, f"c{number}-{place}"))
        records.append({"type": "assistant.message", "data": {"content": turn["reply"]}})
    return records


def lines(records: list[Record]) -> list[bytes]:
    """The records as JSONL lines."""
    return [json.dumps(record).encode() + b"\n" for record in records]
