"""Judge one model call of a worker copy, before it leaves the sandbox.

A message call can ask the provider to search the web, open a URL, or call a remote
MCP server, and each of those is a way out. The proxy forwards what passes here.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator

    from scripts.cradle.record import Record
    from scripts.friction_judge.schema import JsonValue

MESSAGES = "/v1/messages"
#: The only targets that Claude Code uses. The proxy sends the value and never the text
#: of the worker, so a worker cannot change the address of a call.
TARGETS = {
    f"{path}{query}": f"{path}{query}"
    for path in (MESSAGES, f"{MESSAGES}/count_tokens")
    for query in ("", "?beta=true")
}
#: A tool without a type, or with this one, runs in the worker's own process.
CLIENT_TOOL_TYPES = (None, "custom")
#: Content that is in the request itself. "url" and "file" make the provider fetch it.
INLINE_SOURCES = ("base64", "text", "content")
#: What Claude Code sends, and the plain settings of the API. A feature that comes later,
#: like ``mcp_servers`` and ``container`` before it, does not pass until someone reads it.
CALL_FIELDS = frozenset(
    {
        "cache_control",
        "context_management",
        "max_tokens",
        "messages",
        "metadata",
        "model",
        "output_config",
        "service_tier",
        "stop_sequences",
        "stream",
        "system",
        "temperature",
        "thinking",
        "tool_choice",
        "tools",
        "top_k",
        "top_p",
    }
)
#: An edit of another kind, "compact", runs a model that the usage in the reply leaves out.
CLEARING_EDIT = "clear_"
MESSAGE_FIELDS = frozenset({"content", "output_config", "role"})
#: What a token costs next to an input token. The run's limit counts in these units.
TOKEN_WEIGHTS = {
    "input_tokens": 1.0,
    "output_tokens": 5.0,
    "cache_read_tokens": 0.1,
    "cache_write_tokens": 1.25,
}
#: A worker writes these, and a record keeps them, so each has an end.
MAX_REASON = 300
MAX_MODEL_NAME = 100
#: Far above the longest reply of any model, 128,000 tokens.
MAX_REPLY_TOKENS = 1_000_000
#: English text and code have about four bytes in a token. Three gives a high guess.
BYTES_PER_TOKEN = 3


def _sources(content: JsonValue) -> Iterator[Record]:
    """Walk everything the provider reads, at any depth. The input of a tool call is only text.

    Yields:
        Each content source.
    """
    left = [content]
    while left:
        held = left.pop()
        if isinstance(held, list):
            left += held
        elif isinstance(held, dict):
            for key, value in held.items():
                if key.casefold() == "source" and isinstance(value, dict):
                    yield value
            is_call = held.get("type") == "tool_use"
            left += [value for key, value in held.items() if not (is_call and key == "input")]


def _no_repeats(pairs: list[tuple[str, JsonValue]]) -> Record:
    """Build an object. Two readers can pick different values of a repeated key.

    A reader in Go also takes ``Tools`` for ``tools``, so the case makes no new key.

    Returns:
        The object.

    Raises:
        ValueError: A key is there twice.
    """
    found = dict(pairs)
    if len({key.casefold() for key in found}) != len(pairs):
        message = "a key is there twice"
        raise ValueError(message)
    return found


def _keys(rows: list[JsonValue]) -> set[str]:
    return {key for row in rows if isinstance(row, dict) for key in row}


def _capitals(fields: Iterable[str]) -> list[str]:
    """
    Returns:
        The names that a reader that ignores case could take for another field.
    """
    return sorted(key for key in fields if key != key.casefold())


def _only_clears(context: JsonValue) -> bool:
    """
    Returns:
        Whether the call asks the provider only to drop old parts of the prompt.
    """
    edits = context.get("edits") if isinstance(context, dict) and len(context) == 1 else None
    return isinstance(edits, list) and all(
        isinstance(edit, dict) and str(edit.get("type")).startswith(CLEARING_EDIT) for edit in edits
    )


def _outside_work(call: Record) -> Iterator[str]:
    """Find what the provider would do itself, away from the sandbox.

    Yields:
        One reason to refuse the call.
    """
    tools = call.get("tools") or []
    messages = call.get("messages") or []
    if not isinstance(tools, list) or not isinstance(messages, list):
        yield "tools and messages must be lists"
        return
    unknown = (call.keys() - CALL_FIELDS) | (_keys(messages) - MESSAGE_FIELDS)
    yield from (f"the field {key!r} is not on the list" for key in sorted(unknown))
    yield from (f"the field {key!r} is not in lower case" for key in _capitals(_keys(tools)))
    if not _only_clears(call.get("context_management", {"edits": []})):
        yield "the provider would do more than clear old parts of the prompt"
    for tool in tools:
        kind = tool.get("type") if isinstance(tool, dict) else "not an object"
        if kind not in CLIENT_TOOL_TYPES:
            yield f"the provider would run the tool type {kind!r}"
    for source in _sources([call.get("system"), messages]):
        if source.get("type") not in INLINE_SOURCES:
            yield f"the provider would fetch a {source.get('type')!r} source"


def is_plain(text: str) -> bool:
    """
    Returns:
        Whether ``text`` can be part of the head of a request.
    """
    return text.isascii() and text.isprintable()


def is_message(target: str) -> bool:
    """
    Returns:
        Whether a target that may pass asks for a reply, and does not only count tokens.
    """
    return target.partition("?")[0] == MESSAGES


def refusal(method: str, target: str, body: bytes) -> str | None:
    """Judge one request.

    Returns:
        Why the request may not leave the sandbox, or None when it may.
    """
    if method != "POST" or target not in TARGETS:
        return "only message calls may leave the sandbox"
    try:
        # ``loads`` would guess UTF-16 from bytes, and the gateway might not.
        call = json.loads(body.decode("utf-8"), object_pairs_hook=_no_repeats)
    except (ValueError, RecursionError):
        return "the body is not JSON with each key once"
    model = str(call.get("model", "")) if isinstance(call, dict) else ""
    if not model.startswith("claude-") or len(model) > MAX_MODEL_NAME:
        return "the call names no Claude model"
    longest = call.get("max_tokens")
    # ``true`` passes as 1, and that is what it would cost.
    whole = isinstance(longest, int)
    if is_message(target) and not (whole and 0 < longest <= MAX_REPLY_TOKENS):
        return "max_tokens must be a whole number that a model can reach"
    return next((reason[:MAX_REASON] for reason in _outside_work(call)), None)


def worst_case(call: Record, size: int) -> float:
    """Guess high what a call can cost, before its reply says so.

    Returns:
        The cost in input tokens: no cache hit, and the longest reply it allows.
    """
    prompt = size / BYTES_PER_TOKEN * TOKEN_WEIGHTS["cache_write_tokens"]
    return float(prompt + call["max_tokens"] * TOKEN_WEIGHTS["output_tokens"])


def price(body: bytes) -> tuple[str, float]:
    """Read what the log needs from a message call that may pass, and keep no more of it.

    Returns:
        The model, and the most that the call can cost.
    """
    call = json.loads(body)
    return call["model"], worst_case(call, len(body))
