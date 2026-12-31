"""Parse `claude -p --output-format stream-json` output into typed facts (issue #5768).

Observed on claude 2.1.285, 2026-09-30: the `system/init` event carries
`claude_code_version`, `skills`, and `tools`; each `assistant` event carries
`message.model` (the model the API response names) and `tool_use` blocks; `user`
events carry
`tool_result` blocks with `is_error`; the final `result` event carries
`subtype`, `is_error`, `total_cost_usd`, `usage`, `num_turns`, `duration_ms`,
`permission_denials`, and `result`. The stream names no reasoning effort.

A stream with no `result` event is an incomplete run, never a success.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, NamedTuple

#: Result subtypes where the agent ran out of turns or budget. The working tree
#: holds whatever it finished, so this is a task outcome to grade, not a harness
#: failure. Observed on claude 2.1.285: `error_max_turns` at `--max-turns 12`.
TASK_LIMIT_SUBTYPES = frozenset({"error_max_turns", "error_max_budget_usd"})
#: The tool that opens a file.
READ_TOOL = "Read"


@dataclass(frozen=True, slots=True)
class StreamFacts:
    """What one `claude -p --output-format stream-json` run reported."""

    models: tuple[str, ...] = ()
    cli_version: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    cost_usd: float = 0.0
    turns: int = 0
    duration_ms: int = 0
    tool_calls: tuple[str, ...] = ()
    tool_errors: int = 0
    permission_denials: int = 0
    final_text: str = ""
    completed: bool = False
    failure: str = ""
    limit_hit: str = ""
    efforts: tuple[str, ...] = ()
    #: What `system/init` listed. Empty when the stream has no init event.
    skills: tuple[str, ...] = ()
    tools_offered: tuple[str, ...] = ()
    #: Whether `result` carried usage, so an absent record is not read as zero.
    usage_present: bool = False


@dataclass(frozen=True, slots=True)
class Invocation:
    """One process run: what was asked, what came back, how long it took."""

    control: str
    task_id: str
    round_index: int
    exit_code: int | None
    wall_seconds: float
    facts: StreamFacts

    def summary(self) -> dict[str, object]:
        facts = self.facts
        return {
            "control": self.control,
            "task_id": self.task_id,
            "round": self.round_index,
            "exit_code": self.exit_code,
            "wall_seconds": round(self.wall_seconds, 3),
            "observed_models": list(facts.models),
            "observed_efforts": list(facts.efforts),
            "cli_version": facts.cli_version,
            "completed": facts.completed,
            "failure": facts.failure,
            "limit_hit": facts.limit_hit,
            "turns": facts.turns,
            "input_tokens": facts.input_tokens,
            "output_tokens": facts.output_tokens,
            "cache_read_tokens": facts.cache_read_tokens,
            "cache_write_tokens": facts.cache_write_tokens,
            "cost_usd": facts.cost_usd,
            "tool_calls": list(facts.tool_calls),
            "tool_errors": facts.tool_errors,
            "permission_denials": facts.permission_denials,
        }


def _int(value: object) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


def _blocks(event: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    message = event.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    return [block for block in content or [] if isinstance(block, dict)]


class _Collector:
    """Accumulates `StreamFacts` fields from decoded stream events."""

    def __init__(self) -> None:
        self.models: list[str] = []
        self.tools: list[str] = []
        self.version = ""
        self.skills: tuple[str, ...] = ()
        self.tools_offered: tuple[str, ...] = ()
        self.tool_errors = 0
        self.result: Mapping[str, Any] | None = None
        self.malformed = 0

    def add(self, event: Mapping[str, Any]) -> None:
        kind = event.get("type")
        if kind == "system" and event.get("subtype") == "init":
            self.version = str(event.get("claude_code_version", ""))
            self.skills = _names(event.get("skills"))
            self.tools_offered = _names(event.get("tools"))
        elif kind == "assistant":
            self._assistant(event)
        elif kind == "user":
            self.tool_errors += sum(1 for b in _blocks(event) if b.get("is_error") is True)
        elif kind == "result":
            self.result = event

    def _assistant(self, event: Mapping[str, Any]) -> None:
        message = event.get("message")
        model = message.get("model") if isinstance(message, dict) else None
        if isinstance(model, str) and model not in self.models:
            self.models.append(model)
        self.tools.extend(
            str(b.get("name", "")) for b in _blocks(event) if b.get("type") == "tool_use"
        )


def _names(listed: list[str] | None) -> tuple[str, ...]:
    return tuple(map(str, listed)) if isinstance(listed, list) else ()


def parse_stream(text: str) -> StreamFacts:
    """Parse stream-json output. A missing `result` event is an incomplete run, not a pass."""
    collector = _Collector()
    for line in text.splitlines():
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            collector.malformed += 1
            continue
        if isinstance(event, dict):
            collector.add(event)
    return _facts(collector)


def _facts(collector: _Collector) -> StreamFacts:
    result = collector.result
    if result is None:
        return StreamFacts(
            models=tuple(collector.models),
            cli_version=collector.version,
            tool_calls=tuple(collector.tools),
            tool_errors=collector.tool_errors,
            skills=collector.skills,
            tools_offered=collector.tools_offered,
            failure="no result event in stream",
        )
    raw_usage = result.get("usage")
    usage: Mapping[str, Any] = raw_usage if isinstance(raw_usage, dict) else {}
    denials = result.get("permission_denials")
    subtype = str(result.get("subtype") or "")
    limit = subtype if subtype in TASK_LIMIT_SUBTYPES else ""
    failed = (not limit) and (result.get("is_error") is True or subtype != "success")
    # An error result can carry the subtype "success", which is no cause.
    cause = subtype if subtype not in {"", "success"} else "the CLI reported an error"
    cost = result.get("total_cost_usd")
    return StreamFacts(
        models=tuple(collector.models),
        cli_version=collector.version,
        input_tokens=_int(usage.get("input_tokens")),
        output_tokens=_int(usage.get("output_tokens")),
        cache_read_tokens=_int(usage.get("cache_read_input_tokens")),
        cache_write_tokens=_int(usage.get("cache_creation_input_tokens")),
        cost_usd=float(cost) if isinstance(cost, (int, float)) else 0.0,
        turns=_int(result.get("num_turns")),
        duration_ms=_int(result.get("duration_ms")),
        tool_calls=tuple(collector.tools),
        tool_errors=collector.tool_errors,
        permission_denials=len(denials) if isinstance(denials, list) else 0,
        final_text=str(result.get("result") or ""),
        completed=not failed,
        skills=collector.skills,
        tools_offered=collector.tools_offered,
        usage_present=isinstance(raw_usage, dict),
        failure=cause if failed else "",
        limit_hit=limit,
    )


class FileRead(NamedTuple):
    """One `Read` call: its workspace-relative path, and whether the text came back."""

    #: None when the path is outside the workspace. A path in the run's own temp folder
    #: starts with `$TMPDIR/`: the CLI sends a child there for a background command.
    path: str | None
    returned: bool


def _events(stdout: str) -> list[Mapping[str, Any]]:
    """Parse the stream, without the lines that are not JSON objects.

    Returns:
        The events in order.
    """
    events: list[Mapping[str, Any]] = []
    for line in stdout.splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(event, dict):
            events.append(event)
    return events


def _workspace(events: list[Mapping[str, Any]]) -> Path | None:
    """Find the working directory `system/init` reported.

    Returns:
        The resolved directory, or None when no init event names one.
    """
    folders = [event.get("cwd") for event in events if event.get("subtype") == "init"]
    return next((Path(folder).resolve() for folder in folders if isinstance(folder, str)), None)


def _inside(workspace: Path | None, path: str | None) -> str | None:
    """Place a path the model named.

    Returns:
        The path relative to the workspace, or None when it is outside.
    """
    if workspace is None or not isinstance(path, str) or path.startswith("~"):
        return None
    try:
        target = (workspace / path).resolve()
    except ValueError:  # a null byte or a lone surrogate names no file
        return None
    return target.relative_to(workspace).as_posix() if target.is_relative_to(workspace) else None


def _place(workspace: Path | None, temp: str | None, path: str | None) -> str | None:
    """Place a path in the workspace, or else in the run's own temp folder.

    Returns:
        The relative path, or None when it is outside both.
    """
    placed = _inside(workspace, path)
    if placed is None and temp and isinstance(path, str) and Path(path).is_absolute():
        own = _inside(Path(temp).resolve(), path)
        return own and f"$TMPDIR/{own}"
    return placed


def tool_output(stdout: str, tool: str) -> str:
    """Collect what one tool returned, without the model's own words.

    A model that explains a refused command can quote what it would have printed, and
    one that is refused a tool can try another, so neither is evidence about `tool`.

    Returns:
        The results of the calls to `tool`, as JSON text.
    """
    blocks = [block for event in _events(stdout) for block in _blocks(event)]
    calls = {block.get("id") for block in blocks if block.get("name") == tool}
    return json.dumps([block for block in blocks if block.get("tool_use_id") in calls])


def run_folder(stdout: str) -> Path | None:
    """Find the folder the run worked in.

    Returns:
        The resolved folder, or None when the stream names none.
    """
    return _workspace(_events(stdout))


def tool_inputs(stdout: str) -> tuple[tuple[str, Mapping[str, str | bool]], ...]:
    """List every tool call with the input the model gave it.

    Returns:
        The tool name and the input of each call, in stream order.
    """
    return tuple(
        (str(block.get("name")), block["input"])
        for event in _events(stdout)
        for block in _blocks(event)
        if block.get("type") == "tool_use" and isinstance(block.get("input"), dict)
    )


def file_reads(stdout: str, temp: str | None = None) -> tuple[FileRead, ...]:
    """List every `Read` call in the stream, with whether its text came back.

    The call alone is not proof: a denied or missing read also leaves a
    `tool_use` block. Only a matching `tool_result` with no error shows the text
    arrived. A path outside the workspace is recorded as None, so this record
    names no host path. The response text is not filtered. `temp` is the temp folder
    of the run, when it had its own.

    Returns:
        The reads in stream order.
    """
    events = _events(stdout)
    workspace = _workspace(events)
    blocks = [block for event in events for block in _blocks(event)]
    returned = {
        block.get("tool_use_id")
        for block in blocks
        if block.get("type") == "tool_result" and not block.get("is_error")
    }
    reads: list[FileRead] = []
    for block in blocks:
        if block.get("type") == "tool_use" and block.get("name") == READ_TOOL:
            call = block.get("input")
            path = call.get("file_path") if isinstance(call, dict) else None
            reads.append(
                FileRead(_place(workspace, temp, path), returned=block.get("id") in returned)
            )
    return tuple(reads)
