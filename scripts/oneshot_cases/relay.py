"""Carry the model gateway into a sandbox that has no network.

The solver sandbox drops every network interface, so a solver cannot fetch the
merged fix. Its one way out is a unix socket. The host bridges that socket to
the gateway with ``serve``. Inside the sandbox this file runs as a script: it
offers the same gateway on loopback and starts the command.

Standard library only: the sandbox mounts this one file.

Usage:
    python relay.py SOCKET PORT COMMAND [ARG ...]

Exit codes: the command's own code. 2 means bad arguments.
"""

from __future__ import annotations

import contextlib
import socket
import subprocess
import sys
import threading
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable, Generator
    from pathlib import Path

    Connect = Callable[[], socket.socket]

CHUNK = 65536
CONNECT_TIMEOUT_SECONDS = 10.0
#: A model reply can be silent for minutes. No session lasts longer than this.
SILENCE_TIMEOUT_SECONDS = 3600.0
BACKLOG = 64
OWNER_ONLY = 0o600
MIN_ARGUMENTS = 3
LAST_PORT = 65535
EXIT_USAGE = 2


def pump(source: socket.socket, sink: socket.socket) -> None:
    """Copy bytes one way until the source closes, then half-close the sink.

    A timeout or a broken link ends both directions, so neither pump waits on a
    peer that stays open.
    """
    try:
        while data := source.recv(CHUNK):
            sink.sendall(data)
    except OSError:
        with contextlib.suppress(OSError):
            source.shutdown(socket.SHUT_RDWR)
        with contextlib.suppress(OSError):
            sink.shutdown(socket.SHUT_RDWR)
    else:
        with contextlib.suppress(OSError):
            sink.shutdown(socket.SHUT_WR)


def bridge(left: socket.socket, right: socket.socket) -> None:
    """Pump both directions, then close both sockets."""
    back = threading.Thread(target=pump, args=(right, left), daemon=True)
    back.start()
    pump(left, right)
    back.join()
    left.close()
    right.close()


def serve(listener: socket.socket, connect: Connect) -> None:
    """Bridge each accepted connection to a fresh upstream, until the listener closes."""
    while True:
        try:
            client, _ = listener.accept()
        except OSError:
            return
        try:
            upstream = connect()
        except OSError:
            client.close()
        else:
            threading.Thread(target=bridge, args=(client, upstream), daemon=True).start()


@contextlib.contextmanager
def serving(listener: socket.socket, connect: Connect) -> Generator[None]:
    """Serve in the background for the length of the block, then close the listener."""
    threading.Thread(target=serve, args=(listener, connect), daemon=True).start()
    try:
        yield
    finally:
        with contextlib.suppress(OSError):
            listener.shutdown(socket.SHUT_RDWR)
        listener.close()


def unix_connect(path: str) -> socket.socket:
    """
    Returns:
        A socket connected to the unix socket at ``path``.

    Raises:
        OSError: Nothing listens there.
    """
    link = socket.socket(socket.AF_UNIX)
    try:
        link.connect(path)
    except OSError:
        link.close()
        raise
    return link


def tcp_connect(host: str, port: int) -> socket.socket:
    """
    Returns:
        A connection that closes after ``SILENCE_TIMEOUT_SECONDS`` without data.
    """
    link = socket.create_connection((host, port), timeout=CONNECT_TIMEOUT_SECONDS)
    link.settimeout(SILENCE_TIMEOUT_SECONDS)
    return link


def unix_listener(path: Path) -> socket.socket:
    """
    Returns:
        A listening unix socket that only this user can open.
    """
    listener = socket.socket(socket.AF_UNIX)
    listener.bind(str(path))
    path.chmod(OWNER_ONLY)
    listener.listen(BACKLOG)
    return listener


def main(argv: list[str]) -> int:
    """
    Returns:
        The exit code of the command, which ran with the gateway on loopback.
    """
    if len(argv) < MIN_ARGUMENTS or not argv[1].isdecimal() or int(argv[1]) > LAST_PORT:
        sys.stderr.write(f"{__doc__}\n")
        return EXIT_USAGE
    path, port, *command = argv
    listener = socket.create_server(("127.0.0.1", int(port)))
    with serving(listener, lambda: unix_connect(path)):
        sys.stdout.flush()
        return subprocess.run(command, check=False).returncode


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
