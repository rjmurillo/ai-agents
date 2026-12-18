"""Facts of one run and the readers that every event stream shares.

`RunFacts` holds what one stream shows. The helpers here decode the JSON
lines of a stream and note the skill files and references that a text names.
`wv_capture.py` and `wv_capture_codex.py` build on them.
"""

from __future__ import annotations

import json
import re
from typing import ClassVar

from . import wv_shellread
from .wv_assets import PLUGIN
from .wv_types import Doc, Json, Record

SKILL_FILE = re.compile(r"skills/([A-Za-z0-9_.-]+)/SKILL\.md")
REFERENCE_FILE = re.compile(r"skills/([A-Za-z0-9_.-]+)/references/([A-Za-z0-9_.-]+)\.md")
SYSTEM_SKILL = re.compile(r"skills/\.system/")


_FACTS_DEFAULTS: Doc = {
    "harness": "",
    "session": None,
    "cli_version": None,
    "completed": False,
    "error": None,
    "served_models": [],
    "skill_calls": [],
    "skill_reads": [],
    "references": [],
    "agent_calls": [],
    "tool_calls": 0,
    "turns": None,
    "tokens": None,
    "token_parts": {},
    "cost_usd": None,
    "listed_toolkit_skills": None,
    "listed_other_skills": None,
    "listed_agents": None,
    "memory_paths": [],
    "skill_roots": [],
    "commands": [],
    "touched": [],
    "threads": 1,
    "child_skill_reads": [],
    "model_events": 0,
    "skipped_lines": 0,
    "unsafe_rollouts": 0,
}


class RunFacts(Record):
    """What one event stream shows. `tokens` is None when no usage record exists."""

    DEFAULTS: ClassVar[Doc] = _FACTS_DEFAULTS

    harness: str
    session: str | None
    cli_version: str | None
    completed: bool
    error: str | None
    served_models: list[str]
    skill_calls: list[Doc]
    skill_reads: list[str]
    references: list[str]
    agent_calls: list[str]
    tool_calls: int
    turns: int | None
    tokens: int | None
    token_parts: dict[str, int]
    cost_usd: float | None
    listed_toolkit_skills: int | None
    listed_other_skills: int | None
    listed_agents: int | None
    memory_paths: list[str]
    skill_roots: list[str]
    commands: list[str]
    touched: list[str]
    threads: int
    child_skill_reads: list[str]
    model_events: int
    skipped_lines: int
    unsafe_rollouts: int

    def __init__(self, harness: str, **fields: Json) -> None:
        super().__init__(harness=harness, **fields)

    def started_skills(self) -> list[str]:
        """Return toolkit skills that started, in order, without repeats.

        A Claude Code call with no skill name is not a start. On Codex the
        parent thread's reads come first, then the child threads' reads.

        Returns:
            Skill names.
        """
        names = [c["skill"] for c in self.skill_calls if c["ok"] and c["skill"]]
        if self.harness == "codex":
            names = [*self.skill_reads, *self.child_skill_reads]
        return list(dict.fromkeys(names))

    def to_json(self) -> Doc:
        """Return the facts as a JSON object, with `started_skills` added.

        Returns:
            The fields, deep copied.
        """
        data = self.to_dict()
        data["started_skills"] = self.started_skills()
        return data


def as_dict(value: Json) -> Doc:
    """Return `value` when it is a dict, else an empty dict.

    Returns:
        The dict, or an empty dict.
    """
    return value if isinstance(value, dict) else {}


def as_list(value: Json) -> list[Json]:
    """Return `value` when it is a list, else an empty list.

    Returns:
        The list, or an empty list.
    """
    return value if isinstance(value, list) else []


def events(stdout: str, facts: RunFacts | None = None) -> list[Doc]:
    """Return every JSON object line of a stream. Other lines are skipped.

    A skipped line that is not blank adds one to `facts.skipped_lines`.

    Returns:
        The decoded objects, in stream order.
    """
    found: list[Doc] = []
    for line in stdout.splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            event = None
        if isinstance(event, dict):
            found.append(event)
        elif facts is not None and line.strip():
            facts.skipped_lines += 1
    return found


def bare(name: str) -> str:
    """Return a skill name without a leading slash or the plugin prefix.

    Returns:
        The bare skill name.
    """
    return name.lstrip("/").removeprefix(f"{PLUGIN}:")


def note_references(facts: RunFacts, text: str) -> None:
    for match in REFERENCE_FILE.finditer(text):
        ref = f"{match.group(1)}/{match.group(2)}"
        if ref not in facts.references:
            facts.references.append(ref)


def note_skills(facts: RunFacts, text: str) -> None:
    if SYSTEM_SKILL.search(text):
        return
    found = dict.fromkeys(match.group(1) for match in SKILL_FILE.finditer(text))
    facts.skill_reads.extend(name for name in found if name not in facts.skill_reads)


def note_command(facts: RunFacts, command: str) -> None:
    """Note references named anywhere, and skill files only where a command prints them."""
    note_references(facts, command)
    note_skills(facts, wv_shellread.read_text(command))
