"""Let the sealed jail read one outside host: the rule registry of the pre-push scan.

The push hook of the repository runs Semgrep, which reads its rules from the registry on each
run. Without them the hook refuses every push, as it must. The jail gets a proxy that opens a
tunnel to this one host and refuses each other target.
"""

from __future__ import annotations

import socket
from contextlib import contextmanager
from threading import Thread
from typing import TYPE_CHECKING

from scripts.oneshot_cases import relay

if TYPE_CHECKING:
    from collections.abc import Generator
    from pathlib import Path

REGISTRY = ("semgrep.dev", 443)
PORT = "47129"
ENVIRONMENT = {"HTTPS_PROXY": f"http://127.0.0.1:{PORT}", "NO_PROXY": "127.0.0.1,localhost"}
HEAD_LIMIT = 16_384
HEAD_END = b"\r\n\r\n"


def _head(link: socket.socket) -> bytes:
    head = b""
    while HEAD_END not in head and len(head) < HEAD_LIMIT and (data := link.recv(1024)):
        head += data
    return head


def _tunnel(link: socket.socket) -> None:
    host, port = REGISTRY
    try:
        if _head(link).split()[:2] != [b"CONNECT", f"{host}:{port}".encode()]:
            link.sendall(b"HTTP/1.1 403 Forbidden\r\n\r\n")
            link.close()
            return
        upstream = relay.tcp_connect(host, port)
    except OSError:
        link.close()
        return
    link.settimeout(relay.SILENCE_TIMEOUT_SECONDS)
    link.sendall(b"HTTP/1.1 200 Connection established\r\n\r\n")
    relay.bridge(link, upstream)


def _dial() -> socket.socket:
    near, far = socket.socketpair()
    far.settimeout(relay.CONNECT_TIMEOUT_SECONDS)
    Thread(target=_tunnel, args=(far,), daemon=True).start()
    return near


@contextmanager
def serving(path: Path) -> Generator[None]:
    """Offer the proxy on the unix socket ``path`` while the block runs."""
    path.unlink(missing_ok=True)
    try:
        with relay.serving(relay.unix_listener(path), _dial):
            yield
    finally:
        path.unlink(missing_ok=True)
