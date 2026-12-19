"""Shared stream builders and sample events for the capture tests."""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from evals.workflow_value.wv_types import Doc, Json


REPO = Path(__file__).resolve().parents[2]
EVAL_DIR = REPO / "evals" / "workflow_value"
SONNET = "claude-sonnet-5-5"


def _stream(*events: Json) -> str:
    return "\n".join(e if isinstance(e, str) else json.dumps(e) for e in events)


INIT: Doc = {
    "type": "system",
    "subtype": "init",
    "session_id": "s1",
    "claude_code_version": "2.1.346",
    "skills": ["project-toolkit:pr", "project-toolkit:plan", "init"],
    "agents": ["project-toolkit:analyst", "general-purpose"],
    "memory_paths": {"auto": "/x/memory/"},
}
RESULT: Doc = {
    "type": "result",
    "is_error": False,
    "num_turns": 3,
    "total_cost_usd": 0.1,
    "modelUsage": {
        SONNET: {
            "inputTokens": 6,
            "outputTokens": 10,
            "cacheReadInputTokens": 100,
            "cacheCreationInputTokens": 50,
        }
    },
}


def _use(tool_id: str, name: str, args: Doc, model: str = SONNET) -> Doc:
    block = {"type": "tool_use", "id": tool_id, "name": name, "input": args}
    return {"type": "assistant", "message": {"model": model, "content": [block]}}


def _skill(tool_id: str, skill: str) -> Doc:
    return _use(tool_id, "Skill", {"skill": skill})


def _answer(tool_id: str, content: Json = "Launching skill", *, error: bool = False) -> Doc:
    block = {"type": "tool_result", "tool_use_id": tool_id, "is_error": error, "content": content}
    return {"type": "user", "message": {"content": [block]}}


def _text(text: str, model: str = SONNET) -> Doc:
    block = {"type": "text", "text": text}
    return {"type": "assistant", "message": {"model": model, "content": [block]}}
