"""The in-jail launcher of a run, and the byte bridge that the host relay shares with it.

Standard library only, with no import from this package. The harness copies this file into
the relay folder, which the run jail mounts read-only, and starts it as
`python -I launcher.py --socket S --port P --idle N -- <command>`. The jail has its own
network namespace, so the launcher is the only way to the provider. It listens on
`127.0.0.1:P` inside the jail, carries each connection to the Unix socket `S`, starts the
command as a child with stdin, stdout, and stderr passed through, and exits with the exit
code of the child. The host relay (`wv_relay.py`) holds the other end of the socket.

Every socket operation has a timeout, a read or write buffer holds `CHUNK` bytes, and at
most `MAX_CONNECTIONS` connections run at once.
"""

from __future__ import annotations

import select
import selectors
import signal
import socket
import subprocess
import sys
import threading
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable

    from _typeshed import FileDescriptorLike

CHUNK = 65536
CONNECT_TIMEOUT = 5.0
ACCEPT_POLL = 0.5
MAX_CONNECTIONS = 32
LOOPBACK = "127.0.0.1"
EXIT_NOT_STARTED = 127
EXIT_USAGE = 64
EXIT_NO_LISTENER = 70
SIGNAL_BASE = 128


def send_all(sock: socket.socket, data: bytes, idle_s: float) -> None:
    """Write all of `data` to a non-blocking socket, or raise `TimeoutError` after `idle_s`.

    Raises:
        TimeoutError: When no byte moves for `idle_s` seconds.
    """
    view = memoryview(data)
    while view:
        try:
            sent = sock.send(view)
        except BlockingIOError:
            if not select.select([], [sock], [], idle_s)[1]:
                raise TimeoutError from None
            continue
        view = view[sent:]


def bridge(left: socket.socket, right: socket.socket, idle_s: float) -> None:
    """Copy bytes both ways between two sockets, then close both.

    A side that ends its input gets a write shutdown on the other side. The copy ends when
    both sides ended, when an operation fails, or when no byte moves for `idle_s` seconds.
    """
    peers = {left: right, right: left}
    reading = set(peers)
    selector = selectors.DefaultSelector()
    try:
        _copy_until_done(selector, peers, reading, idle_s)
    except OSError:
        return
    finally:
        selector.close()
        left.close()
        right.close()


def _copy_until_done(
    selector: selectors.BaseSelector,
    peers: dict[socket.socket, socket.socket],
    reading: set[socket.socket],
    idle_s: float,
) -> None:
    """Register both sockets, then move chunks until both ended or `idle_s` passes in silence."""
    for sock in peers:
        sock.settimeout(0.0)  # a zero timeout is the non-blocking mode
        selector.register(sock, selectors.EVENT_READ)
    while reading:
        events = selector.select(timeout=idle_s)
        if not events:
            return
        for key, _ in events:
            move_chunk(key.fileobj, peers, reading, selector, idle_s)


def move_chunk(
    source: FileDescriptorLike,
    peers: dict[socket.socket, socket.socket],
    reading: set[socket.socket],
    selector: selectors.BaseSelector,
    idle_s: float,
) -> None:
    """Move one chunk from `source` to its peer, or end the input of `source`."""
    if not isinstance(source, socket.socket) or source not in reading:
        return
    try:
        data = source.recv(CHUNK)
    except BlockingIOError:
        return
    if data:
        send_all(peers[source], data, idle_s)
        return
    selector.unregister(source)
    reading.discard(source)
    try:
        peers[source].shutdown(socket.SHUT_WR)
    except OSError:
        reading.clear()


def _pump(
    conn: socket.socket,
    dial: Callable[[], socket.socket],
    idle_s: float,
    slots: threading.BoundedSemaphore,
) -> None:
    """Dial the far end for one accepted connection and bridge the two."""
    try:
        try:
            peer = dial()
        except OSError:
            conn.close()
            return
        bridge(conn, peer, idle_s)
    finally:
        slots.release()


def accept_loop(
    listener: socket.socket,
    dial: Callable[[], socket.socket],
    idle_s: float,
    stop: threading.Event,
) -> None:
    """Accept connections on `listener` until `stop` is set, and bridge each one to `dial()`.

    A connection over the `MAX_CONNECTIONS` limit is closed at once.
    """
    slots = threading.BoundedSemaphore(MAX_CONNECTIONS)
    listener.settimeout(ACCEPT_POLL)
    while not stop.is_set():
        try:
            conn, _ = listener.accept()
        except TimeoutError:
            continue
        except OSError:
            return
        if not slots.acquire(blocking=False):
            conn.close()
            continue
        threading.Thread(target=_pump, args=(conn, dial, idle_s, slots), daemon=True).start()


def dial_unix(path: str) -> Callable[[], socket.socket]:
    def dial() -> socket.socket:
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(CONNECT_TIMEOUT)
        try:
            sock.connect(path)
        except OSError:
            sock.close()
            raise
        return sock

    return dial


def _split(argv: list[str]) -> tuple[list[str], list[str]]:
    """Split `argv` at the first `--`. The second list is the command to run.

    Returns:
        The words before `--`, and the words after it. The second list is empty when `--` is missing.
    """
    if "--" not in argv:
        return argv, []
    index = argv.index("--")
    return argv[:index], argv[index + 1 :]


def _options(words: list[str]) -> tuple[str, int, float] | None:
    """Read `--socket S --port P --idle N`. Return None when a word is missing or bad.

    Returns:
        The socket path, the port, and the idle seconds. None when a word is missing or bad.
    """
    values = dict(zip(words[::2], words[1::2], strict=False))
    try:
        return values["--socket"], int(values["--port"]), float(values["--idle"])
    except (KeyError, ValueError):
        return None


def main(argv: list[str] | None = None) -> int:
    """Start the relay listener, run the command, and return its exit code.

    Returns:
        The exit code of the command, `128 + n` for signal `n`, 127 when the command cannot
        start, 64 for a bad call, and 70 when the loopback port cannot be bound.
    """
    words, command = _split(argv if argv is not None else sys.argv[1:])
    options = _options(words)
    if options is None or not command:
        print("usage: launcher.py --socket S --port P --idle N -- COMMAND...", file=sys.stderr)
        return EXIT_USAGE
    path, port, idle_s = options
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind((LOOPBACK, port))
        listener.listen(MAX_CONNECTIONS)
    except OSError as exc:
        print(f"error: cannot listen on {LOOPBACK}:{port}: {exc}", file=sys.stderr)
        listener.close()
        return EXIT_NO_LISTENER
    stop = threading.Event()
    args = (listener, dial_unix(path), idle_s, stop)
    threading.Thread(target=accept_loop, args=args, daemon=True).start()
    try:
        child = subprocess.Popen(command)
    except OSError as exc:
        print(f"error: cannot start {command[0]}: {exc}", file=sys.stderr)
        stop.set()
        listener.close()
        return EXIT_NOT_STARTED
    numbers = (signal.SIGTERM, signal.SIGINT)
    previous = [signal.signal(number, lambda _n, _f: child.terminate()) for number in numbers]
    try:
        code = child.wait()
    finally:
        for number, handler in zip(numbers, previous, strict=True):
            signal.signal(number, handler)
        stop.set()
        listener.close()
    return code if code >= 0 else SIGNAL_BASE - code


if __name__ == "__main__":
    sys.exit(main())
