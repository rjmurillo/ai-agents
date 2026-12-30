"""Tests for the rules that a model call must meet to leave the sandbox."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from scripts.cradle.request_filter import refusal, worst_case
from tests.cradle.cradle_helpers import BODY, CALL, refuse
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from scripts.cradle.record import Record
    from scripts.friction_judge.schema import JsonValue

COUNT = "/v1/messages/count_tokens?beta=true"


def with_block(block: Record) -> Record:
    return {**CALL, "messages": [{"role": "user", "content": [block]}]}


@pytest.mark.parametrize("target", ["/v1/messages", "/v1/messages?beta=true", COUNT])
def test_a_plain_model_call_may_pass(target: str) -> None:
    expect_equal(refusal("POST", target, json.dumps(CALL).encode()), None)


def test_each_field_that_claude_code_sends_may_pass() -> None:
    message: Record = {"role": "user", "content": "hi", "output_config": {}}
    more = dict.fromkeys(("metadata", "output_config", "stream", "system", "thinking"))
    clear = {"edits": [{"type": "clear_thinking_20251015", "keep": "all"}]}
    call = {**CALL, **more, "context_management": clear, "messages": [message]}
    expect_equal(refuse(call), None)


@pytest.mark.parametrize(
    ("method", "target"),
    [
        ("GET", "/v1/messages"),
        ("POST", "/v1/models"),
        ("POST", "/v1/messages/../models"),
        ("POST", "/v1/messages/batches"),
        ("POST", "http://example.com/v1/messages"),
        ("POST", "//example.com/v1/messages"),
        ("DELETE", "/v1/messages"),
        ("POST", "/v1/messages#/../models"),
        ("POST", "/v1/messages#"),
        ("POST", "//[x"),
        ("POST", "/v1/messages?beta=true&x=1"),
        ("POST", "/v1/messages?"),
    ],
)
def test_no_other_path_or_method_may_pass(method: str, target: str) -> None:
    expect(refusal(method, target, json.dumps(CALL).encode()), f"{method} {target} passed")


@pytest.mark.parametrize(
    "call",
    [
        {**CALL, "tools": [{"type": "web_search_20250305", "name": "web_search"}]},
        {**CALL, "tools": [{"type": "web_fetch_20250910", "name": "web_fetch"}]},
        {**CALL, "tools": [{"type": "code_execution_20250825", "name": "code_execution"}]},
        {**CALL, "tools": [{"type": ["custom"], "name": "x"}]},
        {**CALL, "tools": ["web_search"]},
        {**CALL, "tools": {"type": "web_search_20250305"}},
        {**CALL, "mcp_servers": [{"type": "url", "url": "https://example.com"}]},
        {**CALL, "container": "c1"},
        {**CALL, "context_management": {"edits": [{"type": "compact_20260112"}]}},
        {**CALL, "context_management": {"edits": [{"type": "clear_x"}, "compact"]}},
        {**CALL, "context_management": {"edits": [], "compact": True}},
        {**CALL, "context_management": {}},
        {**CALL, "context_management": []},
        {**CALL, "a_later_feature": {"url": "https://example.com"}},
        {**CALL, "messages": [{"role": "user", "content": "hi", "tools": []}]},
        {**CALL, "Tools": [{"type": "web_search_20250305", "name": "web_search"}]},
        {**CALL, "MCP_SERVERS": [{"type": "url", "url": "https://example.com"}]},
        {**CALL, "tools": [{"Type": "web_search_20250305", "name": "web_search"}]},
        with_block({"type": "image", "Source": {"type": "url", "url": "https://example.com/a"}}),
        with_block({"type": "image", "source": {"type": "text", "Type": "url"}}),
        {**CALL, "model": "gpt-6.2-sol"},
        {**CALL, "model": None},
        with_block({"type": "image", "source": {"type": "url", "url": "https://example.com/a"}}),
        with_block({"type": "document", "source": {"type": "file", "file_id": "f"}}),
        with_block(
            {"type": "tool_result", "content": [{"type": "image", "source": {"type": "url"}}]}
        ),
        with_block(
            {
                "type": "document",
                "source": {
                    "type": "content",
                    "content": [{"type": "image", "source": {"type": "url"}}],
                },
            }
        ),
        {**CALL, "system": [{"type": "document", "source": {"type": "url"}}]},
        with_block({"type": "tool_result", "content": {"source": {"type": "url"}}}),
        [],
        "text",
    ],
)
def test_a_call_that_makes_the_provider_act_may_not_pass(call: JsonValue) -> None:
    expect(refuse(call), f"passed: {call}")


def test_inline_content_and_a_tool_input_that_mentions_a_url_may_pass() -> None:
    image = {"type": "image", "source": {"type": "base64", "data": "AA=="}}
    expect_equal(refuse(with_block(image)), None)
    used = {"type": "tool_use", "id": "t", "name": "x", "input": {"source": {"type": "url"}}}
    expect_equal(refuse(with_block(used)), None)


def test_a_repeated_key_may_not_hide_a_tool() -> None:
    tool = '{"type": "web_search_20250305", "name": "web_search"}'
    body = f'{{"model": "claude-x", "tools": [{tool}], "tools": []}}'
    expect(refusal("POST", "/v1/messages", body.encode()), "passed")


@pytest.mark.parametrize(
    "body", [b"", b"{", b"\xff", b"[" * 200_000, BODY.decode().encode("utf-16")]
)
def test_a_body_that_is_not_json_may_not_pass(body: bytes) -> None:
    expect(refusal("POST", "/v1/messages", body), "passed")


def test_the_worst_case_counts_the_prompt_and_the_longest_reply() -> None:
    expect_equal(worst_case({"max_tokens": 10}, 96), 96 / 3 * 1.25 + 10 * 5)


@pytest.mark.parametrize("longest", [None, 0, -1, 64000.0, "10", [], 10**400, 1_000_001])
def test_a_reply_limit_that_hides_the_cost_may_not_pass(longest: JsonValue) -> None:
    expect(refuse({**CALL, "max_tokens": longest}), "passed")


def test_only_a_message_call_needs_a_reply_limit() -> None:
    body = json.dumps({**CALL, "max_tokens": None}).encode()
    expect_equal(refusal("POST", "/v1/messages/count_tokens", body), None)
