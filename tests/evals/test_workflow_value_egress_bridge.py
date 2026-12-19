# taste-lint: ignore file-size, one test module per module under test, here the byte bridge and the in-jail launcher.
"""Tests for the byte bridge and the in-jail launcher of the egress relay (ADR-132 rule 4.1).

These tests run everywhere with socket pairs and loopback sockets. They start no jail.
`test_workflow_value_egress_relay.py` holds the plan, the host relay, and the real jail test.
"""

from __future__ import annotations

import os
import select
import selectors
import signal
import socket
import sys
import threading
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest

from evals.workflow_value import wv_relay_launcher
from evals.workflow_value.forge import proc
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from collections.abc import Callable

LIMIT = 60
TIMEOUT = 5.0


def _pair() -> tuple[socket.socket, socket.socket]:
    return socket.socketpair()


# Tests of the byte bridge


def test_the_bridge_copies_both_ways_and_closes_both_ends() -> None:
    (a_near, a_far), (b_near, b_far) = _pair(), _pair()
    worker = threading.Thread(target=wv_relay_launcher.bridge, args=(a_far, b_near, TIMEOUT))
    worker.start()
    a_near.sendall(b"request")
    verify_equal(b_far.recv(64), b"request")
    b_far.sendall(b"response")
    verify_equal(a_near.recv(64), b"response")
    b_far.close()
    a_near.settimeout(TIMEOUT)
    verify_equal(a_near.recv(64), b"")
    a_near.close()
    worker.join(TIMEOUT)
    verify(not worker.is_alive(), "the bridge did not end after both sides ended")


def test_the_bridge_ends_and_closes_both_ends_when_no_byte_moves() -> None:
    (a_near, a_far), (b_near, b_far) = _pair(), _pair()
    worker = threading.Thread(target=wv_relay_launcher.bridge, args=(a_far, b_near, 0.2))
    worker.start()
    worker.join(TIMEOUT)
    verify(not worker.is_alive(), "an idle bridge did not end")
    a_near.settimeout(TIMEOUT)
    b_far.settimeout(TIMEOUT)
    verify_equal((a_near.recv(8), b_far.recv(8)), (b"", b""))
    a_near.close()
    b_far.close()


def test_the_bridge_carries_more_than_one_chunk() -> None:
    (a_near, a_far), (b_near, b_far) = _pair(), _pair()
    worker = threading.Thread(target=wv_relay_launcher.bridge, args=(a_far, b_near, TIMEOUT))
    worker.start()
    payload = os.urandom(wv_relay_launcher.CHUNK * 5 + 17)

    def send() -> None:
        a_near.sendall(payload)
        a_near.shutdown(socket.SHUT_WR)

    sender = threading.Thread(target=send)
    sender.start()
    got = bytearray()
    b_far.settimeout(TIMEOUT)
    while chunk := b_far.recv(wv_relay_launcher.CHUNK):
        got += chunk
    verify(bytes(got) == payload, "the payload changed on the way")
    b_far.close()
    sender.join(TIMEOUT)
    worker.join(TIMEOUT)
    a_near.close()


def test_send_all_raises_a_timeout_when_the_peer_never_reads() -> None:
    near, far = _pair()
    near.settimeout(0.0)
    try:
        with pytest.raises(TimeoutError):
            wv_relay_launcher.send_all(near, b"x" * (64 * 1024 * 1024), 0.2)
    finally:
        near.close()
        far.close()


def test_the_bridge_closes_both_ends_when_a_socket_is_already_closed() -> None:
    dead, dead_far = _pair()
    live, live_far = _pair()
    dead.close()
    wv_relay_launcher.bridge(dead, live, TIMEOUT)
    live_far.settimeout(TIMEOUT)
    verify_equal(live_far.recv(8), b"")
    dead_far.close()
    live_far.close()


def test_move_ignores_a_source_that_is_not_a_reading_socket_and_an_empty_read() -> None:
    near, far = _pair()
    other, other_far = _pair()
    near.settimeout(0.0)
    selector = selectors.DefaultSelector()
    peers = {near: other, other: near}
    reading = {near, other}
    move = wv_relay_launcher.move_chunk
    move(-1, peers, reading, selector, 0.2)
    move(far, peers, reading, selector, 0.2)
    move(near, peers, reading, selector, 0.2)
    verify_equal(reading, {near, other})
    selector.close()
    for sock in (near, far, other, other_far):
        sock.close()


def test_move_ends_the_input_and_survives_a_peer_that_cannot_shut_down() -> None:
    near, far = _pair()
    other, other_far = _pair()
    selector = selectors.DefaultSelector()
    selector.register(near, selectors.EVENT_READ)
    peers = {near: other, other: near}
    reading = {near, other}
    far.close()
    other.close()
    wv_relay_launcher.move_chunk(near, peers, reading, selector, 0.2)
    verify_equal(reading, set())
    selector.close()
    near.close()
    other_far.close()


def test_the_connection_limit_closes_the_extra_connection(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(wv_relay_launcher, "MAX_CONNECTIONS", 1)
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(4)
    stop = threading.Event()
    held: list[socket.socket] = []

    def dial() -> socket.socket:
        near, far = _pair()
        held.append(far)
        return near

    worker = threading.Thread(
        target=wv_relay_launcher.accept_loop, args=(listener, dial, TIMEOUT, stop), daemon=True
    )
    worker.start()
    port = listener.getsockname()[1]
    first = socket.create_connection(("127.0.0.1", port), timeout=TIMEOUT)
    first.sendall(b"a")
    held_far = _wait_for(held)
    held_far.settimeout(TIMEOUT)
    verify_equal(held_far.recv(8), b"a")
    second = socket.create_connection(("127.0.0.1", port), timeout=TIMEOUT)
    second.settimeout(TIMEOUT)
    verify_equal(second.recv(8), b"")
    stop.set()
    for sock in (first, second, listener, held_far):
        sock.close()
    worker.join(TIMEOUT)


def _wait_for(items: list[socket.socket]) -> socket.socket:
    for _ in range(100):
        if items:
            return items[0]
        threading.Event().wait(0.05)
    pytest.fail("the dial was never called")


def test_the_launcher_dials_a_unix_socket_and_reports_a_missing_one(tmp_path: Path) -> None:
    dial = wv_relay_launcher.dial_unix
    with pytest.raises(OSError, match="No such file"):
        dial(str(tmp_path / "missing.sock"))()
    path = tmp_path / "s.sock"
    server = socket.socket(socket.AF_UNIX)
    server.bind(str(path))
    server.listen(1)
    try:
        client = dial(str(path))()
        client.close()
    finally:
        server.close()


def test_the_launcher_file_runs_as_a_script_and_passes_the_exit_code(tmp_path: Path) -> None:
    launcher = Path(wv_relay_launcher.__file__)
    free = socket.socket()
    free.bind(("127.0.0.1", 0))
    port = free.getsockname()[1]
    free.close()
    argv = [sys.executable, "-I", str(launcher), "--socket", str(tmp_path / "x")]
    argv += ["--port", str(port), "--idle", "5", "--", sys.executable, "-c", "raise SystemExit(5)"]
    done = proc.run(argv, tmp_path, {"PATH": os.environ["PATH"]}, limit=LIMIT)
    verify_equal(done.returncode, 5)
    bad = proc.run([sys.executable, "-I", str(launcher)], tmp_path, {}, limit=LIMIT)
    verify_equal(bad.returncode, wv_relay_launcher.EXIT_USAGE)


def test_the_launcher_returns_128_plus_the_signal_of_a_killed_child(tmp_path: Path) -> None:
    script = "import os, signal; os.kill(os.getpid(), signal.SIGTERM)"
    argv = ["--socket", str(tmp_path / "s"), "--port", "0", "--idle", "5", "--"]
    code = wv_relay_launcher.main([*argv, sys.executable, "-c", script])
    verify_equal(code, 128 + 15)


def test_the_launcher_restores_the_signal_handlers_it_replaced(tmp_path: Path) -> None:
    before = (signal.getsignal(signal.SIGINT), signal.getsignal(signal.SIGTERM))
    argv = ["--socket", str(tmp_path / "s"), "--port", "0", "--idle", "5", "--"]
    wv_relay_launcher.main([*argv, sys.executable, "-c", "0"])
    verify_equal((signal.getsignal(signal.SIGINT), signal.getsignal(signal.SIGTERM)), before)


# Tests of the launcher


def test_the_launcher_returns_the_exit_code_of_its_command(tmp_path: Path) -> None:
    sock = tmp_path / "s"
    code = wv_relay_launcher.main(
        [
            "--socket",
            str(sock),
            "--port",
            "0",
            "--idle",
            "5",
            "--",
            sys.executable,
            "-c",
            "raise SystemExit(7)",
        ]
    )
    verify_equal(code, 7)


@pytest.mark.parametrize(
    "argv",
    [
        [],
        ["--socket", "s", "--port", "0", "--idle", "1"],
        ["--socket", "s", "--port", "x", "--idle", "1", "--", "true"],
        ["--port", "0", "--idle", "1", "--", "true"],
    ],
)
def test_the_launcher_refuses_a_bad_call(
    argv: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    verify_equal(wv_relay_launcher.main(argv), wv_relay_launcher.EXIT_USAGE)
    verify("usage:" in capsys.readouterr().err, "no usage line")


def test_the_launcher_reports_a_command_that_cannot_start(
    capsys: pytest.CaptureFixture[str],
) -> None:
    argv = ["--socket", "s", "--port", "0", "--idle", "1", "--", "/nonexistent/wv-command"]
    verify_equal(wv_relay_launcher.main(argv), wv_relay_launcher.EXIT_NOT_STARTED)
    verify("cannot start" in capsys.readouterr().err, "no error line")


def test_the_launcher_reports_a_port_that_is_taken(capsys: pytest.CaptureFixture[str]) -> None:
    holder = socket.socket()
    holder.bind(("127.0.0.1", 0))
    holder.listen(1)
    try:
        port = str(holder.getsockname()[1])
        argv = ["--socket", "s", "--port", port, "--idle", "1", "--", sys.executable, "-c", "0"]
        verify_equal(wv_relay_launcher.main(argv), wv_relay_launcher.EXIT_NO_LISTENER)
    finally:
        holder.close()
    verify("cannot listen" in capsys.readouterr().err, "no error line")


class _BusyOnce:
    """A socket stand-in that is not ready for the first send, then takes every byte."""

    def __init__(self) -> None:
        self.calls = 0
        self.sent = b""

    def send(self, view: memoryview) -> int:
        self.calls += 1
        if self.calls == 1:
            raise BlockingIOError
        self.sent += bytes(view)
        return len(view)


def test_send_all_waits_for_the_socket_and_then_sends_every_byte(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sock = _BusyOnce()
    monkeypatch.setattr(select, "select", lambda _r, w, _x, _t: ([], list(w), []))
    wv_relay_launcher.send_all(cast("socket.socket", sock), b"payload", 1.0)
    verify_equal((sock.calls, sock.sent), (2, b"payload"))


def _counted_dial(dials: list[int]) -> Callable[[], socket.socket]:
    def dial() -> socket.socket:
        dials.append(1)
        return _pair()[0]

    return dial


def _loop_in_thread(listener: socket.socket, dials: list[int], stop: threading.Event) -> bool:
    """Run the accept loop in a thread. Returns True when it ended inside the time limit.

    Returns:
        True when the loop ended inside the time limit.
    """
    args = (listener, _counted_dial(dials), TIMEOUT, stop)
    thread = threading.Thread(target=wv_relay_launcher.accept_loop, args=args, daemon=True)
    thread.start()
    thread.join(TIMEOUT)
    ended = not thread.is_alive()
    stop.set()
    return ended


def test_the_accept_loop_returns_at_once_when_stop_is_already_set() -> None:
    stop = threading.Event()
    stop.set()
    dials: list[int] = []
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
        ended = _loop_in_thread(listener, dials, stop)
        verify_equal(
            (ended, dials, listener.gettimeout()), (True, [], wv_relay_launcher.ACCEPT_POLL)
        )


def test_the_accept_loop_returns_when_the_listener_cannot_accept() -> None:
    # The socket is not bound and not listening, so accept raises OSError and the loop ends.
    dials: list[int] = []
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
        ended = _loop_in_thread(listener, dials, threading.Event())
    verify_equal((ended, dials), (True, []))
