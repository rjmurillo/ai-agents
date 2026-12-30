"""The jail's one way to the internet leads to the rule registry only."""

from __future__ import annotations

import socket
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

    def dial(host: str, port: int) -> socket.socket:
        opened.append((host, port))
        near, far = socket.socketpair()
        far.sendall(b"rules")
        far.close()
        return near

    monkeypatch.setattr(relay, "tcp_connect", dial)
    return opened


def _answer(path: Path, request: bytes) -> bytes:
    with relay.unix_connect(str(path)) as link:
        link.settimeout(10)
        link.sendall(request)
        answer = b""
        while data := link.recv(1024):
            answer += data
    return answer


def test_the_registry_is_reached(proxy: Path, targets: list[tuple[str, int]]) -> None:
    answer = _answer(proxy, ALLOWED)
    check_equal(answer, b"HTTP/1.1 200 Connection established\r\n\r\nrules")
    check_equal(targets, [("semgrep.dev", 443)])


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
    check_equal(_answer(proxy, ALLOWED), b"")


def test_the_socket_goes_away_with_the_block(tmp_path: Path) -> None:
    path = tmp_path / "registry.sock"
    with registry.serving(path):
        check_flag(path.exists(), "socket", expected=True)
    check_flag(path.exists(), "socket", expected=False)


def test_a_sealed_command_uses_the_proxy_but_not_for_the_model() -> None:
    check_equal(SEALED["HTTPS_PROXY"], f"http://127.0.0.1:{registry.PORT}")
    check_contains(SEALED["NO_PROXY"], "127.0.0.1")
