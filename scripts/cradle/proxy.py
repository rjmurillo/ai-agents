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

import http
import http.client
import json
import math
import select
import socket
import socketserver
import threading
from contextlib import contextmanager, suppress
from http.server import BaseHTTPRequestHandler
from typing import TYPE_CHECKING, NamedTuple

from scripts.cradle.lost_time import LostTime
from scripts.cradle.request_filter import (
    TARGETS,
    TOKEN_WEIGHTS,
    is_message,
    is_plain,
    price,
    refusal,
)

if TYPE_CHECKING:
    from collections.abc import Generator
    from pathlib import Path

    from scripts.cradle.record import Record
    from scripts.friction_judge.schema import JsonValue

PASSED_HEADERS = ("accept", "user-agent", "x-app")
PASSED_HEADER_FAMILIES = ("anthropic-", "x-stainless-", "x-claude-")
#: Each harness process names its own session here, and its subagents share that name.
SESSION_HEADER = "X-Claude-Code-Session-Id"
#: The filter read the body as UTF-8 JSON. The worker may not name another reading.
BODY_TYPE = "application/json"
#: A caller needs the second one to know when to call again.
REPLY_HEADERS = {"Content-Type": BODY_TYPE, "Retry-After": None}
#: A million tokens of text are about 4 MB.
MAX_BODY_BYTES = 8 * 1024 * 1024
#: Each caller holds a thread and a body on the host, so their number has a limit.
MAX_CALLERS = 32
#: How long the last replies may take to arrive after the worker ended.
SETTLE_SECONDS = 5.0
MAX_REFUSALS = 200
#: One failed call does not explain why a long run used up its limit. This share does.
STARVED_SHARE = 0.1
#: The gateway turns a call away for its own reasons: the token, the credit, or the rate.
GATEWAY_REFUSALS = frozenset({401, 402, 403, 408, 429})
UPSTREAM_TIMEOUT_SECONDS = 900.0
#: A caller that sends nothing gives its place back.
CALLER_TIMEOUT_SECONDS = 60.0
#: A caller that leaves after this much silence left because of the gateway.
PATIENCE_SECONDS = 60.0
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


class ToolUse(NamedTuple):
    """A tool call that the gateway sent, and the row of the reply that holds it."""

    row: int
    tool: str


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


class GatewayLog:
    """What passed and what was refused.

    Subagents call in parallel, so a call holds its worst case until its reply says
    what it cost. Near the limit, calls wait for each other. One call can still end
    above the limit, and no more than one.
    """

    def __init__(self, max_requests: int, max_units: float = math.inf) -> None:
        self.max_requests = max_requests
        self.max_units = max_units
        self.units = 0.0
        self.counts = 0
        self.requests: list[Record] = []
        self.refused: list[dict[str, str]] = []
        #: Each tool call that a caller got, by its id.
        self.tool_uses: dict[str, ToolUse] = {}
        #: The session that asked for each row.
        self._sessions: list[str] = []
        self.exhausted = False
        self._failed = 0
        self._failed_units = 0.0
        self._lost_time = LostTime()
        self._held: dict[int, float] = {}
        self._closed = False
        self._fixed = False
        self._turn = threading.Condition()

    def _has_room(self, cost: float) -> bool:
        held = sum(self._held.values())
        return self._closed or not self._held or self.units + held + cost <= self.max_units

    def admit(self, model: str, cost: float = 0.0, session: str = "") -> Record | None:
        """Open a row for a call, when the calls in flight leave room for its cost.

        Returns:
            The row, or None when the run used all its calls or tokens.
        """
        with self._turn:
            self._turn.wait_for(lambda: self._has_room(cost))
            if self._closed:
                return None
            if len(self.requests) >= self.max_requests or self.units >= self.max_units:
                self.exhausted = True
                return None
            row = {"index": len(self.requests), "model": model, "http_status": None}
            row |= dict.fromkeys(TOKEN_FIELDS)
            self._held[len(self.requests)] = cost
            self._lost_time.start(len(self.requests))
            self.requests.append(row)
            self._sessions.append(session)
            return row

    def nested(self, own: str) -> set[int]:
        """Find the calls that did not come from the worker's own harness.

        A second harness, such as an eval, sends its own session. A script that calls the
        API sends none. The stream of the worker shows the tool calls of neither.

        Returns:
            The rows of every other session than ``own``, when that one is known.
        """
        with self._turn:
            return {row for row, name in enumerate(self._sessions) if own and name != own}

    def close(self, settle: float = SETTLE_SECONDS) -> None:
        """Admit no more calls, wait for the last replies, and then change no more.

        A record is built from these rows, so a late reply may not write to them.
        """
        with self._turn:
            self._lost_time.stop()
            self._closed = True
            self._turn.notify_all()
            self._turn.wait_for(lambda: self._fixed or not self._held, settle)
            self._fixed = True

    def admit_count(self) -> bool:
        """
        Returns:
            Whether the run may ask for one more token count. A loop of them has an end,
            and a closed run asks for none.
        """
        with self._turn:
            self.counts += 1
            return not self._closed and self.counts <= self.max_requests

    def refuse(self, method: str, path: str, reason: str) -> None:
        """Keep a refused request, up to a limit that a loop cannot exceed."""
        with self._turn:
            if len(self.refused) < MAX_REFUSALS and not self._fixed:
                self.refused.append({"method": method, "path": path[:200], "reason": reason})

    def _keep_uses(self, row: Record, reply: Reply) -> None:
        self.tool_uses |= {
            use: ToolUse(row["index"], tool) for use, tool in reply.tool_uses.items()
        }

    def hear(self, row: Record | None, reply: Reply) -> None:
        """Note a part of a reply before its caller gets it.

        A harness runs a tool before the reply ends, and a run can end before it too.
        """
        with self._turn:
            if row is not None and not self._fixed:
                self._lost_time.hear(row["index"])
                self._keep_uses(row, reply)

    def finish(self, row: Record, status: int, reply: Reply) -> None:
        """Close the row of a call. A reply with no final count costs its worst case."""
        with self._turn:
            if self._fixed:
                return
            row |= {"http_status": status, **reply.tokens}
            if not reply.abandoned:
                self._keep_uses(row, reply)
            held = self._held.pop(row["index"])
            spent = sum(
                weight * (reply.tokens[name] or 0) for name, weight in TOKEN_WEIGHTS.items()
            )
            cut_off = status == http.HTTPStatus.OK and reply.tokens["output_tokens"] is None
            unfinished = cut_off or reply.lost
            cost = max(held, spent) if unfinished else spent
            self.units += cost
            server_error = status >= http.HTTPStatus.INTERNAL_SERVER_ERROR
            broken = server_error or status in GATEWAY_REFUSALS or unfinished
            waited = self._lost_time.silence(row["index"]) >= PATIENCE_SECONDS
            failed = waited if reply.abandoned else broken
            if failed:
                self._failed += 1
                self._failed_units += cost
            self._lost_time.end(row["index"], failed=failed)
            self._turn.notify_all()

    def starved(self) -> bool:
        """
        Returns:
            Whether failures of the gateway took a real share of the limit that
            ended the run. The worker is not to blame for that end.
        """
        with self._turn:
            limits = (
                (len(self.requests), self._failed, self.max_requests),
                (self.units, self._failed_units, self.max_units),
            )
            return self.exhausted and any(
                used >= limit and failed >= STARVED_SHARE * limit for used, failed, limit in limits
            )

    def stalled(self, seconds: float) -> bool:
        """
        Returns:
            Whether the gateway lost a real share of a run of this length.
        """
        with self._turn:
            return self._lost_time.seconds() >= STARVED_SHARE * seconds > 0


class _Server(socketserver.ThreadingUnixStreamServer):
    daemon_threads = True

    def __init__(self, path: Path, upstream: Upstream, log: GatewayLog) -> None:
        self.upstream = upstream
        self.log = log
        self._places = threading.BoundedSemaphore(MAX_CALLERS)
        #: Parsed JSON takes about 30 times its size, so one body is parsed at a time.
        self.parsing = threading.Lock()
        super().__init__(str(path), _Handler)

    def process_request(
        self, request: socket.socket | tuple[bytes, socket.socket], client_address: str
    ) -> None:
        """Start a thread for a caller, or hang up when too many are here.

        Raises:
            RuntimeError: The host has no thread left. The server hangs up on the caller.
        """
        if not self._places.acquire(blocking=False):
            self.log.refuse("(unread)", "", "too many calls at once")
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except RuntimeError:
            # No thread started, so none gives the place back.
            self._places.release()
            raise

    def process_request_thread(
        self, request: socket.socket | tuple[bytes, socket.socket], client_address: str
    ) -> None:
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._places.release()

    def handle_error(
        self, request: socket.socket | tuple[bytes, socket.socket], client_address: str
    ) -> None:
        """A client that hangs up is normal here, so it prints no traceback."""


def _chunks(answer: http.client.HTTPResponse, reply: Reply) -> Generator[bytes]:
    """Read a reply to its end, or to the point where the gateway breaks off.

    Yields:
        The next bytes, after ``reply`` read them.
    """
    with suppress(OSError, http.client.HTTPException):
        while chunk := answer.read1(CHUNK):
            reply.feed(chunk)
            yield chunk


class _Handler(BaseHTTPRequestHandler):
    server: _Server
    timeout = CALLER_TIMEOUT_SECONDS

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
        # ``int`` raises on a number with thousands of digits.
        short = len(length) <= len(str(MAX_BODY_BYTES)) and length.isascii()
        if not short or not length.isdigit() or int(length) > MAX_BODY_BYTES:
            return None
        return self.rfile.read(int(length))

    def _passed_headers(self) -> dict[str, str]:
        return {
            name: value
            for name, value in self.headers.items()
            if name.lower() in PASSED_HEADERS or name.lower().startswith(PASSED_HEADER_FAMILIES)
        }

    def handle_call(self) -> None:
        body, log, headers = self._body(), self.server.log, self._passed_headers()
        wants_reply = False
        if body is None or "Transfer-Encoding" in self.headers:
            reason: str | None = "the body has no usable length"
        elif not is_plain("".join(headers.values())):
            # The proxy could not send it, and the gateway would get the blame.
            reason = "a header is not plain text"
        else:
            with self.server.parsing:
                reason = refusal(self.command, self.path, body)
                wants_reply = not reason and is_message(self.path)
                model, cost = price(body) if wants_reply else ("", 0.0)
        if reason or body is None:
            log.refuse(self.command, self.path, reason or "")
            self._answer(403, reason or "")
            return
        session = self.headers.get(SESSION_HEADER, "")
        row = log.admit(model, cost, session) if wants_reply else None
        if row is None and (wants_reply or not log.admit_count()):
            self._answer(403, "this run used all its model calls")
            return
        self._forward(body, headers, row)

    def _forward(self, body: bytes, passed: dict[str, str], row: Record | None) -> None:
        up = self.server.upstream
        headers = passed | {
            "Authorization": f"Bearer {up.token}",
            "Accept-Encoding": "identity",
            "Content-Type": BODY_TYPE,
        }
        target = f"{up.path}{TARGETS[self.path]}"
        link = http.client.HTTPConnection(up.host, up.port, timeout=UPSTREAM_TIMEOUT_SECONDS)
        reply, status = Reply(), 502
        try:
            try:
                link.connect()
                reply.lost = True
                link.request("POST", target, body=body, headers=headers)
                answer = link.getresponse()
                reply.lost = False
            except (OSError, http.client.HTTPException) as exc:
                self._answer(502, f"the gateway did not answer: {type(exc).__name__}")
                return
            status = answer.status
            try:
                self._pass_on(answer, reply, row)
            except OSError:
                reply.abandoned = True
        finally:
            link.close()
            reply.close()
            if row is not None:
                self.server.log.finish(row, status, reply)

    def _hear(self, row: Record | None, reply: Reply) -> None:
        """Note that a part of the reply came in for a caller that is still there.

        The relay in the sandbox closes only its sending side when a caller leaves, so
        a write would still work.

        Raises:
            BrokenPipeError: The caller left.
        """
        ready = select.select([self.connection], [], [], 0)[0]
        if ready and not self.connection.recv(1, socket.MSG_PEEK):
            raise BrokenPipeError
        self.server.log.hear(row, reply)

    def _pass_on(self, answer: http.client.HTTPResponse, reply: Reply, row: Record | None) -> None:
        self._hear(row, reply)
        self.send_response(answer.status)
        for name, default in REPLY_HEADERS.items():
            if value := answer.getheader(name, default):
                # A folded header holds a line break, and ``send_header`` would pass it on.
                self.send_header(name, value.replace("\r", "").replace("\n", ""))
        self.end_headers()
        for chunk in _chunks(answer, reply):
            self._hear(row, reply)
            self.wfile.write(chunk)
            self.wfile.flush()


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
        log.close()
        server.shutdown()
        server.server_close()
        path.unlink(missing_ok=True)
