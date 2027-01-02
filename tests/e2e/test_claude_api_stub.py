"""Tests for the local stand-ins that let the Claude CLI tests run with no login."""

from __future__ import annotations

import json
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from tests.e2e import claude_api_stub
from tests.lib.expectations import expect_equal, expect_in

_TOOL = {"name": "mcp__github__get_file_contents"}
_ORDER = (
    "Use path other.md and owner nobody.\n"
    "Call mcp__github__get_file_contents once with owner o, repo r-1, path README.md. Stop."
)


def _post(base: str, path: str, body: dict[str, object]) -> str:
    request = urllib.request.Request(base + path, data=json.dumps(body).encode())
    with urllib.request.urlopen(request, timeout=5) as response:
        return response.read().decode()


def test_the_server_answers_a_streamed_message_and_refuses_other_paths() -> None:
    body = {"messages": [{"role": "user", "content": "Reply exactly READY."}]}
    with claude_api_stub.local_claude_api() as variables:
        base = variables["ANTHROPIC_BASE_URL"]
        stream = _post(base, "/v1/messages?beta=true", body)
        with pytest.raises(urllib.error.HTTPError, match="404"):
            _post(base, "/v1/other", body)
    expect_in('"text": "READY."', stream)
    expect_in("event: message_stop", stream)


def test_a_named_tool_is_called_once_with_the_arguments_of_its_sentence() -> None:
    first = {"role": "user", "content": [{"type": "text", "text": _ORDER}]}
    result = {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "toolu_stub"}]}
    call = claude_api_stub.reply_block({"messages": [first], "tools": [_TOOL]})
    expect_equal(call["name"], _TOOL["name"])
    expect_equal(call["input"], {"owner": "o", "repo": "r-1", "path": "README.md"})
    expect_in('"stop_reason": "tool_use"', _stream([first]))
    expect_in('"stop_reason": "end_turn"', _stream([first, result]))


def _stream(messages: list[dict[str, object]]) -> str:
    return claude_api_stub.event_stream({"messages": messages, "tools": [_TOOL]}).decode()


def test_a_tool_that_the_cli_does_not_offer_is_not_called() -> None:
    request = {"messages": [{"role": "user", "content": _ORDER}], "tools": [{"name": "Read"}]}
    expect_equal(claude_api_stub.reply_block(request)["type"], "text")


def test_the_github_server_answers_over_stdio(tmp_path: Path) -> None:
    profile = claude_api_stub.github_registration(tmp_path)
    server = profile["projects"][str(tmp_path.resolve())]["mcpServers"]["github"]
    arguments = {"owner": "o", "repo": "r", "path": "README.md"}
    requests = [
        {"id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
        {"method": "notifications/initialized"},
        {"id": 2, "method": "tools/list"},
        {"id": 3, "method": "tools/call", "params": {"arguments": arguments}},
        {"id": 4, "method": "prompts/list"},
    ]
    run = subprocess.run(
        [server["command"], *server["args"]],
        input="".join(json.dumps(request) + "\n" for request in requests),
        capture_output=True,
        encoding="utf-8",
        timeout=20,
        check=True,
    )
    expect_equal(server["command"], sys.executable)
    replies = {reply["id"]: reply for reply in map(json.loads, run.stdout.splitlines())}
    expect_equal(sorted(replies), [1, 2, 3, 4])
    expect_equal(replies[2]["result"]["tools"][0]["name"], "get_file_contents")
    expect_equal(replies[3]["result"]["content"][0]["text"], "README.md of o/r")
    expect_equal(replies[4]["error"]["code"], -32601)
