"""Builders shared by the Forge tests."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, NamedTuple

import pytest

from scripts.forge.build import build_profile
from scripts.forge.hub import COLUMNS, hub_call
from scripts.forge.measure import SessionTally, add_request, new_tally
from scripts.forge.schema import Subject, Window

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.forge.schema import Profile
    from scripts.friction_judge.schema import JsonObject, JsonValue, TranscriptSettings

WEEK = Window("2026-12-01", "2026-12-08")
NEXT = Window("2026-12-08", "2026-12-15")
REVIEW = Subject("skill", "review")
SHIP = Subject("skill", "ship")
PICK = Subject("model", "claude-opus-5-6", "high")
OLD_PICK = Subject("model", "claude-opus-5-5", "high")
OTHER_PICK = Subject("model", "gpt-6.2-sol", "high")
SETTINGS: TranscriptSettings = {
    "root_env": "CLAUDE_CONFIG_DIR",
    "slug_contains": ["ai-agents"],
    "exclude_branch_prefixes": ["feat/replay-"],
    "exclude_cwd_patterns": ["/trial-[0-9]+/"],
}


class Work(NamedTuple):
    """What one session does: tokens per request, its one tool, and failed calls."""

    output: int = 100
    tool: str = "Bash"
    errors: int = 0


SAME = Work()


def tally(index: int, work: Work = SAME) -> SessionTally:
    """One session with ten tool calls.

    Returns:
        The tally.
    """
    made = new_tally(f"s{index:03}", f"2026-12-02T00:{index % 60:02}:00Z")
    made["records"] = made["complete"] = 1
    add_request(made, f"r{index}", work.output, work.output * 2)
    made["tools"][work.tool] = 10
    made["tool_results"] = 10
    if work.errors:
        made["failure_modes"]["other"] = work.errors
    return made


def profile(
    subject: Subject = REVIEW, window: Window = WEEK, work: Work = SAME, sessions: int = 60
) -> Profile:
    """A profile of equal sessions. It is gradeable with 60 of them.

    Returns:
        The profile.
    """
    built = build_profile(subject, window, [tally(i, work) for i in range(sessions)], {})
    if built is None:
        pytest.fail(f"no profile of {subject}")
    return built


def assistant(session: str, model: str = "claude-opus-5-6", **fields: JsonValue) -> JsonObject:
    """One assistant record with a single Bash call.

    Returns:
        The record, with ``fields`` in place of the defaults.
    """
    call: JsonObject = {"type": "tool_use", "id": f"use-{session}", "name": "Bash", "input": {}}
    usage: JsonObject = {
        "input_tokens": 5,
        "output_tokens": 40,
        "cache_creation_input_tokens": 7,
        "cache_read_input_tokens": 900,
    }
    record: JsonObject = {
        "type": "assistant",
        "sessionId": session,
        "timestamp": "2026-12-02T00:00:00Z",
        "cwd": "/repo",
        "gitBranch": "feat/x",
        "requestId": f"req-{session}",
        "effort": "high",
        "attributionSkill": "review",
        "message": {"model": model, "usage": usage, "content": [call]},
    }
    return record | fields


def result(session: str, *, error: str = "") -> JsonObject:
    """The tool result that answers :func:`assistant`.

    Returns:
        The user record.
    """
    block: JsonObject = {
        "type": "tool_result",
        "tool_use_id": f"use-{session}",
        "content": error or "ok",
        "is_error": bool(error),
    }
    return {
        "type": "user",
        "sessionId": session,
        "timestamp": "2026-12-02T00:00:01Z",
        "message": {"content": [block]},
    }


def write_transcript(root: Path, name: str, records: list[JsonObject]) -> Path:
    path = root / "projects" / "-home-x-ai-agents" / f"{name}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
    return path


def hub_rows(pick: str = "gpt-6.2-sol@high", sessions: int = 80) -> list[JsonValue]:
    half = sessions // 2
    return [
        [pick, 0, sessions, 200, 2, 198, 220, 580, 9000],
        [pick, 1, half, 100, 1, 99, 210, 560, 9100],
        [pick, 2, half, 100, 1, 99, 230, 590, 8900],
    ]


def hub_results(
    rows: list[JsonValue], window: Window = WEEK, pick: Subject = OTHER_PICK
) -> JsonObject:
    columns: list[JsonValue] = [*COLUMNS]
    params: JsonObject = {
        name: [*value] if isinstance(value, list) else value
        for name, value in hub_call([pick], window)["params"].items()
    }
    return {"params": params, "result": {"columns": columns, "rows": rows}}
