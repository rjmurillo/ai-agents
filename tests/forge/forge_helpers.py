"""Builders shared by the Forge tests."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

from scripts.forge.build import build_profile
from scripts.forge.hub import COLUMNS, hub_call
from scripts.forge.measure import SessionTally
from scripts.forge.schema import Subject, Window

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.forge.schema import Profile
    from scripts.friction_judge.schema import TranscriptSettings

WEEK = Window("2026-12-01", "2026-12-08")
NEXT = Window("2026-12-08", "2026-12-15")
REVIEW = Subject("skill", "review")
PICK = Subject("model", "claude-opus-5-6", "high")
OTHER_PICK = Subject("model", "gpt-6.2-sol", "high")
SETTINGS: TranscriptSettings = {
    "root_env": "CLAUDE_CONFIG_DIR",
    "slug_contains": ["ai-agents"],
    "exclude_branch_prefixes": ["feat/replay-"],
    "exclude_cwd_patterns": ["/trial-[0-9]+/"],
}


def tally(index: int, *, output: int = 100, tool: str = "Bash", errors: int = 0) -> SessionTally:
    """One session with ten tool calls."""
    made = SessionTally(session=f"s{index:03}", first=f"2026-12-02T00:{index % 60:02}:00Z")
    made.records = made.complete = 1
    made.add_request(f"r{index}", output, output * 2)
    made.tools[tool] = 10
    made.tool_results = 10
    if errors:
        made.failure_modes["other"] = errors
    return made


def profile(subject: Subject = REVIEW, window: Window = WEEK, **changes: Any) -> Profile:
    """A gradeable profile of 60 equal sessions, unless ``changes`` say otherwise."""
    built = build_profile(subject, window, [tally(i, **changes) for i in range(60)], {})
    assert built is not None
    return built


def assistant(session: str, **fields: Any) -> dict[str, Any]:
    """One assistant record with a single Bash call."""
    record: dict[str, Any] = {
        "type": "assistant",
        "sessionId": session,
        "timestamp": "2026-12-02T00:00:00Z",
        "cwd": "/repo",
        "gitBranch": "feat/x",
        "requestId": f"req-{session}",
        "effort": "high",
        "attributionSkill": "review",
        "message": {
            "model": "claude-opus-5-6",
            "usage": {
                "input_tokens": 5,
                "output_tokens": 40,
                "cache_creation_input_tokens": 7,
                "cache_read_input_tokens": 900,
            },
            "content": [{"type": "tool_use", "id": f"use-{session}", "name": "Bash", "input": {}}],
        },
    }
    return record | fields


def result(session: str, *, error: str = "") -> dict[str, Any]:
    """The tool result that answers :func:`assistant`."""
    block: dict[str, Any] = {
        "type": "tool_result",
        "tool_use_id": f"use-{session}",
        "content": error or "ok",
    }
    if error:
        block["is_error"] = True
    return {
        "type": "user",
        "sessionId": session,
        "timestamp": "2026-12-02T00:00:01Z",
        "message": {"content": [block]},
    }


def write_transcript(root: Path, name: str, records: list[dict[str, Any]]) -> Path:
    path = root / "projects" / "-home-x-ai-agents" / f"{name}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
    return path


def hub_rows(pick: str = "gpt-6.2-sol@high", sessions: int = 80) -> list[list[object]]:
    half = sessions // 2
    return [
        [pick, 0, sessions, 200, 2, 198, 220, 580],
        [pick, 1, half, 100, 1, 99, 210, 560],
        [pick, 2, half, 100, 1, 99, 230, 590],
    ]


def hub_results(rows: list[list[object]], window: Window = WEEK) -> dict[str, Any]:
    return {
        "params": dict(hub_call([OTHER_PICK], window)["params"]),
        "result": {"columns": list(COLUMNS), "rows": rows},
    }
