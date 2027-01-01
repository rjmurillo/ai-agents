"""Let the sealed jail read one outside host: the rule registry of the pre-push scan.

The push hook of the repository runs Semgrep, which reads its rules from the registry on each
run. Without them the hook refuses every push, as it must. The jail gets a proxy that opens a
tunnel to this one host and refuses each other target. The servers behind the host also serve
other sites, so the tunnel stays open only for a TLS session that asks for the registry by name.
"""

from __future__ import annotations

import socket
import ssl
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


def _hello(link: socket.socket) -> tuple[bytes, list[str | None]]:
    """Read the first message of a TLS client.

    Returns:
        The bytes that it sent, and the server name that it asked for, if it got that far.
    """
    names: list[str | None] = []
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.sni_callback = lambda _session, name, _context: names.append(name)
    incoming = ssl.MemoryBIO()
    session = context.wrap_bio(incoming, ssl.MemoryBIO(), server_side=True)
    sent = b""
    while len(sent) < HEAD_LIMIT and (data := link.recv(4096)):
        sent += data
        incoming.write(data)
        try:
            session.do_handshake()
        except ssl.SSLWantReadError:
            continue
        except ssl.SSLError:
            # This side has no certificate, so each complete message ends here.
            break
    return sent, names


def _upstream(link: socket.socket) -> socket.socket | None:
    """Connect a client to the registry when it asks for that host and no other.

    Returns:
        The connection, or None for a refused client.
    """
    host, port = REGISTRY
    if _head(link).split()[:2] != [b"CONNECT", f"{host}:{port}".encode()]:
        link.sendall(b"HTTP/1.1 403 Forbidden\r\n\r\n")
        return None
    link.sendall(b"HTTP/1.1 200 Connection established\r\n\r\n")
    sent, names = _hello(link)
    if names != [host]:
        return None
    upstream = relay.tcp_connect(host, port)
    upstream.sendall(sent)
    return upstream


def _tunnel(link: socket.socket) -> None:
    try:
        upstream = _upstream(link)
    except OSError:
        upstream = None
    if upstream is None:
        link.close()
        return
    link.settimeout(relay.SILENCE_TIMEOUT_SECONDS)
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
