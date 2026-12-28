"""Tests for the gateway reachability check (issue #7650).

A hub that is down used to cost one CLI timeout per call. The check stops the
run in seconds, with an error the retry loop does not repeat. The sockets here
belong to the test, so a hub on this machine changes nothing.
"""

from __future__ import annotations

import socket
import sys
import threading
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any

import pytest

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
    clear_claude_env,
    export_gateway,
)

gateway = sys.modules["_claude_gateway"]
errors = sys.modules["_eval_errors"]
REAL_CHECK = gateway.require_reachable_gateway

_PROXY_NAMES = ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY")


class _Refuses(BaseHTTPRequestHandler):
    """A hub that answers, and refuses the unauthenticated check."""

    seen: list[str] = []

    def do_HEAD(self) -> None:
        type(self).seen.append(str(self.headers))
        self.send_response(401)
        self.end_headers()

    def log_message(self, *_args: object) -> None:
        return None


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
    """A port that accepts a connection and never answers: a hung hub."""
    with socket.create_server(("127.0.0.1", 0)) as server:
        yield server.getsockname()[1]


@pytest.fixture
def closed_port() -> int:
    with socket.create_server(("127.0.0.1", 0)) as server:
        port: int = server.getsockname()[1]
    return port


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

    assert len(_Refuses.seen) == 1
    assert GATEWAY_TOKEN not in _Refuses.seen[0]


def test_a_stopped_hub_fails_before_the_cli_starts(
    hub_env: pytest.MonkeyPatch, closed_port: int
) -> None:
    hub_env.setenv("ANTHROPIC_BASE_URL", f"http://127.0.0.1:{closed_port}")
    recorder = Recorder(stdout=claude_payload(model=MODEL))
    install_runner(hub_env, recorder)

    with pytest.raises(errors.GatewayUnusableError, match="no answer from 127.0.0.1") as excinfo:
        _claude_cli._ClaudeCLIProvider().complete(messages=MESSAGES, model=MODEL)

    assert recorder.calls == []
    assert GATEWAY_TOKEN not in str(excinfo.value)


def test_a_hung_hub_fails_within_the_check_timeout(
    hub_env: pytest.MonkeyPatch, silent_port: int
) -> None:
    hub_env.setenv("ANTHROPIC_BASE_URL", f"http://127.0.0.1:{silent_port}")
    started = time.monotonic()

    with pytest.raises(errors.GatewayUnusableError, match="within 0.2s"):
        gateway.require_reachable_gateway(timeout=0.2)

    assert time.monotonic() - started < 5


def test_a_hung_hub_costs_one_check_for_the_whole_run(hub_env: pytest.MonkeyPatch) -> None:
    """Runners call from many threads. Each must fail, and one check must do."""
    checks: list[str] = []

    def no_answer(_scheme: str, host: str, _port: int | None, _timeout: float) -> bool:
        checks.append(host)
        time.sleep(0.05)
        return False

    def call(_index: int) -> bool:
        with pytest.raises(errors.GatewayUnusableError):
            gateway.require_reachable_gateway()
        return True

    hub_env.setattr(gateway, "_answers", no_answer)
    with ThreadPoolExecutor(8) as pool:
        assert all(pool.map(call, range(24)))

    assert checks == ["127.0.0.1"]


def test_an_https_gateway_needs_an_open_port(
    hub_env: pytest.MonkeyPatch, silent_port: int, closed_port: int
) -> None:
    hub_env.setenv("ANTHROPIC_BASE_URL", f"https://127.0.0.1:{silent_port}")
    gateway.require_reachable_gateway(timeout=1)

    hub_env.setenv("ANTHROPIC_BASE_URL", f"https://127.0.0.1:{closed_port}")
    with pytest.raises(errors.GatewayUnusableError, match="no answer"):
        gateway.require_reachable_gateway(timeout=1)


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
    ],
)
def test_a_url_without_a_scheme_or_host_says_why(hub_env: pytest.MonkeyPatch, url: str) -> None:
    hub_env.setenv("ANTHROPIC_BASE_URL", url)

    with pytest.raises(errors.GatewayUnusableError, match="must start with http://"):
        gateway.require_reachable_gateway()


@pytest.mark.parametrize(("no_proxy", "stopped"), [("", False), ("127.0.0.1,localhost", True)])
def test_a_proxied_gateway_is_not_checked_directly(
    hub_env: pytest.MonkeyPatch, closed_port: int, no_proxy: str, stopped: bool
) -> None:
    """The CLI reaches it through the proxy, so a direct check proves nothing."""
    hub_env.setenv("ANTHROPIC_BASE_URL", f"http://127.0.0.1:{closed_port}")
    hub_env.setenv("HTTP_PROXY", "http://proxy.example:3128")
    hub_env.setenv("NO_PROXY", no_proxy)

    if stopped:
        with pytest.raises(errors.GatewayUnusableError):
            gateway.require_reachable_gateway()
    else:
        gateway.require_reachable_gateway()


def test_a_child_without_the_proxy_gets_a_direct_check(
    hub_env: pytest.MonkeyPatch, closed_port: int, tmp_path: Path
) -> None:
    """The skill harness drops the proxy names, so its child connects directly."""
    hub_env.setenv("ANTHROPIC_BASE_URL", f"http://127.0.0.1:{closed_port}")
    hub_env.setenv("HTTP_PROXY", "http://proxy.example:3128")
    provider = _claude_cli._ClaudeCLIProvider()
    step = gateway.ResolvedCredential(gateway.STEP_GATEWAY)

    provider._build_env(tmp_path, step)
    with pytest.raises(errors.GatewayUnusableError, match="no answer"):
        provider._build_env(tmp_path, step, inherit=False)


def _adapter_failure(monkeypatch: pytest.MonkeyPatch) -> tuple[Any, list[float]]:
    from tests.eval._anthropic_stop_metadata_test_support import _eval_api_adapter

    monkeypatch.setenv("EVAL_PROVIDER", "claude-subscription")
    waits: list[float] = []
    adapter = _eval_api_adapter.AnthropicAPIAdapter(sleep=waits.append)
    return adapter.call_model("Say PONG", MODEL, "F1", "agent", 1), waits


def test_the_retry_loop_tries_a_stopped_hub_once(
    hub_env: pytest.MonkeyPatch, closed_port: int
) -> None:
    hub_env.setenv("ANTHROPIC_BASE_URL", f"http://127.0.0.1:{closed_port}")

    result, waits = _adapter_failure(hub_env)

    assert result.outcome == "error"
    assert waits == []


def test_the_retry_loop_tries_a_vanished_pair_once(hub_env: pytest.MonkeyPatch) -> None:
    hub_env.setattr(_claude_cli, "require_reachable_gateway", lambda **_: None)
    recorder = Recorder(stdout=claude_payload(model=MODEL))
    install_runner(hub_env, recorder)
    _claude_cli._ClaudeCLIProvider().complete(messages=MESSAGES, model=MODEL)
    hub_env.delenv("ANTHROPIC_AUTH_TOKEN")

    result, waits = _adapter_failure(hub_env)

    assert result.outcome == "error"
    assert waits == []
    assert len(recorder.calls) == 1
