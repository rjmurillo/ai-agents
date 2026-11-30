"""Contract tests through the MCP SDK with an isolated Hindsight transport."""

from __future__ import annotations

import asyncio
import json
from typing import Any

import httpx
from mcp.shared.memory import create_connected_server_and_client_session
from mcp.types import CallToolResult, TextContent

from scripts.second_brain_mcp.client import HindsightClient, Settings
from scripts.second_brain_mcp.results import MAX_RESULT_BYTES
from scripts.second_brain_mcp.server import build_server
from scripts.second_brain_mcp.service import SecondBrain

KEY = "synthetic-test-key-for-mcp"
UUID = "12345678-1234-4234-8234-123456789abc"
DOC = "wiki/Concepts/日本語 note.md"


class Backend:
    def __init__(self, *responses: httpx.Response | Exception) -> None:
        self.responses = list(responses)
        self.requests: list[httpx.Request] = []

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        assert request.headers["Authorization"] == f"Bearer {KEY}"
        assert self.responses, "Unexpected upstream request"
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response

    def service(self, http: httpx.AsyncClient) -> SecondBrain:
        return SecondBrain(HindsightClient(Settings("https://example.test", KEY), http))


def reply(data: dict[str, object]) -> httpx.Response:
    return httpx.Response(200, json=data)


def bank_reply(bank: str, *aliases: str) -> httpx.Response:
    return reply({"bank_id": bank, "aliases": [{"alias": alias} for alias in aliases]})


def fact(fact_id: str, **fields: object) -> dict[str, object]:
    return {"id": fact_id, "type": "world", "text": "A captured fact.", **fields}


def read_result(result: CallToolResult, *, error: bool = False) -> dict[str, Any]:
    assert result.isError is error
    assert result.structuredContent is None
    assert len(result.content) == 1
    block = result.content[0]
    assert isinstance(block, TextContent)
    assert len(block.text.encode("utf-8")) <= MAX_RESULT_BYTES
    assert KEY not in block.text
    return json.loads(block.text)


def call(backend: Backend, name: str, arguments: dict[str, object]) -> CallToolResult:
    async def invoke() -> CallToolResult:
        async with httpx.AsyncClient(transport=httpx.MockTransport(backend.handle)) as http:
            server = build_server(backend.service(http))
            async with create_connected_server_and_client_session(server) as session:
                return await session.call_tool(name, arguments)

    result = asyncio.run(invoke())
    assert not backend.responses, "Expected upstream response was unused"
    return result


def payload(request: httpx.Request) -> dict[str, Any]:
    return json.loads(request.content)


def retain_args(**fields: object) -> dict[str, object]:
    return {
        "bank": "hermes",
        "text": "Richard prefers small reviewable changes.",
        "source": "conversation:example",
        "operation_id": UUID,
        "verified": True,
        **fields,
    }
