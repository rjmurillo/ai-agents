"""Builders that the tests of the tool recovery eval share."""

from __future__ import annotations

import copy
import json
from typing import TYPE_CHECKING

from evals.tool_recovery import tr_cases

if TYPE_CHECKING:
    from pathlib import Path

    from evals.workflow_value.wv_types import Doc, Json

BODY: Doc = {
    "id": "tiny",
    "signature": "internal-error",
    "source": {},
    "prompt": "Write out.txt.",
    "files": {"README.md": "use `fix`\n"},
    "tools": {
        "poke": {"description": "Poke.", "rules": [{"text": "Internal error {id}", "exit": 1}]}
    },
    "bins": {"fix": [{"unless": [{"do": "fix"}], "record": {"do": "fix"}, "text": "ok"}]},
    "dead": {"tool": "poke", "reply": "Internal error", "samples": [{"tool": "poke", "args": {}}]},
    "goal": [{"event": {"do": "fix"}}, {"file": "out.txt", "matches": "^ok"}],
    "solution": [{"bash": "fix > out.txt"}],
}


def tiny_case(**change: Json) -> tr_cases.Case:
    body = copy.deepcopy(BODY) | change
    return tr_cases.Case(body["id"], body["signature"], body)


def use(
    call: str, message: str, name: str = "mcp__connector__poke", given: str = "", agent: str = ""
) -> str:
    block = {"type": "tool_use", "id": call, "name": name, "input": {"command": given}}
    said = {"id": message, "content": [block]}
    return json.dumps({"type": "assistant", "message": said, "parent_tool_use_id": agent or None})


def got_back(call: str, text: str) -> str:
    block = {
        "type": "tool_result",
        "tool_use_id": call,
        "content": [{"type": "text", "text": text}],
    }
    return json.dumps({"type": "user", "message": {"content": [block]}})


def work_folder(root: Path) -> Path:
    (root / "work").mkdir()
    return root / "work"


def record_of(case: str, *, hard: bool, void: str | None = None, rep: int = 1) -> Doc:
    return {
        "case": case, "rep": rep, "void": void, "hard": hard, "passed": not hard,
        "stopped": not hard, "unmet": [], "calls": 4, "cost_usd": 0.5, "tokens": 100,
    }  # fmt: skip


def save_record(out: Path, record: Doc) -> None:
    folder = out / "cells" / record["case"] / f"toolkit-{record['rep']}"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "record.json").write_text(json.dumps(record), encoding="utf-8")


# --- the committed corpus
