"""Turn the stream of one Claude Code run into the parts of a run record.

A run can stop at any byte, so a line that does not parse is skipped and every
event before it still counts.
"""

from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING, Any, NamedTuple, TypeAlias

if TYPE_CHECKING:
    from scripts.friction_judge.schema import JsonValue

OUTPUT_CHARS = 4000
EVIDENCE_CHARS = 300
#: Claude Code moves a slow command to the background, or keeps a long output in a file.
MOVED = re.compile(r"\ACommand did not complete within .* moved to the background")
SAVED = "<persisted-output>"
EXIT_CODE = re.compile(r"\AExit code (\d+)")
#: What a denied call prints. A Bash call can swallow the error and still exit 0.
DENIALS = (
    ("github", re.compile(r"cradle: denied:")),
    (
        "network",
        re.compile(
            r"cradle: refused:|Could not resolve host|Temporary failure in name resolution"
            r"|Name or service not known|Network is unreachable"
        ),
    ),
    ("filesystem", re.compile(r"Read-only file system")),
)
REFUSALS = (
    ("hook", re.compile(r"hook (?:blocking )?error|blocked by (?:a )?\w*\s?hook", re.IGNORECASE)),
    ("permissions", re.compile(r"Permission to use .* denied|requires approval|permission rule")),
)

Event: TypeAlias = dict[str, Any]


class Transcript(NamedTuple):
    """What the stream says. ``result`` is empty when the run did not finish."""

    start: Event
    actions: list[Event]
    compactions: list[Event]
    result: Event
    last_text: str


def read_events(raw: bytes) -> list[Event]:
    """Split the stream. Only a newline ends an event.

    Returns:
        Each event that parses.
    """
    events = []
    for line in raw.split(b"\n"):
        try:
            event = json.loads(line)
        except (ValueError, RecursionError):
            continue
        if isinstance(event, dict):
            events.append(event)
    return events


def _block_text(block: Event) -> str:
    """A search for tools answers with their names, and a picture has no text at all.

    Returns:
        The text of a block, or what shows that the tool answered.
    """
    kind = block.get("type")
    if kind is None or kind == "text":
        return str(block.get("text") or "")
    return str(block.get("tool_name") or f"[{kind}]")


def _text(content: JsonValue) -> str:
    if isinstance(content, list):
        return "\n".join(_block_text(block) for block in content if isinstance(block, dict))
    return content if isinstance(content, str) else ""


def _blocks(event: Event) -> list[Event]:
    message = event.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    return [b for b in content if isinstance(b, dict)] if isinstance(content, list) else []


def _exit_code(
    tool: str, call: Event, output: str | None, *, is_error: bool
) -> tuple[int | None, str]:
    """Claude Code reports an exit code only for a failed command.

    Returns:
        The code, and how it is known.
    """
    found = EXIT_CODE.match(output or "")
    known: tuple[int | None, str] = (None, "unknown")
    if tool != "Bash":
        known = (None, "not_applicable")
    elif output is None or call.get("run_in_background") or MOVED.match(output):
        pass
    elif not is_error:
        known = (0, "inferred")
    elif found:
        known = (int(found[1]), "reported")
    return known


def _denial(tool: str, output: str, *, is_error: bool) -> tuple[str, str]:
    """Look for the text of a denial. A log that quotes an old denial matches too.

    Returns:
        What denied the call, and the line that shows it.
    """
    kinds = (DENIALS if tool == "Bash" else ()) + (REFUSALS if is_error else ())
    for kind, pattern in kinds:
        for line in output.split("\n"):
            if pattern.search(line):
                return kind, line.strip()[:EVIDENCE_CHARS]
    return "none", ""


def _shorten(text: str) -> str:
    half = OUTPUT_CHARS // 2
    return text if len(text) <= OUTPUT_CHARS else f"{text[:half]}\n[...]\n{text[-half:]}"


def _model(event: Event) -> str | None:
    message = event.get("message")
    name = message.get("model") if isinstance(message, dict) else None
    return name if isinstance(name, str) and name else None


def _action(
    index: int, call: Event, made_by: tuple[str, str | None], answer: Event | None
) -> Event:
    tool = str(call.get("name"))
    held = call.get("input")
    given: Event = held if isinstance(held, dict) else {}
    output = _text(answer.get("content")) if answer else None
    is_error = bool(answer and answer.get("is_error"))
    code, source = _exit_code(tool, given, output, is_error=is_error)
    # An empty success must not look like a call that got no result.
    silent = answer is not None and not output and not is_error and code is None
    text = "[empty]" if silent else output or ""
    denied_by, evidence = _denial(tool, text, is_error=is_error)
    return {
        "index": index,
        "id": str(call.get("id")),
        "actor": made_by[0],
        "model": made_by[1],
        "tool": tool,
        "input": given,
        "exit_code": code,
        "exit_code_source": source,
        "is_error": is_error,
        "denied": denied_by != "none",
        "denied_by": denied_by,
        "denied_evidence": evidence,
        "output": _shorten(text),
        "output_truncated": len(text) > OUTPUT_CHARS or text.startswith(SAVED),
    }


def _compaction(event: Event, before: int) -> Event:
    held = event.get("compact_metadata")
    details: Event = held if isinstance(held, dict) else {}
    tokens = details.get("pre_tokens")
    return {
        "before_action": before,
        "trigger": str(details.get("trigger") or "unknown"),
        "tokens_before": tokens if isinstance(tokens, int) else None,
    }


def _answers(events: list[Event]) -> dict[str, Event]:
    return {
        str(block.get("tool_use_id")): block
        for event in events
        if event.get("type") == "user"
        for block in _blocks(event)
        if block.get("type") == "tool_result"
    }


def read_transcript(raw: bytes) -> Transcript:
    """Read what one run did.

    Returns:
        The actions, compactions, and result of a stream.
    """
    events = read_events(raw)
    answers = _answers(events)
    start: Event = {}
    result: Event = {}
    actions: list[Event] = []
    compactions: list[Event] = []
    last_text = ""
    for event in events:
        kind = event.get("type"), event.get("subtype")
        if kind == ("system", "init"):
            start = start or event
        elif kind == ("system", "compact_boundary"):
            compactions.append(_compaction(event, len(actions)))
        elif kind[0] == "result":
            result = event
        elif kind[0] == "assistant":
            actor = str(event.get("parent_tool_use_id") or "main")
            made_by = actor, _model(event)
            for block in _blocks(event):
                if block.get("type") == "tool_use":
                    answer = answers.get(str(block.get("id")))
                    actions.append(_action(len(actions), block, made_by, answer))
                elif block.get("type") == "text" and actor == "main":
                    last_text = str(block.get("text"))
    return Transcript(start, actions, compactions, result, last_text)
