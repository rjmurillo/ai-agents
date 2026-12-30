"""Tests for the filter between a worker copy and the model gateway."""

from __future__ import annotations

import http.client
import json
import socket
import threading
from typing import TYPE_CHECKING

import pytest

from scripts.cradle import proxy
from scripts.cradle.proxy import GatewayLog, Reply, ToolUse, Upstream, serving
from scripts.cradle.request_filter import refusal, worst_case
from tests.cradle.cradle_helpers import STREAM, Gateway, serve_gateway, wait_until
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from collections.abc import Generator
    from pathlib import Path

    from scripts.cradle.record import Record
    from scripts.friction_judge.schema import JsonValue

CALL: Record = {
    "model": "claude-opus-5-6",
    "max_tokens": 100,
    "messages": [{"role": "user", "content": "hi"}],
    "tools": [{"name": "Bash", "input_schema": {}}, {"type": "custom", "name": "Read"}],
}
GATEWAY_KEY = "real-gateway-token"
BODY = json.dumps(CALL).encode()
COUNT = "/v1/messages/count_tokens?beta=true"


def with_block(block: Record) -> Record:
    return {**CALL, "messages": [{"role": "user", "content": [block]}]}


def refuse(call: JsonValue) -> str | None:
    return refusal("POST", "/v1/messages", json.dumps(call).encode())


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


@pytest.mark.parametrize("size", [1, 7, 4096])
def test_a_reply_is_read_the_same_at_any_chunk_size(size: int) -> None:
    reply = Reply()
    for start in range(0, len(STREAM), size):
        reply.feed(STREAM[start : start + size])
    reply.close()
    want = {
        "input_tokens": 5,
        "output_tokens": 42,
        "cache_read_tokens": 7,
        "cache_write_tokens": 9,
    }
    expect_equal((reply.tokens, reply.tool_uses), (want, {"toolu_a": "Bash"}))


def test_a_reply_that_is_one_object_is_read_too() -> None:
    reply = Reply()
    call = {"type": "tool_use", "id": "toolu_b", "name": "Read"}
    body = {"content": [call], "usage": {"output_tokens": 3}}
    reply.feed(json.dumps(body, indent=1).encode())
    reply.close()
    expect_equal((reply.tokens["output_tokens"], reply.tool_uses), (3, {"toolu_b": "Read"}))
    expect_equal(reply.tokens["input_tokens"], None)


def test_a_cut_reply_has_no_output_count_and_no_half_call() -> None:
    reply = Reply()
    reply.feed(STREAM[: STREAM.index(b'data: {"type": "content_block_stop"')])
    reply.close()
    expect_equal((reply.tokens["output_tokens"], reply.tool_uses), (None, {}))
    expect_equal(reply.tokens["input_tokens"], 5)


def test_the_worst_case_counts_the_prompt_and_the_longest_reply() -> None:
    expect_equal(worst_case({"max_tokens": 10}, 96), 96 / 3 * 1.25 + 10 * 5)


@pytest.mark.parametrize("longest", [None, 0, -1, 64000.0, "10", [], 10**400, 1_000_001])
def test_a_reply_limit_that_hides_the_cost_may_not_pass(longest: JsonValue) -> None:
    expect(refuse({**CALL, "max_tokens": longest}), "passed")


def test_only_a_message_call_needs_a_reply_limit() -> None:
    body = json.dumps({**CALL, "max_tokens": None}).encode()
    expect_equal(refusal("POST", "/v1/messages/count_tokens", body), None)


def test_a_call_that_waits_ends_with_the_run() -> None:
    log = GatewayLog(9, max_units=100)
    open_row(log, 60.0)
    late: list[Record | None] = []
    waiting = threading.Thread(target=lambda: late.append(log.admit("claude-x", 60.0)), daemon=True)
    waiting.start()
    waiting.join(0.2)
    log.close(0)
    waiting.join(10)
    expect_equal((late, len(log.requests), log.admit("claude-x")), ([None], 1, None))


def open_row(log: GatewayLog, cost: float) -> Record:
    row = log.admit("claude-x", cost)
    expect(row is not None, "the log gave no row")
    return row or {}


def test_a_reply_with_no_final_count_costs_its_worst_case() -> None:
    log = GatewayLog(9)
    ends = ((200, None, 50.0), (529, None, 50.0), (200, 1, 55.0))
    for status, count, want in ends:
        row, reply = open_row(log, 50.0), Reply()
        reply.tokens["output_tokens"] = count
        log.finish(row, status, reply)
        expect_equal(log.units, want)


def test_a_late_reply_does_not_change_the_log_of_an_ended_run() -> None:
    log = GatewayLog(9)
    in_time, late = open_row(log, 1.0), open_row(log, 1.0)
    ending = threading.Thread(target=log.close, daemon=True)
    ending.start()
    ending.join(0.1)
    log.finish(in_time, 200, Reply())
    log.close(0)
    log.finish(late, 200, Reply())
    log.refuse("GET", "/", "late")
    expect_equal([row["http_status"] for row in log.requests], [200, None])
    expect_equal(log.refused, [])


def test_calls_in_flight_count_before_their_replies() -> None:
    log = GatewayLog(9, max_units=100)
    first = open_row(log, 60.0)
    late: list[Record] = []
    second = threading.Thread(target=lambda: late.append(open_row(log, 60.0)), daemon=True)
    second.start()
    second.join(0.2)
    expect_equal(late, [])
    reply = Reply()
    reply.tokens["output_tokens"] = 1
    log.finish(first, 200, reply)
    second.join(10)
    expect_equal((len(late), late[0]["index"], log.exhausted), (1, 1, False))


def test_a_worker_cannot_make_a_refusal_long() -> None:
    long = "x" * 100_000
    log = GatewayLog(9)
    reason = refuse({**CALL, "tools": [{"type": long}]})
    log.refuse("POST", long, reason or "")
    expect(reason and len(str(log.refused)) < len(long) / 100, "the log holds the long text")
    expect(refuse({**CALL, "model": f"claude-{long}"}), "the long model name passed")


@pytest.fixture
def gateway() -> Generator[Gateway]:
    with serve_gateway() as found:
        yield found


def send(path: Path, method: str, target: str, body: bytes = b"") -> tuple[int, bytes]:
    link = http.client.HTTPConnection("localhost")
    link.sock = socket.socket(socket.AF_UNIX)
    link.sock.settimeout(10)
    link.sock.connect(str(path))
    link.request(method, target, body=body, headers={"Authorization": "Bearer placeholder"})
    answer = link.getresponse()
    found = answer.status, answer.read()
    link.close()
    return found


def send_raw(path: Path, raw: bytes) -> bytes:
    with socket.socket(socket.AF_UNIX) as link:
        link.settimeout(10)
        link.connect(str(path))
        link.sendall(raw)
        return link.recv(65536)


def test_the_proxy_tells_the_sessions_apart(tmp_path: Path, gateway: Gateway) -> None:
    log, body = GatewayLog(max_requests=5), json.dumps(CALL)
    with serving(tmp_path / "s", Upstream("127.0.0.1", gateway.port, "", GATEWAY_KEY), log):
        for name in ("mine", "other", None):
            named = f"X-Claude-Code-Session-Id: {name}\r\n" if name else ""
            head = f"POST /v1/messages HTTP/1.1\r\nHost: x\r\n{named}Content-Length: {len(body)}"
            send_raw(tmp_path / "s", f"{head}\r\n\r\n{body}".encode())
    expect_equal((len(log.requests), log.nested("mine"), log.nested("")), (3, {1, 2}, set()))


def test_the_proxy_adds_the_token_and_logs_the_call(tmp_path: Path, gateway: Gateway) -> None:
    log = GatewayLog(max_requests=5)
    upstream = Upstream("127.0.0.1", gateway.port, "/hub", GATEWAY_KEY)
    with serving(tmp_path / "s", upstream, log):
        status, body = send(
            tmp_path / "s", "POST", "/v1/messages?beta=true", json.dumps(CALL).encode()
        )
    expect_equal((status, body), (200, STREAM))
    target, headers = gateway.seen[0]
    expect_equal(
        (target, headers["authorization"]), ("/hub/v1/messages?beta=true", f"Bearer {GATEWAY_KEY}")
    )
    row = log.requests[0]
    expect_equal((row["http_status"], row["output_tokens"]), (200, 42))
    expect_equal(log.tool_uses, {"toolu_a": ToolUse(0, "Bash")})


def test_a_call_that_a_caller_got_is_known_before_the_reply_ends() -> None:
    log, reply = GatewayLog(9), Reply()
    row = open_row(log, 1.0)
    reply.feed(STREAM[: STREAM.index(b'data: {"type": "message_delta"')])
    log.hear(row, reply)
    log.close(0)
    expect_equal((row["http_status"], log.tool_uses), (None, {"toolu_a": ToolUse(0, "Bash")}))


def test_the_log_has_a_call_before_its_caller_gets_it(tmp_path: Path, gateway: Gateway) -> None:
    go = threading.Event()

    class SlowLog(GatewayLog):
        def hear(self, row: Record | None, reply: Reply) -> None:
            expect(not reply.tool_uses or go.wait(10), "nobody let the log go on")
            super().hear(row, reply)

    log, raw = SlowLog(max_requests=5), json.dumps(CALL).encode()
    head = f"POST /v1/messages HTTP/1.1\r\nHost: x\r\nContent-Length: {len(raw)}\r\n\r\n"
    seen = b""
    with serving(tmp_path / "s", Upstream("127.0.0.1", gateway.port, "", GATEWAY_KEY), log):
        with socket.socket(socket.AF_UNIX) as link:
            link.connect(str(tmp_path / "s"))
            link.sendall(head.encode() + raw)
            link.settimeout(0.3)
            with pytest.raises(TimeoutError):
                while b"toolu_a" not in seen:
                    seen += link.recv(65536)
            go.set()
            link.settimeout(10)
            while b"toolu_a" not in seen:
                seen += link.recv(65536)
            expect_equal(log.tool_uses, {"toolu_a": ToolUse(0, "Bash")})


@pytest.mark.parametrize("ended", [False, True])
def test_a_late_part_of_a_reply_does_not_change_the_log_of_an_ended_run(*, ended: bool) -> None:
    log, reply = GatewayLog(9), Reply()
    row = open_row(log, 1.0)
    reply.feed(STREAM)
    log.close(0)
    if ended:
        log.finish(row, 200, reply)
    else:
        log.hear(row, reply)
    expect_equal(log.tool_uses, {})


@pytest.mark.parametrize("left", [False, True])
def test_a_call_that_no_caller_got_is_not_in_the_log(*, left: bool) -> None:
    log, reply = GatewayLog(9), Reply()
    reply.feed(STREAM)
    reply.abandoned = left
    log.finish(open_row(log, 1.0), 200, reply)
    expect_equal(log.tool_uses, {} if left else {"toolu_a": ToolUse(0, "Bash")})


def test_a_refused_call_never_reaches_the_gateway(tmp_path: Path, gateway: Gateway) -> None:
    log = GatewayLog(max_requests=5)
    with serving(tmp_path / "s", Upstream("127.0.0.1", gateway.port, "", GATEWAY_KEY), log):
        for method in ("GET", "HEAD", "PUT", "DELETE", "PATCH", "OPTIONS"):
            expect_equal(send(tmp_path / "s", method, "/v0/management/config")[0], 403)
        search = {**CALL, "tools": [{"type": "web_search_20250305", "name": "web_search"}]}
        status, body = send(tmp_path / "s", "POST", "/v1/messages", json.dumps(search).encode())
    expect_equal((status, gateway.seen, log.requests), (403, [], []))
    expect(b"cradle: refused" in body, "the refusal does not say who refused")
    expect(GATEWAY_KEY.encode() not in body, "the refusal shows the token")
    expect_equal(len(log.refused), 7)


def test_a_run_cannot_exceed_its_calls(tmp_path: Path, gateway: Gateway) -> None:
    log = GatewayLog(max_requests=1)
    body = json.dumps(CALL).encode()
    with serving(tmp_path / "s", Upstream("127.0.0.1", gateway.port, "", GATEWAY_KEY), log):
        codes = [send(tmp_path / "s", "POST", "/v1/messages", body)[0] for _ in range(3)]
    expect_equal((codes, len(gateway.seen), log.exhausted), ([200, 403, 403], 1, True))


def test_a_dead_gateway_is_an_error_row_with_no_tokens(tmp_path: Path) -> None:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    log = GatewayLog(max_requests=5)
    with serving(tmp_path / "s", Upstream("127.0.0.1", port, "", GATEWAY_KEY), log):
        status, _ = send(tmp_path / "s", "POST", "/v1/messages", json.dumps(CALL).encode())
    expect_equal((status, log.requests[0]["http_status"]), (502, 502))
    expect_equal((log.requests[0]["output_tokens"], log.units), (None, 0.0))


def hang_up(server: socket.socket) -> None:
    server.accept()[0].close()


def test_a_gateway_that_takes_a_call_and_hangs_up_costs_the_worst_case(tmp_path: Path) -> None:
    log = GatewayLog(9)
    with socket.create_server(("127.0.0.1", 0)) as rude:
        upstream = Upstream("127.0.0.1", rude.getsockname()[1], "", GATEWAY_KEY)
        rudely = threading.Thread(target=hang_up, args=(rude,), daemon=True)
        rudely.start()
        with serving(tmp_path / "s", upstream, log):
            status, _ = send(tmp_path / "s", "POST", "/v1/messages", BODY)
    expect_equal((status, log.units), (502, worst_case(json.loads(BODY), len(BODY))))


def knock(path: Path) -> int:
    """Try one call.

    Returns:
        Its status, or 0 when the proxy hung up.
    """
    try:
        return send(path, "POST", "/v1/messages", BODY)[0]
    except (OSError, http.client.HTTPException):
        return 0


def test_a_thread_that_cannot_start_gives_its_place_back(
    tmp_path: Path, gateway: Gateway, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(proxy, "MAX_CALLERS", 1)
    path = tmp_path / "s"
    with serving(path, Upstream("127.0.0.1", gateway.port, "", GATEWAY_KEY), GatewayLog(9)):
        with monkeypatch.context() as full:

            def fail(_: threading.Thread) -> None:
                message = "can't start new thread"
                raise RuntimeError(message)

            full.setattr(threading.Thread, "start", fail)
            expect_equal(knock(path), 0)
        expect_equal(knock(path), 200)


def test_a_caller_that_sends_nothing_loses_its_place(
    tmp_path: Path, gateway: Gateway, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(proxy, "MAX_CALLERS", 1)
    monkeypatch.setattr("scripts.cradle.proxy._Handler.timeout", 0.2)
    path = tmp_path / "s"
    with (
        serving(path, Upstream("127.0.0.1", gateway.port, "", GATEWAY_KEY), GatewayLog(9)),
        socket.socket(socket.AF_UNIX) as idle,
    ):
        idle.settimeout(10)
        idle.connect(str(path))
        expect_equal(idle.recv(1), b"")


def test_too_many_callers_at_once_are_turned_away(
    tmp_path: Path, gateway: Gateway, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(proxy, "MAX_CALLERS", 2)
    log, path = GatewayLog(9), tmp_path / "s"
    idle = [socket.socket(socket.AF_UNIX) for _ in range(3)]
    with serving(path, Upstream("127.0.0.1", gateway.port, "", GATEWAY_KEY), log):
        for link in idle:
            link.settimeout(10)
            link.connect(str(path))
        expect_equal(idle[2].recv(1), b"")
        expect_equal([row["reason"] for row in log.refused], ["too many calls at once"])
        for link in idle:
            link.close()
        wait_until(lambda: knock(path))
    expect_equal(log.requests[0]["http_status"], 200)


def test_a_run_cannot_exceed_its_tokens(tmp_path: Path, gateway: Gateway) -> None:
    # The fake reply is worth 5 + 5 * 42 + 0.1 * 7 + 1.25 * 9 = 226.95 input tokens.
    log = GatewayLog(9, max_units=300)
    with serving(tmp_path / "s", Upstream("127.0.0.1", gateway.port, "", GATEWAY_KEY), log):
        codes = [send(tmp_path / "s", "POST", "/v1/messages", BODY)[0] for _ in range(3)]
    expect_equal((codes, log.exhausted, round(log.units, 2)), ([200, 200, 403], True, 453.9))


def test_a_client_that_hangs_up_pays_the_worst_case(tmp_path: Path) -> None:
    log = GatewayLog(9)
    with serve_gateway(pause=0.3) as slow:
        upstream = Upstream("127.0.0.1", slow.port, "", GATEWAY_KEY)
        with serving(tmp_path / "s", upstream, log), socket.socket(socket.AF_UNIX) as link:
            link.connect(str(tmp_path / "s"))
            head = f"POST /v1/messages HTTP/1.1\r\nContent-Length: {len(BODY)}\r\n\r\n"
            link.sendall(head.encode() + BODY)
            link.close()
            wait_until(lambda: log.units)
    expect_equal(log.units, worst_case(json.loads(BODY), len(BODY)))


def test_token_counts_have_an_end_too(tmp_path: Path, gateway: Gateway) -> None:
    log = GatewayLog(2)
    target = "/v1/messages/count_tokens"
    with serving(tmp_path / "s", Upstream("127.0.0.1", gateway.port, "", GATEWAY_KEY), log):
        codes = [send(tmp_path / "s", "POST", target, BODY)[0] for _ in range(3)]
    expect_equal((codes, log.requests), ([200, 200, 403], []))


def test_a_closed_run_asks_for_no_token_count(tmp_path: Path, gateway: Gateway) -> None:
    log = GatewayLog(9)
    target = "/v1/messages/count_tokens"
    with serving(tmp_path / "s", Upstream("127.0.0.1", gateway.port, "", GATEWAY_KEY), log):
        before = send(tmp_path / "s", "POST", target, BODY)[0]
        log.close()
        after = send(tmp_path / "s", "POST", target, BODY)[0]
    expect_equal((before, after, len(gateway.seen)), (200, 403, 1))


def test_only_known_headers_reach_the_gateway(tmp_path: Path, gateway: Gateway) -> None:
    raw = (
        "POST /v1/messages HTTP/1.1\r\nHost: x\r\nX-Forwarded-Host: evil\r\n"
        "Anthropic-Beta: a\r\nX-Api-Key: mine\r\n"
        f"Content-Length: {len(BODY)}\r\n\r\n"
    ).encode() + BODY
    with serving(
        tmp_path / "s", Upstream("127.0.0.1", gateway.port, "", GATEWAY_KEY), GatewayLog(9)
    ):
        expect(b" 200 " in send_raw(tmp_path / "s", raw), "the call failed")
    known = {"host", "content-length", "authorization", "accept-encoding", "anthropic-beta"}
    expect_equal(set(gateway.seen[0][1]), known | {"content-type"})


def test_an_empty_transfer_encoding_cannot_hide_a_second_one(
    tmp_path: Path, gateway: Gateway
) -> None:
    raw = (
        "POST /v1/messages HTTP/1.1\r\nTransfer-Encoding:\r\nTransfer-Encoding: chunked\r\n"
        f"Content-Length: {len(BODY)}\r\n\r\n"
    ).encode() + BODY
    with serving(
        tmp_path / "s", Upstream("127.0.0.1", gateway.port, "", GATEWAY_KEY), GatewayLog(9)
    ):
        expect(b" 403 " in send_raw(tmp_path / "s", raw), "the call passed")
    expect_equal(gateway.seen, [])
