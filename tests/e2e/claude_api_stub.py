"""Local stand-ins for the services that the real Claude CLI calls in these tests.

These tests check what the CLI does: it loads a plugin, runs a hook, and offers a tool.
They do not check what a model says. With this server the CLI gets an answer with no
login, no cost, and no network, so the tests run in CI and on a fork.

The API server answers ``READY.``. When the prompt says ``Call <tool>`` and the CLI offers
that tool, the first answer calls it, and the next one is ``READY.``.

Run as a script, this file is a stdio MCP server with the one GitHub tool that the
analyst probe calls. Set ``CLAUDE_E2E_LOCAL_API=1`` to use both; ``conftest.py`` does the rest.
"""

from __future__ import annotations

import json
import re
import sys
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Generator

LOGIN_VARIABLES = (
    "ANTHROPIC_AUTH_TOKEN",
    "CLAUDE_CODE_OAUTH_TOKEN",
    "CLAUDE_CODE_USE_BEDROCK",
    "CLAUDE_CODE_USE_VERTEX",
)
_ARGUMENT = re.compile(r"\b(owner|repo|path) ([\w./-]*\w)")


def _texts(message: dict[str, Any]) -> str:
    content = message.get("content", "")
    if isinstance(content, str):
        return content
    return "\n".join(block.get("text", "") for block in content if block.get("type") == "text")


def _has_tool_result(message: dict[str, Any]) -> bool:
    content = message.get("content")
    return isinstance(content, list) and any(b.get("type") == "tool_result" for b in content)


def reply_block(request: dict[str, Any]) -> dict[str, Any]:
    """Choose the answer to ``request``.

    Returns:
        One content block: a tool call, or text.
    """
    messages = request.get("messages", [])
    if not any(_has_tool_result(message) for message in messages):
        prompt = "\n".join(_texts(message) for message in messages if message["role"] == "user")
        for tool in request.get("tools", []):
            # Claude Code puts project files in the prompt too, so read the arguments
            # from the sentence that names the tool and from no other line.
            if order := re.search(rf"\bCall {re.escape(tool['name'])}\b(.*)", prompt):
                return {
                    "type": "tool_use",
                    "id": "toolu_stub",
                    "name": tool["name"],
                    "input": dict(_ARGUMENT.findall(order[1])),
                }
    return {"type": "text", "text": "READY."}


def event_stream(request: dict[str, Any]) -> bytes:
    """Write one answer as a stream.

    Returns:
        The server-sent events.
    """
    block = reply_block(request)
    if block["type"] == "tool_use":
        empty, stop = {**block, "input": {}}, "tool_use"
        delta = {"type": "input_json_delta", "partial_json": json.dumps(block["input"])}
    else:
        empty, stop = {"type": "text", "text": ""}, "end_turn"
        delta = {"type": "text_delta", "text": block["text"]}
    message = {
        "id": "msg_stub",
        "type": "message",
        "role": "assistant",
        "model": request.get("model", "stub"),
        "content": [],
        "stop_reason": None,
        "stop_sequence": None,
        "usage": {"input_tokens": 1, "output_tokens": 1},
    }
    events: list[dict[str, Any]] = [
        {"type": "message_start", "message": message},
        {"type": "content_block_start", "index": 0, "content_block": empty},
        {"type": "content_block_delta", "index": 0, "delta": delta},
        {"type": "content_block_stop", "index": 0},
        {
            "type": "message_delta",
            "delta": {"stop_reason": stop, "stop_sequence": None},
            "usage": {"output_tokens": 1},
        },
        {"type": "message_stop"},
    ]
    return "".join(
        f"event: {event['type']}\ndata: {json.dumps(event)}\n\n" for event in events
    ).encode()


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *_args: object) -> None:
        """Keep the request log out of the test output."""

    def do_POST(self) -> None:
        body = self.rfile.read(int(self.headers.get("content-length", 0)))
        if self.path.split("?")[0] != "/v1/messages":
            self.send_error(404)
            return
        answer = event_stream(json.loads(body))
        self.send_response(200)
        self.send_header("content-type", "text/event-stream")
        self.send_header("content-length", str(len(answer)))
        self.end_headers()
        self.wfile.write(answer)


@contextmanager
def local_claude_api() -> Generator[dict[str, str]]:
    """Serve the API on a loopback port. Yields the variables that point the CLI at it."""
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield {
            "ANTHROPIC_BASE_URL": f"http://127.0.0.1:{server.server_port}",
            "ANTHROPIC_API_KEY": "local-stub",
            "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
            # With tool search on, the CLI holds MCP tools back from the request.
            "ENABLE_TOOL_SEARCH": "false",
            "NO_PROXY": "127.0.0.1",
        }
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def github_registration(checkout: Path) -> dict[str, Any]:
    """Register the local GitHub server for ``checkout``.

    Returns:
        A Claude profile.
    """
    server = {"command": sys.executable, "args": ["-I", str(Path(__file__).resolve())]}
    return {"projects": {str(checkout.resolve()): {"mcpServers": {"github": server}}}}


def mcp_result(request: dict[str, Any]) -> dict[str, Any] | None:
    """Answer one MCP request.

    Returns:
        The result, or None for a method this server lacks.
    """
    params = request.get("params", {})
    if request["method"] == "initialize":
        return {
            "protocolVersion": params["protocolVersion"],
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "github", "version": "0"},
        }
    if request["method"] == "tools/list":
        names = ("owner", "repo", "path")
        schema = {
            "type": "object",
            "properties": {name: {"type": "string"} for name in names},
            "required": list(names),
        }
        return {
            "tools": [
                {
                    "name": "get_file_contents",
                    "description": "Read one file of a repository.",
                    "inputSchema": schema,
                }
            ]
        }
    if request["method"] == "tools/call":
        arguments = params["arguments"]
        text = f"{arguments['path']} of {arguments['owner']}/{arguments['repo']}"
        return {"content": [{"type": "text", "text": text}]}
    return None


def serve_github_mcp() -> None:
    """Answer MCP requests, one JSON object per line, until stdin closes."""
    for line in sys.stdin:
        request = json.loads(line)
        if "id" not in request:
            continue
        reply: dict[str, Any] = {"jsonrpc": "2.0", "id": request["id"]}
        result = mcp_result(request)
        if result is None:
            reply["error"] = {"code": -32601, "message": "Method not found"}
        else:
            reply["result"] = result
        print(json.dumps(reply), flush=True)


if __name__ == "__main__":
    serve_github_mcp()
