"""Read one run's event stream into facts: skill starts, served models, tokens.

Skill activation comes from the event stream, never from the final answer.
`started_skills` counts a Claude Code `Skill` call that has a name and no
error result, and on Codex a skill whose `SKILL.md` a command printed (parent
or child thread, see wv_shellread.py).

Claude Code (`--output-format stream-json`): a skill starts when the model
calls the `Skill` tool and the tool result is not an error. A refused call is
recorded with `ok` false. A `Read` or `Bash` call that opens
`skills/<name>/SKILL.md` is recorded as a direct read in `skill_reads`, not as
a start, because the lean arm can reach a skill only that way.

Codex (`codex exec --json`): Codex has no skill tool. Its instructions tell
the model to open a skill's `SKILL.md` file, so a skill starts when a command
that prints file content (`cat`, `sed`, `head`, and so on) names
`skills/<name>/SKILL.md`. A listing or a test of the file does not start it.
Codex stdout names no model; the served model comes from the provider log,
joined by session id in `wv_pipeline.confirm_models`.

Both: a read of `skills/<name>/references/<file>.md` is recorded as a loaded
reference. The three pull-request tracks route to one `pr` skill, so the
reference shows which procedure ran.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from typing import TYPE_CHECKING, ClassVar

from . import wv_shellread
from .wv_types import Doc, Json, Record

if TYPE_CHECKING:
    from collections.abc import Iterable

SYNTHETIC_MODEL = "<synthetic>"
PLUGIN = "project-toolkit"
SKILL_FILE = re.compile(r"skills/([A-Za-z0-9_.-]+)/SKILL\.md")
REFERENCE_FILE = re.compile(r"skills/([A-Za-z0-9_.-]+)/references/([A-Za-z0-9_.-]+)\.md")
SYSTEM_SKILL = re.compile(r"skills/\.system/")
LISTED_SKILL = re.compile(r"^- ([A-Za-z0-9_:.-]+): .*\(file: (r\d+)/", re.MULTILINE)
ROOT_ALIAS = re.compile(r"^- `(r\d+)` = `([^`]+)`", re.MULTILINE)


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


def _dict(value: Json) -> Doc:
    """Return `value` when it is a dict, else an empty dict.

    Returns:
        The dict, or an empty dict.
    """
    return value if isinstance(value, dict) else {}


def _list(value: Json) -> list[Json]:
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


# Arguments of the file tools that name a path or a search pattern.
PATH_ARGS = ("file_path", "notebook_path", "path", "pattern")
MAX_CHILD_CALL = 2000


def _note_references(facts: RunFacts, text: str) -> None:
    for match in REFERENCE_FILE.finditer(text):
        ref = f"{match.group(1)}/{match.group(2)}"
        if ref not in facts.references:
            facts.references.append(ref)


def _note_skills(facts: RunFacts, text: str) -> None:
    if SYSTEM_SKILL.search(text):
        return
    found = dict.fromkeys(match.group(1) for match in SKILL_FILE.finditer(text))
    facts.skill_reads.extend(name for name in found if name not in facts.skill_reads)


def _note_paths(facts: RunFacts, text: str) -> None:
    _note_references(facts, text)
    _note_skills(facts, text)


def _note_command(facts: RunFacts, command: str) -> None:
    """Note references named anywhere, and skill files only where a command prints them."""
    _note_references(facts, command)
    _note_skills(facts, wv_shellread.read_text(command))


def _result_text(block: Doc) -> str:
    content = block.get("content")
    if isinstance(content, list):
        return " ".join(str(part.get("text", "")) for part in content if isinstance(part, dict))
    return content if isinstance(content, str) else ""


def _claude_tool_use(facts: RunFacts, block: Doc, pending: dict[str, int]) -> None:
    facts.tool_calls += 1
    name = block.get("name")
    args = _dict(block.get("input"))
    if name == "Skill":
        skill = bare(str(args.get("skill") or args.get("command") or ""))
        pending[str(block.get("id"))] = len(facts.skill_calls)
        facts.skill_calls.append({"skill": skill, "ok": True, "result": ""})
    elif name in {"Agent", "Task"}:
        facts.agent_calls.append(bare(str(args.get("subagent_type") or "")))
    elif name == "Bash":
        command = str(args.get("command") or "")
        facts.commands.append(command)
        _note_paths(facts, command)
    else:
        targets = [str(args[key]) for key in PATH_ARGS if args.get(key)]
        facts.touched.extend(targets)
        if name == "Read":
            _note_paths(facts, " ".join(targets))


def _claude_init(facts: RunFacts, event: Doc) -> None:
    facts.session = event.get("session_id") if isinstance(event.get("session_id"), str) else None
    version = event.get("claude_code_version")
    facts.cli_version = version if isinstance(version, str) else None
    skills = [s for s in _list(event.get("skills")) if isinstance(s, str)]
    facts.listed_toolkit_skills = sum(1 for s in skills if s.startswith(f"{PLUGIN}:"))
    facts.listed_other_skills = len(skills) - facts.listed_toolkit_skills
    agents = [a for a in _list(event.get("agents")) if isinstance(a, str)]
    facts.listed_agents = sum(1 for a in agents if a.startswith(f"{PLUGIN}:"))
    facts.memory_paths = _memory_paths(event.get("memory_paths"))


def _memory_paths(raw: Json) -> list[str]:
    values: Iterable[Json] = raw.values() if isinstance(raw, dict) else _list(raw)
    return [str(v) for v in values if v]


def _claude_result(facts: RunFacts, event: Doc) -> None:
    failed = bool(event.get("is_error", False))
    facts.completed = not failed
    if failed:
        facts.error = str(event.get("subtype") or "error")[:120]
    turns = event.get("num_turns")
    facts.turns = turns if isinstance(turns, int) else None
    cost = event.get("total_cost_usd")
    facts.cost_usd = float(cost) if isinstance(cost, (int, float)) else None
    usage = event.get("modelUsage")
    if not isinstance(usage, dict) or not usage:
        return
    parts = {"input": 0, "output": 0, "cache_read": 0, "cache_creation": 0}
    keys = {
        "input": "inputTokens",
        "output": "outputTokens",
        "cache_read": "cacheReadInputTokens",
        "cache_creation": "cacheCreationInputTokens",
    }
    facts.served_models.extend(model for model in usage if model not in facts.served_models)
    for row in usage.values():
        for part, key in keys.items():
            value = row.get(key) if isinstance(row, dict) else None
            parts[part] += value if isinstance(value, int) else 0
    facts.token_parts = parts
    facts.tokens = sum(parts.values())


def _claude_assistant(facts: RunFacts, message: Doc, pending: dict[str, int]) -> None:
    model = message.get("model")
    is_new = model not in facts.served_models
    if model != SYNTHETIC_MODEL:
        facts.model_events += 1
    if isinstance(model, str) and model not in {"", SYNTHETIC_MODEL} and is_new:
        facts.served_models.append(model)
    for block in _list(message.get("content")):
        if isinstance(block, dict) and block.get("type") == "tool_use":
            _claude_tool_use(facts, block, pending)


def _claude_user(facts: RunFacts, message: Doc, pending: dict[str, int]) -> None:
    for block in _list(message.get("content")):
        if not isinstance(block, dict) or block.get("type") != "tool_result":
            continue
        index = pending.pop(str(block.get("tool_use_id")), None)
        if index is not None:
            facts.skill_calls[index]["ok"] = not block.get("is_error", False)
            facts.skill_calls[index]["result"] = _result_text(block)[:200]


def parse_claude(stdout: str) -> RunFacts:
    """Read a Claude Code stream-json transcript.

    Returns:
        The facts the stream shows.
    """
    facts = RunFacts(harness="claude")
    pending: dict[str, int] = {}
    for event in events(stdout, facts):
        kind = event.get("type")
        message = _dict(event.get("message"))
        if kind == "system" and event.get("subtype") == "init":
            _claude_init(facts, event)
        elif kind == "assistant":
            _claude_assistant(facts, message, pending)
        elif kind == "user":
            _claude_user(facts, message, pending)
        elif kind == "result":
            _claude_result(facts, event)
    return facts


def _codex_item(facts: RunFacts, item: Doc) -> None:
    kind = item.get("type")
    if kind == "error":
        return  # the CLI writes this item for a failure, which is not model output
    facts.model_events += 1  # every other completed item is output of the model
    if kind == "command_execution":
        facts.tool_calls += 1
        command = str(item.get("command") or "")
        facts.commands.append(command)
        _note_command(facts, command)
    elif kind in {"file_change", "mcp_tool_call", "web_search"}:
        facts.tool_calls += 1
        changes = [c for c in _list(item.get("changes")) if isinstance(c, dict)]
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
            _codex_turn(facts, _dict(event.get("usage")))
        elif kind in {"turn.failed", "error"}:
            detail = _dict(event.get("error")) or event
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

    Returns:
        The totals as a JSON object with the four keys above.
    """
    parts = {"input": 0, "output": 0, "cache_read": 0, "cache_creation": 0}
    seen = False
    child = RunFacts(harness="codex")
    for index, text in enumerate(rollouts):
        last: Doc = {}
        for event in events(text):
            payload = _dict(event.get("payload"))
            if payload.get("type") == "token_count":
                last = _dict(_dict(payload.get("info")).get("total_token_usage")) or last
            elif index and payload.get("type") in {"custom_tool_call", "function_call"}:
                call = str(payload.get("input") or payload.get("arguments") or "")
                child.touched.append(call[:MAX_CHILD_CALL])
                _note_skills(child, wv_shellread.read_call_text(call))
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
        payload = _dict(event.get("payload"))
        for block in _list(payload.get("content")):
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
