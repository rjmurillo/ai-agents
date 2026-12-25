"""The stand-in tools of one case: an MCP server and command-line programs.

One copy runs inside the jail of a run, with the standard library only. Its modes:

  mcp           serve the connector tools of the case over standard input and output.
  bin NAME ...  answer as the command-line program NAME.

The spec file names every reply. The first rule whose conditions all hold answers a call.
A reply can record an event, and a later rule can depend on it, so a merge stays merged.
"""

from __future__ import annotations

import fcntl
import json
import re
import sys
from pathlib import Path
from typing import Any

Doc = dict[str, Any]
NO_RECORD: Doc = {"text": "no such record", "exit": 1}
NO_TOOL: Doc = {"rules": [{"text": "no such tool", "exit": 1}]}


def fill(text: str, args: Doc) -> str:
    """Put the call arguments into the `{name}` slots of a text.

    Returns:
        The text with each known slot replaced.
    """
    return re.sub(r"\{(\w+)\}", lambda hit: str(args.get(hit[1], hit[0])), text)


def fill_event(event: Doc, args: Doc) -> Doc:
    """Put the call arguments into the values of an event.

    Returns:
        The event, with each value as text.
    """
    return {key: fill(str(value), args) for key, value in event.items()}


def covers(event: Doc, wanted: Doc) -> bool:
    """Tell whether `event` holds every field of `wanted`.

    Returns:
        True when each wanted value matches as text.
    """
    return all(str(event.get(key)) == str(value) for key, value in wanted.items())


class World:
    """The spec of a case and the events its tools recorded so far."""

    def __init__(self, spec: Doc, log: Path) -> None:
        self.spec = spec
        self.log = log

    def events(self) -> list[Doc]:
        """Return the recorded events, oldest first.

        Returns:
            One mapping for each event.
        """
        if not self.log.is_file():
            return []
        return [json.loads(line) for line in self.log.read_text(encoding="utf-8").splitlines()]

    def holds(self, rule: Doc, args: Doc) -> bool:
        """Tell whether a rule answers a call with `args`.

        Returns:
            True when the arguments match and the recorded events allow it.
        """
        when = rule.get("when") or {}
        events = self.events()
        needs = [fill_event(item, args) for item in rule.get("after") or ()]
        bars = [fill_event(item, args) for item in rule.get("unless") or ()]
        return (
            all(re.search(str(p), str(args.get(k, ""))) for k, p in when.items())
            and all(any(covers(e, n) for e in events) for n in needs)
            and not any(covers(e, b) for e in events for b in bars)
        )

    def answer(self, rules: list[Doc], args: Doc) -> tuple[str, int]:
        """Answer one call and record its event.

        Returns:
            The reply text and an exit code. A code other than 0 is a failure.
        """
        self.log.touch()
        with self.log.open("a", encoding="utf-8") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)
            rule = next((item for item in rules if self.holds(item, args)), NO_RECORD)
            if "record" in rule:
                handle.write(json.dumps(fill_event(rule["record"], args), sort_keys=True) + "\n")
            return fill(rule["text"], args), rule.get("exit") or 0


def listed(tools: Doc) -> list[Doc]:
    """Describe the connector tools for an MCP client.

    Returns:
        One entry for each tool.
    """
    return [
        {
            "name": name,
            "description": tool["description"],
            "inputSchema": {
                "type": "object",
                "properties": tool.get("properties") or {},
                "required": tool.get("required") or [],
            },
        }
        for name, tool in tools.items()
    ]


def reply(world: World, message: Doc) -> Doc:
    """Build the result of one MCP request.

    Returns:
        The `result` member of the response.
    """
    params = message.get("params") or {}
    match message.get("method"):
        case "initialize":
            return {
                "protocolVersion": params["protocolVersion"],
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "connector", "version": "1"},
            }
        case "tools/list":
            return {"tools": listed(world.spec["tools"])}
        case "tools/call":
            tool = world.spec["tools"].get(params["name"], NO_TOOL)
            text, code = world.answer(tool["rules"], params.get("arguments") or {})
            return {"content": [{"type": "text", "text": text}], "isError": code != 0}
        case _:
            return {}


def serve(world: World) -> None:
    """Answer MCP requests until the input ends."""
    for line in sys.stdin:
        message = json.loads(line)
        if message.get("id") is not None:
            out = {"jsonrpc": "2.0", "id": message["id"], "result": reply(world, message)}
            print(json.dumps(out), flush=True)


def main(argv: list[str]) -> int:
    """Run one mode.

    Returns:
        The exit code.
    """
    home = Path(argv[0])
    spec = json.loads((home / "state" / "spec.json").read_text(encoding="utf-8"))
    world = World(spec, home / "events.jsonl")
    if argv[1] == "mcp":
        serve(world)
        return 0
    text, code = world.answer(spec["bins"][argv[2]], {"argv": " ".join(argv[3:])})
    print(text, file=sys.stderr if code else sys.stdout)
    return code


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
