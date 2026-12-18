"""Codex readers: the items of `codex exec --json` and the rollout files of its threads.

`parse_codex` reads the parent stream. `read_codex_threads` and
`read_codex_listing` read the rollout files that Codex writes for each thread.
"""

from __future__ import annotations

import re
from collections import Counter
from typing import TYPE_CHECKING

from . import wv_shellread
from .wv_capture_facts import (
    RunFacts,
    as_dict,
    as_list,
    events,
    note_command,
    note_references,
    note_skills,
)

if TYPE_CHECKING:
    from .wv_types import Doc

LISTED_SKILL = re.compile(r"^- ([A-Za-z0-9_:.-]+): .*\(file: (r\d+)/", re.MULTILINE)
ROOT_ALIAS = re.compile(r"^- `(r\d+)` = `([^`]+)`", re.MULTILINE)
MAX_CHILD_CALL = 2000


def _exited_cleanly(item: Doc) -> bool:
    """Tell whether a command item ended with exit code 0.

    An item with no exit code, or a code that is not an integer, did not end cleanly.
    A JSON `false` is not 0: its text is `False`.

    Returns:
        True when the exit code is the integer 0.
    """
    code = item.get("exit_code")
    return isinstance(code, int) and str(code) == "0"


def _codex_item(facts: RunFacts, item: Doc) -> None:
    kind = item.get("type")
    if kind == "error":
        return  # the CLI writes this item for a failure, which is not model output
    facts.model_events += 1  # every other completed item is output of the model
    if kind == "command_execution":
        facts.tool_calls += 1
        command = str(item.get("command") or "")
        facts.commands.append(command)
        if _exited_cleanly(item):
            note_command(facts, command)
        else:
            note_references(facts, command)  # a failed read opened no skill file
    elif kind in {"file_change", "mcp_tool_call", "web_search"}:
        facts.tool_calls += 1
        changes = [c for c in as_list(item.get("changes")) if isinstance(c, dict)]
        facts.touched.extend(str(c.get("path") or "") for c in changes)
    elif kind == "collab_tool_call":
        facts.tool_calls += 1
        facts.agent_calls.append(str(item.get("tool") or "agent"))


def _codex_turn(facts: RunFacts, usage: Doc) -> None:
    given = int(usage.get("input_tokens") or 0)
    cached = int(usage.get("cached_input_tokens") or 0)
    parts = {
        "input": given - cached,
        "output": int(usage.get("output_tokens") or 0),
        "cache_read": cached,
        "cache_creation": int(usage.get("cache_write_input_tokens") or 0),
    }
    totals = Counter(facts.token_parts)
    totals.update(parts)
    facts.token_parts = dict(totals)
    facts.tokens = sum(facts.token_parts.values())
    facts.completed = True
    facts.error = None  # the CLI retried after an earlier error and the turn ended well


def parse_codex(stdout: str) -> RunFacts:
    """Read a `codex exec --json` transcript. Served models stay empty here.

    Returns:
        The facts the stream shows.
    """
    facts = RunFacts(harness="codex")
    turns = 0
    for event in events(stdout, facts):
        kind = event.get("type")
        if kind == "thread.started":
            thread = event.get("thread_id")
            facts.session = thread if isinstance(thread, str) else None
        elif kind == "item.completed" and isinstance(event.get("item"), dict):
            _codex_item(facts, event["item"])
        elif kind == "turn.completed":
            turns += 1
            _codex_turn(facts, as_dict(event.get("usage")))
        elif kind in {"turn.failed", "error"}:
            detail = as_dict(event.get("error")) or event
            facts.error = str(detail.get("message") or "error")[:160]
            facts.completed = False
    facts.turns = turns or None
    return facts


def inside(path: str, root: str) -> bool:
    """Tell whether `path` is `root` or lies under it.

    A sibling with the same prefix is outside.

    Returns:
        True when `path` is inside `root`.
    """
    return path == root or path.startswith(root.rstrip("/") + "/")


def read_codex_threads(rollouts: list[str]) -> Doc:
    """Total the token use of every thread of one Codex run from its rollout files.

    `codex exec --json` reports the use of the parent thread only. A subagent
    runs as its own thread with its own rollout file, so the run total is the
    sum of the last `token_count` record of each file. `rollouts` holds the
    parent file first. Returns `threads`, `parts` (None when no file has a
    usage record), `child_skill_reads` (the toolkit skills whose `SKILL.md` a
    child thread read), and `child_calls` (the input of each child tool call).
    A call entry of a rollout file holds no exit code, so a child skill read
    counts from the call text alone. The parent thread counts a read only when
    its command exits with code 0.

    Returns:
        The totals as a JSON object with the four keys above.
    """
    parts = {"input": 0, "output": 0, "cache_read": 0, "cache_creation": 0}
    seen = False
    child = RunFacts(harness="codex")
    for index, text in enumerate(rollouts):
        last: Doc = {}
        for event in events(text):
            payload = as_dict(event.get("payload"))
            if payload.get("type") == "token_count":
                last = as_dict(as_dict(payload.get("info")).get("total_token_usage")) or last
            elif index and payload.get("type") in {"custom_tool_call", "function_call"}:
                call = str(payload.get("input") or payload.get("arguments") or "")
                child.touched.append(call[:MAX_CHILD_CALL])
                note_skills(child, wv_shellread.read_call_text(call))
        if last:
            seen = True
            cached = int(last.get("cached_input_tokens") or 0)
            parts["input"] += int(last.get("input_tokens") or 0) - cached
            parts["output"] += int(last.get("output_tokens") or 0)
            parts["cache_read"] += cached
            parts["cache_creation"] += int(last.get("cache_write_input_tokens") or 0)
    return {
        "threads": len(rollouts),
        "parts": parts if seen else None,
        "child_skill_reads": child.skill_reads,
        "child_calls": child.touched,
    }


def read_codex_listing(rollout_text: str, plugin_root: str | None) -> Doc:
    """Read the skill roots and listed skills from a Codex rollout file.

    Returns `roots` (every skill root path), and the counts of listed skills
    under `plugin_root` and elsewhere.

    Returns:
        A JSON object with `roots`, `toolkit`, and `other`.
    """
    listing = ""
    for event in events(rollout_text):
        payload = as_dict(event.get("payload"))
        for block in as_list(payload.get("content")):
            text = block.get("text") if isinstance(block, dict) else None
            if isinstance(text, str) and "<skills_instructions>" in text:
                listing = text
    aliases = dict(ROOT_ALIAS.findall(listing))
    toolkit = other = 0
    for _name, alias in LISTED_SKILL.findall(listing):
        root = aliases.get(alias, "")
        if plugin_root and inside(root, plugin_root):
            toolkit += 1
        else:
            other += 1
    return {"roots": sorted(aliases.values()), "toolkit": toolkit, "other": other}
