"""The jail's one way to the internet leads to the rule registry only."""

from __future__ import annotations

import socket
import ssl
import time
from typing import TYPE_CHECKING

import pytest

from scripts.factory.loop_proof import registry
from scripts.factory.loop_proof.sandbox import SEALED
from scripts.oneshot_cases import relay
from tests.factory.factory_helpers import check_contains, check_equal, check_flag

if TYPE_CHECKING:
    from collections.abc import Generator
    from pathlib import Path

ALLOWED = b"CONNECT semgrep.dev:443 HTTP/1.1\r\nHost: semgrep.dev:443\r\n\r\n"
OPEN = b"HTTP/1.1 200 Connection established\r\n\r\n"
# Two parts that a client sends at different times arrive as two reads.
PAUSE = 0.05


@pytest.fixture
def proxy(tmp_path: Path) -> Generator[Path]:
    """Serve the proxy on a unix socket.

    Yields:
        The path of the socket.
    """
    path = tmp_path / "registry.sock"
    with registry.serving(path):
        yield path


@pytest.fixture
def targets(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, int]]:
    """Replace the outside host with an echo.

    Returns:
        The targets that the proxy opened.
    """
    opened: list[tuple[str, int]] = []
    received: list[socket.socket] = []

    def dial(host: str, port: int) -> socket.socket:
        opened.append((host, port))
        near, far = socket.socketpair()
        far.sendall(b"rules")
        far.shutdown(socket.SHUT_WR)
        received.append(far)
        return near

    monkeypatch.setattr(relay, "tcp_connect", dial)
    return opened


def _hello(name: str | None) -> bytes:
    context = ssl.create_default_context()
    context.check_hostname = False
    sent = ssl.MemoryBIO()
    session = context.wrap_bio(ssl.MemoryBIO(), sent, server_hostname=name)
    with pytest.raises(ssl.SSLWantReadError):
        session.do_handshake()
    return sent.read()


def _answer(path: Path, *parts: bytes) -> bytes:
    with relay.unix_connect(str(path)) as link:
        link.settimeout(10)
        for part in parts:
            link.sendall(part)
            time.sleep(PAUSE)
        link.shutdown(socket.SHUT_WR)
        answer = b""
        while data := link.recv(1024):
            answer += data
    return answer


def test_the_registry_is_reached(proxy: Path, targets: list[tuple[str, int]]) -> None:
    hello = _hello("semgrep.dev")
    check_equal(_answer(proxy, ALLOWED, hello), OPEN + b"rules")
    check_equal(_answer(proxy, ALLOWED, hello[:300], hello[300:]), OPEN + b"rules")
    check_equal(targets, [("semgrep.dev", 443)] * 2)


@pytest.mark.parametrize(
    "first",
    [
        _hello("huggingface.co"),
        _hello(None),
        b"GET / HTTP/1.1\r\nHost: semgrep.dev\r\n\r\n",
        _hello("semgrep.dev")[:300],
        b"",
    ],
    ids=["other site", "no name", "no tls", "part of a message", "nothing"],
)
def test_the_tunnel_carries_only_tls_for_the_registry(
    proxy: Path, targets: list[tuple[str, int]], first: bytes
) -> None:
    check_equal(_answer(proxy, ALLOWED, first), OPEN)
    check_equal(targets, [])


@pytest.mark.parametrize(
    "request_head",
    [
        b"CONNECT github.com:443 HTTP/1.1\r\n\r\n",
        b"CONNECT semgrep.dev:80 HTTP/1.1\r\n\r\n",
        b"CONNECT semgrep.dev.example:443 HTTP/1.1\r\n\r\n",
        b"GET https://semgrep.dev:443/ HTTP/1.1\r\n\r\n",
        b"x" * registry.HEAD_LIMIT,
    ],
)
def test_each_other_target_is_refused(
    proxy: Path, targets: list[tuple[str, int]], request_head: bytes
) -> None:
    check_equal(_answer(proxy, request_head), b"HTTP/1.1 403 Forbidden\r\n\r\n")
    check_equal(targets, [])


def test_an_unreachable_registry_closes_the_link(
    proxy: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(*_: str | int) -> socket.socket:
        message = "no route"
        raise OSError(message)

    monkeypatch.setattr(relay, "tcp_connect", refuse)
    check_equal(_answer(proxy, ALLOWED, _hello("semgrep.dev")), OPEN)


def test_the_socket_goes_away_with_the_block(tmp_path: Path) -> None:
    path = tmp_path / "registry.sock"
    with registry.serving(path):
        check_flag(path.exists(), "socket", expected=True)
    check_flag(path.exists(), "socket", expected=False)


def test_a_sealed_command_uses_the_proxy_but_not_for_the_model() -> None:
    check_equal(SEALED["HTTPS_PROXY"], f"http://127.0.0.1:{registry.PORT}")
    check_contains(SEALED["NO_PROXY"], "127.0.0.1")
