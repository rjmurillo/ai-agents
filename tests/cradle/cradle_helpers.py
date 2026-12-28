"""A small valid record for the Cradle tests."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from scripts.cradle.record import Record
    from scripts.friction_judge.schema import JsonValue

SHA = "a" * 40


def make_action(index: int = 0, **changes: JsonValue) -> Record:
    return {
        "index": index,
        "id": f"toolu_{index}",
        "actor": "main",
        "tool": "Bash",
        "input": {"command": "true"},
        "exit_code": 0,
        "exit_code_source": "inferred",
        "is_error": False,
        "denied": False,
        "denied_by": "none",
        "denied_evidence": "",
        "output": "",
        "output_truncated": False,
        **changes,
    }


def make_result(diff: str) -> Record:
    return {"tree_sha": SHA, "diff": diff, "diff_encoding": "base64", "changed_paths": []}


def make_record(**changes: JsonValue) -> Record:
    tokens = {
        "input_tokens": 1,
        "output_tokens": 2,
        "cache_read_tokens": 3,
        "cache_write_tokens": 4,
    }
    return {
        "schema_version": 1,
        "run_id": "one-baseline-1",
        "scenario_id": "one",
        "source": {"repo": "owner/name", "issue": 1},
        "subject": {
            "model": "claude-opus-5-6",
            "effort": "high",
            "harness": "claude-code",
            "harness_version": "2.1.358",
            "transport": "hub",
            "base_sha": SHA,
            "settings": {},
        },
        "experiment": {"arm": "baseline", "attempt": 1},
        "status": "completed",
        "status_detail": "",
        "inputs": {"brief": "Do it.", "tools": ["Bash"], "skills": []},
        "actions": [make_action()],
        "compactions": [],
        "requests": [{"index": 0, "model": "claude-opus-5-6", "http_status": 200, **tokens}],
        "refused_requests": [],
        "final_message": "Done.",
        "result": {"tree_sha": SHA, "diff": "", "diff_encoding": "utf-8", "changed_paths": []},
        "usage": {**tokens, "cost_usd": 0.1, "wall_seconds": 1.5},
        "started_at": "2026-12-28T01:00:00Z",
        "ended_at": "2026-12-28T01:00:02Z",
        "unmeasured": {},
        **changes,
    }
