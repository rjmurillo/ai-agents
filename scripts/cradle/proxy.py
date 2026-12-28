"""The one way out of the Cradle sandbox: a filter in front of the model gateway.

The sandbox has no network. It holds a unix socket that leads here. This proxy
runs on the host and does three things that a byte pipe cannot do:

- It adds the gateway token itself, so the worker copy never holds a secret.
- It forwards message calls only. The gateway serves other paths too.
- It reads the body. A message call can ask the provider to search the web, open
  a URL, or call a remote MCP server, and each of those is a way out.

Its log is written outside the sandbox, so the worker copy cannot change it.
"""

from __future__ import annotations

import http.client
import json
import math
import socketserver
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler
from typing import TYPE_CHECKING, NamedTuple
from urllib.parse import urlsplit

if TYPE_CHECKING:
    import socket
    from collections.abc import Generator, Iterator
    from pathlib import Path

    from scripts.cradle.record import Record
    from scripts.friction_judge.schema import JsonValue

MESSAGES = "/v1/messages"
ALLOWED_PATHS = frozenset({MESSAGES, f"{MESSAGES}/count_tokens"})
#: A tool without a type, or with this one, runs in the worker's own process.
CLIENT_TOOL_TYPES = (None, "custom")
#: Content that is in the request itself. "url" and "file" make the provider fetch it.
INLINE_SOURCES = ("base64", "text", "content")
REMOTE_FIELDS = ("mcp_servers", "container")
PASSED_HEADERS = ("accept", "content-type", "user-agent", "x-app")
PASSED_HEADER_FAMILIES = ("anthropic-", "x-stainless-", "x-claude-")
#: What a token costs next to an input token. The run's limit counts in these units.
TOKEN_WEIGHTS = {
    "input_tokens": 1.0,
    "output_tokens": 5.0,
    "cache_read_tokens": 0.1,
    "cache_write_tokens": 1.25,
}
MAX_BODY_BYTES = 64 * 1024 * 1024
MAX_REFUSALS = 200
UPSTREAM_TIMEOUT_SECONDS = 900.0
CHUNK = 65536
VERBS = ("GET", "POST", "PUT", "DELETE", "PATCH", "HEAD", "OPTIONS")
TOKEN_FIELDS = {
    "input_tokens": "input_tokens",
    "output_tokens": "output_tokens",
    "cache_read_tokens": "cache_read_input_tokens",
    "cache_write_tokens": "cache_creation_input_tokens",
}


class Upstream(NamedTuple):
    """The gateway on this machine, and the token that the sandbox never sees."""

    host: str
    port: int
    path: str
    token: str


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
            if isinstance(source := held.get("source"), dict):
                yield source
            is_call = held.get("type") == "tool_use"
            left += [value for key, value in held.items() if not (is_call and key == "input")]


def _no_repeats(pairs: list[tuple[str, JsonValue]]) -> Record:
    """Build an object. Two readers can pick different values of a repeated key.

    Returns:
        The object.

    Raises:
        ValueError: A key is there twice.
    """
    found = dict(pairs)
    if len(found) != len(pairs):
        message = "a key is there twice"
        raise ValueError(message)
    return found


def _outside_work(call: Record) -> Iterator[str]:
    """Find what the provider would do itself, away from the sandbox.

    Yields:
        One reason to refuse the call.
    """
    for field in REMOTE_FIELDS:
        if call.get(field):
            yield f"{field} would run outside the sandbox"
    tools = call.get("tools") or []
    messages = call.get("messages") or []
    if not isinstance(tools, list) or not isinstance(messages, list):
        yield "tools and messages must be lists"
        return
    for tool in tools:
        kind = tool.get("type") if isinstance(tool, dict) else "not an object"
        if kind not in CLIENT_TOOL_TYPES:
            yield f"the provider would run the tool type {kind!r}"
    for source in _sources([call.get("system"), messages]):
        if source.get("type") not in INLINE_SOURCES:
            yield f"the provider would fetch a {source.get('type')!r} source"


def refusal(method: str, target: str, body: bytes) -> str | None:
    """Judge one request.

    Returns:
        Why the request may not leave the sandbox, or None when it may.
    """
    url = urlsplit(target)
    if method != "POST" or url.scheme or url.netloc or url.path not in ALLOWED_PATHS:
        return "only message calls may leave the sandbox"
    try:
        call = json.loads(body, object_pairs_hook=_no_repeats)
    except (ValueError, RecursionError):
        return "the body is not JSON with each key once"
    if not isinstance(call, dict) or not str(call.get("model", "")).startswith("claude-"):
        return "the call names no Claude model"
    return next(_outside_work(call), None)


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
        self.tool_uses: list[str] = []
        self._pending = b""
        self._stream = False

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
        message = event.get("message") if event.get("type") == "message_start" else event
        block = event.get("content_block")
        blocks = [block] if block else message.get("content") if isinstance(message, dict) else []
        self.tool_uses += [
            b["id"]
            for b in blocks or ()
            if isinstance(b, dict) and b.get("type") == "tool_use" and "id" in b
        ]
        self.tokens |= _token_counts(message)


class GatewayLog:
    """What passed and what was refused. The lock is for parallel subagent calls."""

    def __init__(self, max_requests: int, max_units: float = math.inf) -> None:
        self.max_requests = max_requests
        self.max_units = max_units
        self.units = 0.0
        self.counts = 0
        self.requests: list[Record] = []
        self.refused: list[dict[str, str]] = []
        self.tool_uses: set[str] = set()
        self.exhausted = False
        self._lock = threading.Lock()

    def admit(self, model: str) -> Record | None:
        """Open a row for a call.

        Returns:
            The row, or None when the run used all its calls or tokens.
        """
        with self._lock:
            if len(self.requests) >= self.max_requests or self.units >= self.max_units:
                self.exhausted = True
                return None
            row = {"index": len(self.requests), "model": model, "http_status": None}
            row |= dict.fromkeys(TOKEN_FIELDS)
            self.requests.append(row)
            return row

    def admit_count(self) -> bool:
        """
        Returns:
            Whether the run may ask for one more token count. A loop of them has an end.
        """
        with self._lock:
            self.counts += 1
            return self.counts <= self.max_requests

    def refuse(self, method: str, path: str, reason: str) -> None:
        """Keep a refused request, up to a limit that a loop cannot exceed."""
        with self._lock:
            if len(self.refused) < MAX_REFUSALS:
                self.refused.append({"method": method, "path": path[:200], "reason": reason})

    def finish(self, row: Record, status: int, reply: Reply) -> None:
        """Close the row of a call with what its reply said."""
        with self._lock:
            row |= {"http_status": status, **reply.tokens}
            self.tool_uses.update(reply.tool_uses)
            self.units += sum(
                weight * (reply.tokens[name] or 0) for name, weight in TOKEN_WEIGHTS.items()
            )


class _Server(socketserver.ThreadingUnixStreamServer):
    daemon_threads = True

    def __init__(self, path: Path, upstream: Upstream, log: GatewayLog) -> None:
        self.upstream = upstream
        self.log = log
        super().__init__(str(path), _Handler)

    def handle_error(
        self, request: socket.socket | tuple[bytes, socket.socket], client_address: str
    ) -> None:
        """A client that hangs up is normal here, so it prints no traceback."""


class _Handler(BaseHTTPRequestHandler):
    server: _Server
    timeout = UPSTREAM_TIMEOUT_SECONDS

    def log_message(self, *_: JsonValue) -> None:
        """Stay quiet: the log object holds what matters."""

    def _answer(self, status: int, reason: str) -> None:
        text = f"cradle: refused: {reason}"
        body = json.dumps({"type": "error", "error": {"type": "permission_error", "message": text}})
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body.encode())))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body.encode())

    def _body(self) -> bytes | None:
        length = self.headers.get("Content-Length", "0")
        if not length.isascii() or not length.isdigit() or int(length) > MAX_BODY_BYTES:
            return None
        return self.rfile.read(int(length))

    def handle_call(self) -> None:
        body = self._body()
        reason = (
            "the body has no usable length"
            if body is None or "Transfer-Encoding" in self.headers
            else refusal(self.command, self.path, body)
        )
        if reason or body is None:
            self.server.log.refuse(self.command, self.path, reason or "")
            self._answer(403, reason or "")
            return
        log, is_message = self.server.log, urlsplit(self.path).path == MESSAGES
        row = log.admit(str(json.loads(body)["model"])) if is_message else None
        if row is None and (is_message or not log.admit_count()):
            self._answer(403, "this run used all its model calls")
            return
        self._forward(body, row)

    def _forward(self, body: bytes, row: Record | None) -> None:
        up = self.server.upstream
        headers = {
            name: value
            for name, value in self.headers.items()
            if name.lower() in PASSED_HEADERS or name.lower().startswith(PASSED_HEADER_FAMILIES)
        }
        headers |= {"Authorization": f"Bearer {up.token}", "Accept-Encoding": "identity"}
        link = http.client.HTTPConnection(up.host, up.port, timeout=UPSTREAM_TIMEOUT_SECONDS)
        reply, status = Reply(), 502
        try:
            try:
                link.request("POST", up.path + self.path, body=body, headers=headers)
                answer = link.getresponse()
            except (OSError, http.client.HTTPException) as exc:
                self._answer(502, f"the gateway did not answer: {type(exc).__name__}")
                return
            status = answer.status
            self.send_response(status)
            self.send_header("Content-Type", answer.getheader("Content-Type", "application/json"))
            self.end_headers()
            while chunk := answer.read1(CHUNK):
                reply.feed(chunk)
                self.wfile.write(chunk)
                self.wfile.flush()
            reply.close()
        finally:
            link.close()
            if row is not None:
                self.server.log.finish(row, status, reply)


#: ``BaseHTTPRequestHandler`` finds the method of a verb by its name.
for _verb in VERBS:
    setattr(_Handler, f"do_{_verb}", _Handler.handle_call)


@contextmanager
def serving(path: Path, upstream: Upstream, log: GatewayLog) -> Generator[None]:
    """Serve the filtered gateway on a unix socket for the length of the block."""
    server = _Server(path, upstream, log)
    path.chmod(0o600)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield
    finally:
        server.shutdown()
        server.server_close()
        path.unlink(missing_ok=True)
