"""Carry the model gateway into a sandbox that has no network.

The solver sandbox drops every network interface, so a solver cannot fetch the
merged fix. Its one way out is a unix socket. ``serve-out`` runs on the host and
connects that socket to the gateway. ``run-in`` runs inside the sandbox, offers
the same gateway on loopback, and starts the command.

Standard library only: the sandbox mounts this one file.

Usage:
    python _oneshot_relay.py serve-out SOCKET HOST PORT
    python _oneshot_relay.py run-in SOCKET PORT -- COMMAND [ARG ...]

Exit codes: ``run-in`` returns the command's own code. 2 means bad arguments.
"""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import threading
from collections.abc import Callable

CHUNK = 65536
CONNECT_TIMEOUT_SECONDS = 10.0
EXIT_USAGE = 2
Connect = Callable[[], socket.socket]


def pump(source: socket.socket, sink: socket.socket) -> None:
    """Copy bytes one way until the source closes, then half-close the sink."""
    try:
        while data := source.recv(CHUNK):
            sink.sendall(data)
    except OSError:
        pass
    try:
        sink.shutdown(socket.SHUT_WR)
    except OSError:
        pass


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
            continue
        threading.Thread(target=bridge, args=(client, upstream), daemon=True).start()


def unix_connect(path: str) -> socket.socket:
    link = socket.socket(socket.AF_UNIX)
    try:
        link.connect(path)
    except OSError:
        link.close()
        raise
    return link


def tcp_connect(host: str, port: int) -> socket.socket:
    """Connect with a deadline, then block: a model reply can be silent for minutes."""
    link = socket.create_connection((host, port), timeout=CONNECT_TIMEOUT_SECONDS)
    link.settimeout(None)
    return link


def unix_listener(path: str) -> socket.socket:
    """A listening unix socket that only this user can open."""
    listener = socket.socket(socket.AF_UNIX)
    listener.bind(path)
    os.chmod(path, 0o600)
    listener.listen(64)
    return listener


def run_in(path: str, port: int, command: list[str]) -> int:
    """Offer the socket on loopback ``port`` while ``command`` runs."""
    listener = socket.create_server(("127.0.0.1", port))
    threading.Thread(target=serve, args=(listener, lambda: unix_connect(path)), daemon=True).start()
    try:
        return subprocess.run(command, check=False).returncode
    finally:
        listener.close()


def main(argv: list[str]) -> int:
    if len(argv) == 4 and argv[0] == "serve-out" and argv[3].isdigit():
        host, port = argv[2], int(argv[3])
        serve(unix_listener(argv[1]), lambda: tcp_connect(host, port))
        return 0
    if len(argv) >= 5 and argv[0] == "run-in" and argv[2].isdigit() and argv[3] == "--":
        return run_in(argv[1], int(argv[2]), argv[4:])
    print(__doc__, file=sys.stderr)
    return EXIT_USAGE


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
