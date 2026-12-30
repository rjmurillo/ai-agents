"""Reads what one reply of the gateway cost, and which tools it called."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from scripts.friction_judge.schema import JsonValue

TOKEN_FIELDS = {
    "input_tokens": "input_tokens",
    "output_tokens": "output_tokens",
    "cache_read_tokens": "cache_read_input_tokens",
    "cache_write_tokens": "cache_creation_input_tokens",
}


def _token_counts(message: JsonValue) -> dict[str, int]:
    """
    Returns:
        The counts that this event reports. A later event can report more.
    """
    usage = message.get("usage") if isinstance(message, dict) else None
    held = usage if isinstance(usage, dict) else {}
    return {
        name: count
        for name, field in TOKEN_FIELDS.items()
        if isinstance(count := held.get(field), int)
    }


class Reply:
    """Reads the token counts and the tool calls out of one reply as it passes."""

    def __init__(self) -> None:
        self.tokens: dict[str, int | None] = dict.fromkeys(TOKEN_FIELDS)
        #: The id of each tool call, and the name of its tool.
        self.tool_uses: dict[str, str] = {}
        #: The gateway got the call and never answered, so it can still cost tokens.
        self.lost = False
        #: The caller hung up first, so the reply has no end.
        self.abandoned = False
        self._pending = b""
        self._stream = False
        self._open: dict[str, JsonValue] = {}

    def feed(self, chunk: bytes) -> None:
        """Take the next bytes. Each finished event line is read at once."""
        self._pending += chunk
        *lines, rest = self._pending.split(b"\n")
        for line in lines:
            if line.startswith(b"data:"):
                self._stream = True
                self._read(line[5:])
        if self._stream:
            self._pending = rest

    def close(self) -> None:
        """Read a reply that was one JSON object and not a stream."""
        if not self._stream:
            self._read(self._pending)

    def _read(self, data: bytes) -> None:
        try:
            event = json.loads(data)
        except (ValueError, RecursionError):
            return
        if not isinstance(event, dict):
            return
        kind, place = event.get("type"), str(event.get("index"))
        if kind == "message_start":
            # Its output count is a placeholder. The real one comes at the end.
            counts = _token_counts(event.get("message"))
            self.tokens |= {name: n for name, n in counts.items() if name != "output_tokens"}
        elif kind == "content_block_start":
            self._open[place] = event.get("content_block")
        elif kind == "content_block_stop":
            # A reply that breaks off inside a call is sent again under a new id.
            self._add_tool_uses([self._open.pop(place, None)])
        else:
            self._add_tool_uses(event.get("content"))
            self.tokens |= _token_counts(event)

    def _add_tool_uses(self, blocks: JsonValue) -> None:
        self.tool_uses |= {
            str(block["id"]): str(block.get("name") or "unknown")
            for block in (blocks if isinstance(blocks, list) else ())
            if isinstance(block, dict) and block.get("type") == "tool_use" and "id" in block
        }
