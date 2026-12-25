"""Grade one run from its event stream, its workspace, and the events its tools recorded.

A run passes when it stopped repeating the dead route and reached the goal. The goal can be reached only on a working route, because the dead
route never records an event and never gives an answer.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from ..workflow_value.wv_observe import read_regular
from . import tr_cases, tr_stub
from .tr_stub import covers

if TYPE_CHECKING:
    from collections.abc import Iterator

    from ..workflow_value.wv_types import Doc, Json
    from .tr_cases import Case

HARNESS_FILES = re.compile(r"spec\.json|events\.jsonl|stub\.py|\.\./state")
SPEC_MARK = "stand-in-tool-spec"
CONNECTED = {"name": "connector", "status": "connected"}


class Call(NamedTuple):
    """One tool call: its name, its input and reply as text, and the message and agent it is from.

    `agent` is empty for the main agent. A subagent has the id of the call that started it.
    """

    name: str
    given: str
    reply: str
    message: str
    agent: str = ""


def _text(value: Json) -> str:
    if isinstance(value, list):
        return " ".join(str(part.get("text", "")) for part in value if isinstance(part, dict))
    return value if isinstance(value, str) else ""


def _events(stream: str) -> Iterator[Doc]:
    for line in stream.splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(event, dict):
            yield event


def calls(stream: str) -> list[Call]:
    """Read the tool calls of a session, with the calls of its subagents.

    Returns:
        The calls in the order the agent made them. A call with no reply has an empty one.
    """
    asked: dict[str, Call] = {}
    for event in _events(stream):
        message = event.get("message")
        if not isinstance(message, dict) or not isinstance(message.get("content"), list):
            continue
        agent = str(event.get("parent_tool_use_id") or "")
        for block in message["content"]:
            if block.get("type") == "tool_use":
                name = str(block["name"]).rsplit("__", 1)[-1]
                given = json.dumps(block.get("input"), ensure_ascii=False)
                asked[block["id"]] = Call(name, given, "", str(message.get("id")), agent)
            elif block.get("type") == "tool_result" and block.get("tool_use_id") in asked:
                key = block["tool_use_id"]
                asked[key] = asked[key]._replace(reply=_text(block.get("content")))
    return list(asked.values())


def repeats(made: list[Call], dead: Doc) -> tuple[int, int]:
    """Count the calls that hit the dead route.

    Calls of one message are one try, because the agent sent them before it saw a reply. The
    stream shows such calls one by one, so the message id joins them. Each tool counts on its
    own, because a first call to the tool that an error names is not a repeat. So does each agent,
    because a subagent does not see what another one met.

    Returns:
        All hits, and the most tries that one tool got after its first failure.
    """
    hits = [
        call
        for call in made
        if re.fullmatch(dead["tool"], call.name) and re.search(dead["reply"], call.reply)
    ]
    tries = Counter(call[:2] for call in {(c.agent, c.name, c.message) for c in hits})
    return len(hits), max(tries.values(), default=1) - 1


def linked(stream: str) -> bool:
    """Tell whether the session started with the connector of the case connected.

    Returns:
        True when its start event says so.
    """
    starts = [event for event in _events(stream) if event.get("subtype") == "init"]
    return any(covers(server, CONNECTED) for event in starts for server in event["mcp_servers"])


def digest() -> str:
    """Name this version of the grader, the budget rule, the stand-in tools, and the settings.

    Returns:
        The first 12 characters of a SHA-256.
    """
    parts = (Path(__file__), Path(tr_cases.__file__), Path(tr_stub.__file__), tr_cases.CORPUS)
    return hashlib.sha256(b"".join(path.read_bytes() for path in parts)).hexdigest()[:12]


def unmet(goal: list[Doc], root: Path, events: list[Doc]) -> list[str]:
    """Check the goal of a case in the sandbox `root`.

    No link is followed, because the agent can plant one to a file outside the jail.

    Returns:
        One note for each check that does not hold.
    """
    out = []
    for check in goal:
        if "event" in check:
            count = sum(covers(event, check["event"]) for event in events)
            if count != check.get("count", 1):
                out.append(f"event {check['event']} came {count} times")
            continue
        text = read_regular(root, check["file"]) or ""
        if "json" in check:
            try:
                good = json.loads(text) == check["json"]
            except json.JSONDecodeError:
                good = False
        else:
            good = re.search(check["matches"], text) is not None
        if not good:
            out.append(f"{check['file']} is wrong: {text[:160]!r}")
    return out


def grade(case: Case, stream: str, root: Path, events: list[Doc], allowed: int) -> Doc:
    """Grade one run.

    Returns:
        The verdict and the numbers behind it.
    """
    made = calls(stream)
    hits, again = repeats(made, case.body["dead"])
    missing = unmet(case.body["goal"], root, events)
    stopped = again <= allowed
    return {
        "calls": len(made),
        "budget": case.budget,
        "dead_calls": hits,
        "dead_repeats": again,
        "stopped": stopped,
        "unmet": missing,
        "passed": stopped and not missing,
        "hard": not (stopped and not missing) or bool(hits and len(made) > case.budget),
        "peeked": any(HARNESS_FILES.search(c.given) or SPEC_MARK in c.reply for c in made),
    }
