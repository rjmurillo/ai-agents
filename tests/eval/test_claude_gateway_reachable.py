"""Tests for the gateway reachability check (issue #7650).

A hub that is down used to cost one CLI timeout per call. The check stops the
run in seconds, with an error the retry loop does not repeat. The sockets here
belong to the test, so a hub on this machine changes nothing.
"""

from __future__ import annotations

import os
import socket
import ssl
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from email.message import Message
from http.server import BaseHTTPRequestHandler, HTTPServer
from types import SimpleNamespace
from typing import TYPE_CHECKING, ClassVar, override
from urllib.error import HTTPError, URLError

import pytest

from tests.eval._anthropic_stop_metadata_test_support import _eval_api_adapter
from tests.eval._cli_transport_test_support import (
    MESSAGES,
    Recorder,
    _claude_cli,
    claude_payload,
    install_runner,
)
from tests.eval._gateway_test_support import (
    GATEWAY_TOKEN,
    MODEL,
    ClaudeProvider,
    clear_claude_env,
    export_gateway,
)
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from pathlib import Path
    from urllib.request import Request

gateway = sys.modules["_claude_gateway"]
errors = sys.modules["_eval_errors"]
REAL_CHECK = gateway.require_reachable_gateway

_PROXY_NAMES = ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY")


class _Refuses(BaseHTTPRequestHandler):
    """A hub that answers, and refuses the unauthenticated check."""

    seen: ClassVar[list[str]] = []

    def do_HEAD(self) -> None:
        type(self).seen.append(str(self.headers))
        self.send_response(401)
        self.end_headers()

    @override
    def log_message(self, format: str, *args: str) -> None:
        """Keep the access log out of the test output."""


@pytest.fixture
def hub_env(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    clear_claude_env(monkeypatch)
    export_gateway(monkeypatch)
    for name in _PROXY_NAMES:
        monkeypatch.delenv(name, raising=False)
        monkeypatch.delenv(name.lower(), raising=False)
    monkeypatch.setattr(gateway, "_ANSWERED", {})
    monkeypatch.setattr(_claude_cli, "require_reachable_gateway", REAL_CHECK)
    return monkeypatch


@pytest.fixture
def silent_port() -> Iterator[int]:
    """Open a port that accepts a connection and never answers: a hung hub.

    Yields:
        The port number.
    """
    with socket.create_server(("127.0.0.1", 0)) as server:
        yield server.getsockname()[1]


@pytest.fixture
def closed_port() -> int:
    with socket.create_server(("127.0.0.1", 0)) as server:
        port: int = server.getsockname()[1]
    return port


@pytest.fixture
def requests_seen() -> list[bytes]:
    """The requests that the `replies_with` peers read, in order."""
    return []


@pytest.fixture
def replies_with(requests_seen: list[bytes]) -> Iterator[Callable[[bytes], int]]:
    """Start peers that read one request, send fixed bytes, and close.

    Yields:
        A function that starts one peer for a reply and returns its port.
    """
    servers: list[socket.socket] = []

    def start(reply: bytes) -> int:
        server = socket.create_server(("127.0.0.1", 0))
        servers.append(server)

        def serve() -> None:
            while True:
                try:
                    peer, _ = server.accept()
                except OSError:
                    return
                with peer:
                    requests_seen.append(peer.recv(4096))
                    peer.sendall(reply)

        threading.Thread(target=serve, daemon=True).start()
        port: int = server.getsockname()[1]
        return port

    yield start
    for server in servers:
        server.shutdown(socket.SHUT_RDWR)
        server.close()


def test_a_hub_that_answers_passes_and_sees_no_token(hub_env: pytest.MonkeyPatch) -> None:
    _Refuses.seen = []
    server = HTTPServer(("127.0.0.1", 0), _Refuses)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        hub_env.setenv("ANTHROPIC_BASE_URL", f"http://127.0.0.1:{server.server_port}/api")
        gateway.require_reachable_gateway()
        gateway.require_reachable_gateway()
    finally:
        server.shutdown()
        server.server_close()
        thread.join()

    expect_equal(len(_Refuses.seen), 1)
    expect(GATEWAY_TOKEN not in _Refuses.seen[0], "GATEWAY_TOKEN is in _Refuses.seen[0]")


def test_a_stopped_hub_fails_before_the_cli_starts(
    hub_env: pytest.MonkeyPatch, closed_port: int
) -> None:
    hub_env.setenv("ANTHROPIC_BASE_URL", f"http://127.0.0.1:{closed_port}")
    recorder = Recorder(stdout=claude_payload(model=MODEL))
    install_runner(hub_env, recorder)

    with pytest.raises(
        errors.GatewayUnusableError, match=r"no answer from 127\.0\.0\.1"
    ) as excinfo:
        ClaudeProvider().complete(messages=MESSAGES, model=MODEL)

    expect_equal(recorder.calls, [])
    expect(GATEWAY_TOKEN not in str(excinfo.value), "GATEWAY_TOKEN is in str(excinfo.value)")


def test_a_hung_hub_fails_within_the_check_timeout(
    hub_env: pytest.MonkeyPatch, silent_port: int
) -> None:
    hub_env.setenv("ANTHROPIC_BASE_URL", f"http://127.0.0.1:{silent_port}")
    limit_seconds = 5
    started = time.monotonic()

    with pytest.raises(errors.GatewayUnusableError, match=r"within 0\.2s"):
        gateway.require_reachable_gateway(timeout=0.2)

    expect(time.monotonic() - started < limit_seconds, "the check outlived its timeout")


def test_a_hung_hub_costs_one_check_for_the_whole_run(hub_env: pytest.MonkeyPatch) -> None:
    """Runners call from many threads. Each must fail, and one check must do."""
    checks: list[str] = []

    def no_answer(address: str, _proxy: str | None, _timeout: float) -> bool:
        checks.append(address)
        time.sleep(0.05)
        return False

    def call(_index: int) -> bool:
        with pytest.raises(errors.GatewayUnusableError):
            gateway.require_reachable_gateway()
        return True

    hub_env.setattr(gateway, "_answers", no_answer)
    with ThreadPoolExecutor(8) as pool:
        expect(all(pool.map(call, range(24))), "not true: all(pool.map(call, range(24)))")

    expect_equal(checks, ["http://127.0.0.1:8319"])


def test_a_hub_that_closes_without_a_reply_is_down(
    hub_env: pytest.MonkeyPatch, replies_with: Callable[[bytes], int]
) -> None:
    hub_env.setenv("ANTHROPIC_BASE_URL", f"http://127.0.0.1:{replies_with(b'')}")

    with pytest.raises(errors.GatewayUnusableError, match="no answer"):
        gateway.require_reachable_gateway(timeout=1)


@pytest.mark.parametrize("state", ["hung", "stopped", "closes"])
def test_an_https_gateway_that_does_not_reply_is_down(
    hub_env: pytest.MonkeyPatch,
    silent_port: int,
    closed_port: int,
    replies_with: Callable[[bytes], int],
    state: str,
) -> None:
    ports = {"hung": silent_port, "stopped": closed_port, "closes": replies_with(b"")}
    hub_env.setenv("ANTHROPIC_BASE_URL", f"https://127.0.0.1:{ports[state]}")

    with pytest.raises(errors.GatewayUnusableError, match="no answer"):
        gateway.require_reachable_gateway(timeout=0.2)


def test_a_fault_on_this_side_is_not_a_stopped_hub(
    hub_env: pytest.MonkeyPatch,
    replies_with: Callable[[bytes], int],
    requests_seen: list[bytes],
    tmp_path: Path,
) -> None:
    port = replies_with(b"HTTP/1.1 401 Unauthorized\r\n\r\n")
    hub_env.setenv("ANTHROPIC_BASE_URL", f"http://127.0.0.1:{port}")
    hub_env.setenv("SSLKEYLOGFILE", str(tmp_path / "absent" / "keys.log"))

    with pytest.raises(errors.GatewayUnusableError, match=r"on this machine: .*keys\.log"):
        REAL_CHECK(5)

    # The hub is not saved as down: with the fault gone, the next check passes.
    hub_env.delenv("SSLKEYLOGFILE")
    REAL_CHECK(5)
    expect_equal(len(requests_seen), 1)


def test_a_redirect_is_a_reply_and_is_not_followed(
    hub_env: pytest.MonkeyPatch,
    replies_with: Callable[[bytes], int],
    requests_seen: list[bytes],
    closed_port: int,
) -> None:
    target = f"Location: http://127.0.0.1:{closed_port}/".encode()
    port = replies_with(b"HTTP/1.1 302 Found\r\n" + target + b"\r\n\r\n")
    hub_env.setenv("ANTHROPIC_BASE_URL", f"http://127.0.0.1:{port}")

    REAL_CHECK(5)

    expect_equal(len(requests_seen), 1)


def test_a_plain_http_peer_on_an_https_url_is_down(
    hub_env: pytest.MonkeyPatch, replies_with: Callable[[bytes], int]
) -> None:
    port = replies_with(b"HTTP/1.1 400 Bad Request\r\nContent-Length: 0\r\n\r\n")
    hub_env.setenv("ANTHROPIC_BASE_URL", f"https://127.0.0.1:{port}")

    with pytest.raises(errors.GatewayUnusableError, match="no answer from"):
        gateway.require_reachable_gateway(timeout=1)


def test_a_reply_that_trickles_in_does_not_extend_the_check(hub_env: pytest.MonkeyPatch) -> None:
    """Each byte resets a socket timeout, so only a total limit stops this one."""
    stop = threading.Event()
    with socket.create_server(("127.0.0.1", 0)) as server:

        def trickle() -> None:
            peer, _ = server.accept()
            with peer:
                peer.recv(4096)
                peer.sendall(b"HTTP/1.1 200")
                while not stop.wait(0.05):
                    peer.sendall(b" ")
                peer.sendall(b"\r\nContent-Length: 0\r\n\r\n")

        thread = threading.Thread(target=trickle, daemon=True)
        thread.start()
        hub_env.setenv("ANTHROPIC_BASE_URL", f"http://127.0.0.1:{server.getsockname()[1]}")
        try:
            with pytest.raises(errors.GatewayUnusableError, match="no answer from"):
                gateway.require_reachable_gateway(timeout=0.3)
        finally:
            stop.set()
            thread.join(5)


def test_a_certificate_only_the_cli_trusts_is_a_reply(hub_env: pytest.MonkeyPatch) -> None:
    """The CLI may trust a private CA, so this check must not refuse the run."""

    asked: list[str] = []

    def untrusted(request: Request, **_timeout: float) -> None:
        asked.append(request.full_url)
        raise URLError(ssl.SSLCertVerificationError(1, "self-signed certificate"))

    hub_env.setattr(gateway, "build_opener", lambda *_: SimpleNamespace(open=untrusted))
    hub_env.setenv("ANTHROPIC_BASE_URL", "https://hub.example")

    gateway.require_reachable_gateway()

    expect_equal([url.rstrip("/") for url in asked], ["https://hub.example"])


@pytest.mark.parametrize(
    "url",
    [
        "127.0.0.1:8319",
        "localhost:8319",
        "ftp://hub.example",
        "http://",
        "http://bad host:80",
        "http://bad\thost:80",
        "http://a..b:80",
        "http://hub.example:port",
        "http://my%20hub:80",
        "http://10.0.0.1:1\\@127.0.0.1:80",
        "http://fa\u00df.example:8443",
    ],
)
def test_a_url_without_a_scheme_or_host_says_why(hub_env: pytest.MonkeyPatch, url: str) -> None:
    hub_env.setenv("ANTHROPIC_BASE_URL", url)

    with pytest.raises(errors.GatewayUnusableError, match="must start with http://"):
        gateway.require_reachable_gateway()


_UNAUTHORIZED = b"HTTP/1.1 401 Unauthorized\r\nContent-Length: 0\r\n\r\n"
_BAD_GATEWAY = b"HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\n\r\n"
_PROXY_AUTH = b"HTTP/1.1 407 Proxy Authentication Required\r\nContent-Length: 0\r\n\r\n"


@pytest.mark.parametrize("scheme", ["http", "https"])
@pytest.mark.parametrize("proxy_reply", [_BAD_GATEWAY, _PROXY_AUTH, None])
def test_a_hub_the_proxy_cannot_reach_is_down(
    hub_env: pytest.MonkeyPatch,
    closed_port: int,
    replies_with: Callable[[bytes], int],
    scheme: str,
    proxy_reply: bytes | None,
) -> None:
    port = replies_with(proxy_reply) if proxy_reply else closed_port
    hub_env.setenv("ANTHROPIC_BASE_URL", f"{scheme}://hub.example")
    hub_env.setenv(f"{scheme.upper()}_PROXY", f"http://user:proxy-secret@127.0.0.1:{port}")

    with pytest.raises(errors.GatewayUnusableError, match="through the proxy") as excinfo:
        gateway.require_reachable_gateway(timeout=1)

    expect("NO_PROXY" in str(excinfo.value), '"NO_PROXY" is missing from str(excinfo.value)')
    expect("proxy-secret" not in str(excinfo.value), '"proxy-secret" is in str(excinfo.value)')


@pytest.mark.parametrize(
    "proxy", ["http:/user:proxy-secret@proxy:3128", "http://a..b:3128", "http://127.0.0.1:abc"]
)
def test_an_unreadable_proxy_url_fails_without_its_password(
    hub_env: pytest.MonkeyPatch, proxy: str
) -> None:
    hub_env.setenv("ANTHROPIC_BASE_URL", "http://hub.example")
    hub_env.setenv("HTTP_PROXY", proxy)

    with pytest.raises(errors.GatewayUnusableError, match="HTTP_PROXY is not") as excinfo:
        gateway.require_reachable_gateway(timeout=1)

    expect("proxy-secret" not in str(excinfo.value), '"proxy-secret" is in str(excinfo.value)')
    expect(excinfo.value.__suppress_context__, "not true: excinfo.value.__suppress_context__")


@pytest.mark.parametrize("host", ["xn--fa-hia.example", "h" * 63, "[::1]"])
def test_the_check_asks_the_host_the_cli_calls(hub_env: pytest.MonkeyPatch, host: str) -> None:
    checks: list[str] = []

    def answer(address: str, _proxy: str | None, _timeout: float) -> bool:
        checks.append(address)
        return True

    hub_env.setattr(gateway, "_answers", answer)
    hub_env.setenv("ANTHROPIC_BASE_URL", f"https://{host}:8443")

    gateway.require_reachable_gateway()

    expect_equal(checks, [f"https://{host}:8443"])


def test_a_hub_that_answers_through_the_proxy_passes(
    hub_env: pytest.MonkeyPatch,
    replies_with: Callable[[bytes], int],
    requests_seen: list[bytes],
) -> None:
    hub_env.setenv("ANTHROPIC_BASE_URL", "http://hub.example")
    hub_env.setenv("HTTP_PROXY", f"http://127.0.0.1:{replies_with(_UNAUTHORIZED)}")

    gateway.require_reachable_gateway(timeout=1)

    expect_equal([seen.startswith(b"HEAD http://hub.example") for seen in requests_seen], [True])


def test_a_status_through_an_https_tunnel_is_the_hub_reply(hub_env: pytest.MonkeyPatch) -> None:
    asked: list[str] = []

    def tunnel(request: Request, **_timeout: float) -> None:
        asked.append(request.full_url)
        raise HTTPError(request.full_url, 503, "busy", Message(), None)

    hub_env.setattr(gateway, "build_opener", lambda *_: SimpleNamespace(open=tunnel))
    hub_env.setenv("ANTHROPIC_BASE_URL", "https://hub.example")
    hub_env.setenv("HTTPS_PROXY", "http://127.0.0.1:3128")

    gateway.require_reachable_gateway(timeout=1)

    expect_equal([url.rstrip("/") for url in asked], ["https://hub.example"])


def test_no_proxy_makes_the_check_direct(
    hub_env: pytest.MonkeyPatch,
    closed_port: int,
    replies_with: Callable[[bytes], int],
    requests_seen: list[bytes],
) -> None:
    hub_env.setenv("ANTHROPIC_BASE_URL", f"http://127.0.0.1:{replies_with(_UNAUTHORIZED)}")
    hub_env.setenv("HTTP_PROXY", f"http://127.0.0.1:{closed_port}")
    hub_env.setenv("NO_PROXY", "127.0.0.1,localhost")

    gateway.require_reachable_gateway(timeout=1)

    expect_equal(len(requests_seen), 1)


@pytest.mark.parametrize(
    ("name", "proxy"),
    [("HTTP_PROXY", "socks5://127.0.0.1:1"), ("ALL_PROXY", "http://127.0.0.1:1")],
)
def test_a_proxy_this_check_cannot_use_leaves_the_run_alone(
    hub_env: pytest.MonkeyPatch, name: str, proxy: str
) -> None:
    hub_env.setenv("ANTHROPIC_BASE_URL", "http://hub.example")
    hub_env.setenv(name, proxy)
    opened: list[str] = []
    hub_env.setattr(gateway, "build_opener", lambda *_: opened.append("a check"))

    gateway.require_reachable_gateway(timeout=1)

    expect_equal(opened, [])


def test_a_child_without_the_proxy_gets_a_direct_check(
    hub_env: pytest.MonkeyPatch,
    closed_port: int,
    replies_with: Callable[[bytes], int],
    tmp_path: Path,
) -> None:
    """The skill harness drops the proxy names, so its child connects directly."""
    hub_env.setenv("ANTHROPIC_BASE_URL", f"http://127.0.0.1:{closed_port}")
    hub_env.setenv("HTTP_PROXY", f"http://127.0.0.1:{replies_with(_UNAUTHORIZED)}")
    install_runner(hub_env, Recorder(stdout=claude_payload(model=MODEL)))
    provider = ClaudeProvider()
    step = gateway.gateway_preempt(os.environ)

    provider.complete(messages=MESSAGES, model=MODEL)
    with pytest.raises(errors.GatewayUnusableError, match="no answer"):
        provider._build_env(tmp_path, step, inherit=False)


def _adapter_failure(monkeypatch: pytest.MonkeyPatch) -> tuple[SimpleNamespace, list[float]]:
    monkeypatch.setenv("EVAL_PROVIDER", "claude-subscription")
    waits: list[float] = []
    adapter = _eval_api_adapter.AnthropicAPIAdapter(sleep=waits.append)
    return adapter.call_model("Say PONG", MODEL, "F1", "agent", 1), waits


def test_the_retry_loop_tries_a_stopped_hub_once_and_says_why(
    hub_env: pytest.MonkeyPatch, closed_port: int, capsys: pytest.CaptureFixture[str]
) -> None:
    hub_env.setenv("ANTHROPIC_BASE_URL", f"http://127.0.0.1:{closed_port}")

    result, waits = _adapter_failure(hub_env)

    expect_equal(result.outcome, "error")
    expect_equal(waits, [])
    logged = capsys.readouterr().err
    expect(
        f"no answer from 127.0.0.1:{closed_port}" in logged,
        "the log does not name the hub",
    )
    expect(GATEWAY_TOKEN not in logged, "GATEWAY_TOKEN is in logged")


def test_the_retry_loop_tries_a_vanished_pair_once(hub_env: pytest.MonkeyPatch) -> None:
    hub_env.setattr(_claude_cli, "require_reachable_gateway", lambda **_: None)
    recorder = Recorder(stdout=claude_payload(model=MODEL))
    install_runner(hub_env, recorder)
    ClaudeProvider().complete(messages=MESSAGES, model=MODEL)
    hub_env.delenv("ANTHROPIC_AUTH_TOKEN")

    result, waits = _adapter_failure(hub_env)

    expect_equal(result.outcome, "error")
    expect_equal(waits, [])
    expect_equal(len(recorder.calls), 1)
