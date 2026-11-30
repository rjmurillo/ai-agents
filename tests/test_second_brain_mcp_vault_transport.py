"""Contract tests through the MCP SDK with an isolated Hindsight transport."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import subprocess
import sys
from collections.abc import AsyncIterator
from pathlib import Path

import httpx
import pytest
from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client
from mcp.client.streamable_http import streamable_http_client

from scripts.second_brain_mcp.client import HindsightClient, Settings
from scripts.second_brain_mcp.policy import prohibited_retention
from scripts.second_brain_mcp.server import (
    MAX_HTTP_BODY_BYTES,
    CredentialLogFilter,
    build_server,
    http_app,
    sanitize_protocol_frame,
)
from scripts.second_brain_mcp.service import SecondBrain
from tests.second_brain_mcp_helpers import (
    DOC,
    KEY,
    Backend,
    bank_reply,
    call,
    fact,
    payload,
    read_result,
    reply,
)


def test_reflect_sources_and_byte_bound() -> None:
    evidence = {
        "memories": [
            {
                "id": "fact-1",
                "text": "observed",
                "type": "observation",
                "metadata": {"source": "evidence:1"},
            },
            {"text": "unidentified"},
        ],
        "mental_models": [{"id": "model-1", "text": "synthesis"}],
        "directives": [{"id": "directive-1", "name": "directive", "content": "omitted"}],
    }
    backend = Backend(bank_reply("hermes"), reply({"text": "🧠" * 10000, "based_on": evidence}))
    result = read_result(
        call(
            backend, "reflect", {"bank": "hermes", "query": "topic", "fact_types": ["observation"]}
        )
    )
    assert result["fact_types"] == ["observation"] and result["truncated"]
    assert result["unidentified_sources"] == 1
    assert result["sources"][0]["id"] == "fact-1"
    assert payload(backend.requests[1])["include"] == {"facts": {}}
    assert payload(backend.requests[1])["fact_types"] == ["observation"]
    backend = Backend(bank_reply("hermes"), reply({"text": "short answer", "based_on": evidence}))
    result = read_result(
        call(
            backend, "reflect", {"bank": "hermes", "query": "topic", "fact_types": ["observation"]}
        )
    )
    assert [(source["kind"], source["id"]) for source in result["sources"]] == [
        ("memory", "fact-1"),
        ("mental_model", "model-1"),
        ("directive", "directive-1"),
    ]


def test_vault_search_deduplicates_readable_document_ids() -> None:
    backend = Backend(
        bank_reply("obsidian"),
        reply(
            {
                "results": [
                    fact("one", document_id=DOC),
                    fact("two", document_id=DOC),
                    fact("three", document_id="wiki/other.md"),
                    fact("four", document_id="wiki/nonmarkdown.txt"),
                    fact("oversized", document_id="wiki/" + "a" * 1025 + ".md"),
                    fact("invalid", document_id="wiki/invalid\x00.md"),
                    fact("five"),
                ]
            }
        ),
    )
    result = read_result(call(backend, "vault_search", {"query": "topic", "limit": 2}))
    assert result["bank"] == "obsidian"
    assert [(item["document_id"], item["fact_id"]) for item in result["items"]] == [
        (DOC, "one"),
        ("wiki/other.md", "three"),
    ]
    assert "fact_text" in result["items"][0]
    assert payload(backend.requests[1])["types"] == ["world", "experience", "observation"]


def document(text: str | None, **fields: object) -> dict[str, object]:
    return {
        "id": DOC,
        "bank_id": "obsidian",
        "original_text": text,
        "content_hash": None,
        "updated_at": "2026-11-29T20:00:00Z",
        **fields,
    }


def test_vault_read_unicode_byte_clipping_and_revision() -> None:
    original = "🧠\x00日本語\n" * 5000
    backend = Backend(bank_reply("obsidian"), reply(document(original)))
    result = read_result(call(backend, "vault_read", {"document_id": DOC, "max_chars": 12000}))
    assert result["hash_source"] == "derived"
    assert 0 < result["next_offset"] == len(result["text"]) < 12000
    assert result["text"] == original[: result["next_offset"]]
    assert b"wiki%2FConcepts%2F" in backend.requests[1].url.raw_path
    offset = result["next_offset"]
    backend = Backend(bank_reply("obsidian"), reply(document(original)))
    next_page = read_result(
        call(
            backend,
            "vault_read",
            {
                "document_id": DOC,
                "offset": offset,
                "max_chars": 10,
                "expected_content_hash": result["content_hash"],
            },
        )
    )
    assert next_page["text"] == original[offset : offset + 10]
    assert next_page["next_offset"] == offset + 10
    backend = Backend(bank_reply("obsidian"), reply(document(original + "changed")))
    changed = read_result(
        call(
            backend,
            "vault_read",
            {"document_id": DOC, "offset": offset, "expected_content_hash": result["content_hash"]},
        ),
        error=True,
    )
    assert changed["error"]["code"] == "revision_changed"


@pytest.mark.parametrize(
    "upstream,code",
    [
        (httpx.Response(404), "not_found"),
        (reply(document(None)), "document_text_unavailable"),
        (reply({"id": DOC, "bank_id": "obsidian"}), "invalid_upstream"),
        (reply(document("text", id="wiki/wrong.md")), "invalid_upstream"),
        (reply(document("text", bank_id="hermes")), "invalid_upstream"),
    ],
)
def test_vault_read_rejects_missing_or_mismatched_content(
    upstream: httpx.Response, code: str
) -> None:
    backend = Backend(bank_reply("obsidian"), upstream)
    assert (
        read_result(call(backend, "vault_read", {"document_id": DOC}), error=True)["error"]["code"]
        == code
    )


@pytest.mark.parametrize(
    "status,code",
    [(401, "auth"), (402, "quota"), (429, "quota"), (503, "unavailable"), (302, "unavailable")],
)
def test_read_errors_are_safe_and_never_retried(status: int, code: str) -> None:
    backend = Backend(
        bank_reply("hermes"),
        httpx.Response(
            status,
            headers={"Retry-After": "12", "Location": "https://other.test"},
            content=b"private reason",
        ),
    )
    result = read_result(call(backend, "recall", {"bank": "hermes", "query": "fact"}), error=True)[
        "error"
    ]
    assert result["code"] == code and result["retry_after"] == "12" and result["status"] == status
    assert "private reason" not in json.dumps(result)
    assert len(backend.requests) == 2


def test_http_transport_auth_body_limit_and_sdk_interoperability() -> None:
    backend = Backend(
        bank_reply("obsidian"), reply(document("remote markdown", content_hash="revision"))
    )

    async def verify() -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(backend.handle)) as upstream:
            app = http_app(
                build_server(backend.service(upstream)), KEY, ("https://client.example",)
            )
            async with app.router.lifespan_context(app):
                async with httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1:8765"
                ) as client:
                    for method in ("POST", "GET", "DELETE"):
                        for bad_headers in (
                            [],
                            [("Authorization", "Bearer wrong")],
                            [("Authorization", KEY)],
                            [
                                ("Authorization", f"Bearer {KEY}"),
                                ("Authorization", f"Bearer {KEY}"),
                            ],
                        ):
                            denied = await client.request(method, "/mcp", headers=bad_headers)
                            assert (
                                denied.status_code == 401
                                and denied.headers["WWW-Authenticate"] == "Bearer"
                            )
                        denied = await client.request(
                            method,
                            "/mcp",
                            headers={
                                "Authorization": f"Bearer {KEY}",
                                "Origin": "https://unapproved.example",
                            },
                        )
                        assert denied.status_code == 403
                    assert not backend.requests
                    headers = {
                        "Authorization": f"Bearer {KEY}",
                        "Content-Type": "application/json",
                        "Accept": "application/json, text/event-stream",
                    }
                    malformed = await client.post(
                        "/mcp", headers=headers, json={"jsonrpc": "2.0", "id": 1, "method": [KEY]}
                    )
                    assert malformed.status_code == 400 and KEY not in malformed.text
                    oversized = await client.post(
                        "/mcp", headers=headers, content=b"x" * (MAX_HTTP_BODY_BYTES + 1)
                    )
                    assert oversized.status_code == 413

                    async def chunked() -> AsyncIterator[bytes]:
                        yield b"x" * MAX_HTTP_BODY_BYTES
                        yield b"x"

                    oversized = await client.post("/mcp", headers=headers, content=chunked())
                    assert oversized.status_code == 413 and not backend.requests
                    client.headers.update(
                        {"Authorization": f"Bearer {KEY}", "Origin": "https://client.example"}
                    )
                    async with streamable_http_client(
                        "http://127.0.0.1:8765/mcp", http_client=client
                    ) as (reader, writer, session_id):
                        async with ClientSession(reader, writer) as session:
                            await session.initialize()
                            assert session_id() is None
                            assert len((await session.list_tools()).tools) == 6
                            result = read_result(
                                await session.call_tool("vault_read", {"document_id": DOC})
                            )
                            assert (
                                result["text"] == "remote markdown"
                                and result["hash_source"] == "upstream"
                            )

    asyncio.run(verify())
    assert len(backend.requests) == 2 and not backend.responses


@pytest.mark.parametrize(
    "url,key,timeout",
    [
        ("http://example.test", KEY, 60),
        ("https://user:secret@example.test", KEY, 60),
        ("https://example.test?key=hidden", KEY, 60),
        ("https://example.test", "", 60),
        ("https://example.test", KEY, 1),
    ],
)
def test_invalid_configuration_fails_closed(url: str, key: str, timeout: int) -> None:
    with pytest.raises(ValueError):
        Settings(url, key, timeout)
    assert KEY not in repr(Settings("https://example.test", KEY))


@pytest.mark.parametrize(
    "name,arguments",
    [
        ("recall", {"bank": KEY, "query": "fact"}),
        ("recall", {"bank": "hermes", "query": KEY}),
        ("vault_read", {"document_id": f"wiki/{KEY}.md"}),
    ],
)
def test_configured_credential_in_lookup_is_blocked(
    name: str, arguments: dict[str, object]
) -> None:
    backend = Backend()
    result = read_result(call(backend, name, arguments), error=True)
    assert result["error"]["code"] == "policy_rejected"
    assert not backend.requests


def entrypoint() -> Path:
    name = "second-brain-mcp.exe" if os.name == "nt" else "second-brain-mcp"
    return Path(sys.executable).with_name(name)


def test_installed_stdio_entrypoint_and_protocol_redaction() -> None:
    command = entrypoint()
    assert command.is_file()
    env = {"HINDSIGHT_API_URL": "http://127.0.0.1:1", "HINDSIGHT_API_KEY": KEY}

    async def verify() -> None:
        async with stdio_client(StdioServerParameters(command=str(command), env=env)) as (
            reader,
            writer,
        ):
            async with ClientSession(reader, writer) as session:
                await session.initialize()
                assert len((await session.list_tools()).tools) == 6

    asyncio.run(verify())
    malformed = json.dumps({"jsonrpc": "2.0", "id": 1, "method": [KEY]}) + "\n"
    completed = subprocess.run(
        [str(command)],
        input=malformed,
        env={**os.environ, **env},
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=15,
    )
    assert KEY not in completed.stdout + completed.stderr
    assert "validation" in completed.stderr.lower()


def test_malformed_read_preserves_http_metadata() -> None:
    backend = Backend(
        bank_reply("hermes"),
        httpx.Response(200, headers={"Retry-After": "12"}, content=b"invalid JSON"),
    )
    result = read_result(call(backend, "recall", {"bank": "hermes", "query": "fact"}), error=True)[
        "error"
    ]
    assert result["code"] == "invalid_upstream" and result["status"] == 200
    assert result["retry_after"] == "12"
    backend = Backend(bank_reply("obsidian"), reply({"id": DOC, "bank_id": "obsidian"}))
    result = read_result(call(backend, "vault_read", {"document_id": DOC}), error=True)["error"]
    assert result["code"] == "invalid_upstream" and result["status"] == 200


def test_short_development_key_preserves_mcp_envelopes() -> None:
    command = entrypoint()
    short_key = "true"
    env = {"HINDSIGHT_API_URL": "http://127.0.0.1:1", "HINDSIGHT_API_KEY": short_key}

    async def verify() -> None:
        async with stdio_client(StdioServerParameters(command=str(command), env=env)) as (
            reader,
            writer,
        ):
            async with ClientSession(reader, writer) as session:
                await session.initialize()
                assert len((await session.list_tools()).tools) == 6
                result = await session.call_tool("recall", {"bank": "hermes", "query": short_key})
                assert read_result(result, error=True)["error"]["code"] == "policy_rejected"
        async with httpx.AsyncClient(transport=httpx.MockTransport(Backend().handle)) as upstream:
            service = SecondBrain(
                HindsightClient(Settings("https://example.test", short_key), upstream)
            )
            app = http_app(build_server(service), short_key)
            async with app.router.lifespan_context(app):
                async with httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=app),
                    headers={"Authorization": f"Bearer {short_key}"},
                ) as client:
                    async with streamable_http_client(
                        "http://127.0.0.1:8765/mcp", http_client=client
                    ) as (reader, writer, _):
                        async with ClientSession(reader, writer) as session:
                            await session.initialize()
                            assert len((await session.list_tools()).tools) == 6

    asyncio.run(verify())


def test_defense_in_depth_blocks_configured_key_in_retained_values_and_results() -> None:
    assert prohibited_retention("example " + KEY, "source", KEY)
    backend = Backend(bank_reply("hermes"), reply({"results": [fact("fact-1", text=KEY)]}))
    result = read_result(call(backend, "recall", {"bank": "hermes", "query": "fact"}), error=True)
    assert result["error"]["code"] == "policy_rejected"


def test_protocol_error_data_and_logging_do_not_echo_configured_key() -> None:
    frame = json.dumps(
        {
            "jsonrpc": "2.0",
            "id": KEY,
            "error": {"code": -32602, "message": KEY, "data": {"input": KEY}},
        }
    )
    safe = sanitize_protocol_frame(frame, KEY)
    assert KEY not in safe and json.loads(safe)["jsonrpc"] == "2.0"
    try:
        raise ValueError(KEY)
    except ValueError:
        record = logging.LogRecord(
            "mcp", logging.ERROR, __file__, 1, "Input %s", (KEY,), sys.exc_info(), sinfo=KEY
        )
    assert CredentialLogFilter(KEY).filter(record)
    assert KEY not in record.getMessage()
    assert record.exc_text is not None and KEY not in record.exc_text
    assert record.stack_info is not None and KEY not in record.stack_info
