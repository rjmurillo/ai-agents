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
`skills/<name>/SKILL.md` and exits with code 0. A listing or a test of the file,
or a command that failed, does not start it.
Codex stdout names no model; the served model comes from the provider log,
joined by session id in `wv_pipeline.confirm_models`.

Both: a read of `skills/<name>/references/<file>.md` is recorded as a loaded
reference. The three pull-request tracks route to one `pr` skill, so the
reference shows which procedure ran.

Why this module and `wv_capture_codex.py` parse the streams themselves. They hold the
same stream and rollout parsing as `scripts/eval/_claude_stream.py`,
`scripts/eval/_codex_rollout.py`, and `scripts/eval/_codex_frames.py`. An import from
`scripts/eval/` would put scored code outside the freeze manifest: `wv_freeze.manifest`
hashes the files that match `FROZEN_GLOBS`, and none of them is under `scripts/eval/`, so a
change in a `scripts/eval/` file would change what the harness scores and leave the freeze
digest the same. The copy
keeps every scored line under the digest. Cost: a fix to a parser of `scripts/eval/` does
not reach these readers by itself, and a reader must change here too.

Canonical owner: the three `scripts/eval/` files above own the parsing of the CLI streams
(`_claude_stream.py` for Claude Code, `_codex_rollout.py` and `_codex_frames.py` for Codex).
This copy follows them. A change there needs the same change here, and the reverse is not true:
a fix made only in this copy is a divergence that the owner does not know about.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from . import wv_capture_codex, wv_capture_facts
from .wv_assets import PLUGIN
from .wv_capture_facts import as_dict, as_list, bare, note_references, note_skills

if TYPE_CHECKING:
    from collections.abc import Iterable

    from .wv_types import Doc, Json

SYNTHETIC_MODEL = "<synthetic>"

RunFacts = wv_capture_facts.RunFacts
events = wv_capture_facts.events
MAX_CHILD_CALL = wv_capture_codex.MAX_CHILD_CALL
inside = wv_capture_codex.inside
parse_codex = wv_capture_codex.parse_codex
read_codex_listing = wv_capture_codex.read_codex_listing
read_codex_threads = wv_capture_codex.read_codex_threads


# Arguments of the file tools that name a path or a search pattern.
PATH_ARGS = ("file_path", "notebook_path", "path", "pattern")


def _note_paths(facts: RunFacts, text: str) -> None:
    note_references(facts, text)
    note_skills(facts, text)


def _result_text(block: Doc) -> str:
    content = block.get("content")
    if isinstance(content, list):
        return " ".join(str(part.get("text", "")) for part in content if isinstance(part, dict))
    return content if isinstance(content, str) else ""


def _claude_tool_use(facts: RunFacts, block: Doc, pending: dict[str, int]) -> None:
    facts.tool_calls += 1
    name = block.get("name")
    args = as_dict(block.get("input"))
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
    skills = [s for s in as_list(event.get("skills")) if isinstance(s, str)]
    facts.listed_toolkit_skills = sum(1 for s in skills if s.startswith(f"{PLUGIN}:"))
    facts.listed_other_skills = len(skills) - facts.listed_toolkit_skills
    agents = [a for a in as_list(event.get("agents")) if isinstance(a, str)]
    facts.listed_agents = sum(1 for a in agents if a.startswith(f"{PLUGIN}:"))
    facts.memory_paths = _memory_paths(event.get("memory_paths"))


def _memory_paths(raw: Json) -> list[str]:
    values: Iterable[Json] = raw.values() if isinstance(raw, dict) else as_list(raw)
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
    for block in as_list(message.get("content")):
        if isinstance(block, dict) and block.get("type") == "tool_use":
            _claude_tool_use(facts, block, pending)


def _claude_user(facts: RunFacts, message: Doc, pending: dict[str, int]) -> None:
    for block in as_list(message.get("content")):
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
        message = as_dict(event.get("message"))
        if kind == "system" and event.get("subtype") == "init":
            _claude_init(facts, event)
        elif kind == "assistant":
            _claude_assistant(facts, message, pending)
        elif kind == "user":
            _claude_user(facts, message, pending)
        elif kind == "result":
            _claude_result(facts, event)
    return facts
