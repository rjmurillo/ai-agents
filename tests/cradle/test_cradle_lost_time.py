"""The time that the gateway lost decides whether a run at its time limit gets a grade."""

from __future__ import annotations

import socket
from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest

from scripts.cradle.lost_time import LostTime
from scripts.cradle.proxy import GatewayLog, Upstream, serving
from scripts.cradle.reply import Reply
from tests.cradle.cradle_helpers import wait_until
from tests.cradle.test_cradle_faults import raw_call
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from pathlib import Path

#: One event: the second, what happened, and the number of the call.
Event = tuple[float, str, int]


@pytest.fixture(name="clock")
def _clock(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    clock = [0.0]
    # Only this module gets the fake clock. The waits of the tests keep the real one.
    fake = SimpleNamespace(monotonic=lambda: clock[0])
    monkeypatch.setattr("scripts.cradle.lost_time.time", fake)
    return clock


def play(held: LostTime, clock: list[float], event: Event) -> None:
    second, what, call = event
    clock[:] = [second]
    if what == "stop":
        held.stop()
    elif what in {"good", "bad"}:
        held.end(call, failed=what == "bad")
    else:
        {"start": held.start, "hear": held.hear}[what](call)


@pytest.mark.parametrize(
    ("events", "lost"),
    [
        ([], 0),
        # A slow call that works.
        ([(0, "start", 0), (900, "good", 0)], 0),
        # Calls that fail side by side.
        ([(0, "start", 0), (0, "start", 1), (10, "bad", 0), (10, "bad", 1), (10, "start", 2)], 10),
        # A short failure inside a long one.
        (
            [
                *((0, "start", 0), (889, "start", 1), (890, "bad", 1)),
                *((900, "bad", 0), (900, "start", 2), (901, "good", 2)),
            ],
            900,
        ),
        # Two short failures inside a long one.
        (
            [
                *((0, "start", 0), (10, "start", 1), (20, "bad", 1)),
                *((50, "start", 2), (60, "bad", 2), (100, "bad", 0)),
            ],
            100,
        ),
        # The pause before the client calls again.
        ([(0, "start", 0), (1, "bad", 0), (38, "start", 1), (40, "good", 1)], 38),
        # A long pause is the worker's own work.
        ([(0, "start", 0), (1, "bad", 0), (900, "start", 1), (901, "good", 1)], 121),
        # The gateway is silent until the run stops.
        ([(2760, "start", 0), (3600, "stop", 0)], 840),
        # A reply that still came in at the stop, and one that broke off long before.
        ([(0, "start", 0), (995, "hear", 0), (1000, "stop", 0)], 5),
        ([(0, "start", 0), (100, "hear", 0), (1000, "stop", 0)], 900),
        # What fails after the stop loses no time of the run.
        ([(990, "start", 0), (1000, "stop", 0), (1004, "bad", 0)], 10),
        # What comes after the stop does not hide the silence before it.
        ([(400, "start", 0), (1000, "stop", 0), (1001, "hear", 0)], 600),
        ([(400, "start", 0), (1000, "stop", 0), (1001, "good", 0)], 600),
    ],
)
def test_lost_time(clock: list[float], events: list[Event], lost: float) -> None:
    held = LostTime()
    for event in events:
        play(held, clock, event)
    expect_equal(held.seconds(), float(lost))


def read_to(caller: socket.socket, part: bytes) -> None:
    """Read until ``part`` came through. The proxy sends headers before it reads the body."""
    got = b""
    while not got.endswith(part[-len(b"\r\n\r\n") :]):
        more = caller.recv(65536)
        expect(more, f"only {got!r} came through")
        got += more


@pytest.mark.parametrize(("seconds", "stalled"), [(0.0, False), (100.0, True), (101.0, False)])
def test_a_tenth_of_the_run_is_the_limit(
    clock: list[float], seconds: float, *, stalled: bool
) -> None:
    log = GatewayLog(9)
    row = log.admit("claude-x") or {}
    clock[0] = 10.0
    log.finish(row, 502, Reply())
    expect_equal(log.stalled(seconds), stalled)


def gateway() -> tuple[socket.socket, Upstream]:
    server = socket.create_server(("127.0.0.1", 0))
    server.settimeout(10)
    return server, Upstream("127.0.0.1", server.getsockname()[1], "", "a-token")


@pytest.mark.parametrize(
    ("parts", "lost"),
    [((), 50.0), ((b"HTTP/1.1 200 OK\r\n\r\n",), 40.0), ((b"HTTP/1.1 200 OK\r\n\r\n", b"{"), 30.0)],
)
def test_the_silence_before_the_stop_is_lost(
    tmp_path: Path, clock: list[float], parts: tuple[bytes, ...], lost: float
) -> None:
    server, upstream = gateway()
    log = GatewayLog(9)
    with (
        server,
        serving(tmp_path / "s", upstream, log),
        socket.socket(socket.AF_UNIX) as caller,
    ):
        caller.connect(str(tmp_path / "s"))
        caller.settimeout(10)
        caller.sendall(raw_call())
        link = server.accept()[0]
        for part in parts:
            clock[0] += 10
            link.sendall(part)
            read_to(caller, part)
        clock[0] = 50.0
        log.close(settle=0.01)
        clock[0] = 90.0
        link.close()
    expect_equal([log.stalled(lost * 10), log.stalled(lost * 10 + 1)], [True, False])


HEAD = b"HTTP/1.1 200 OK\r\n\r\n"


@pytest.mark.parametrize("first", [b"", HEAD, HEAD + b"{"])
@pytest.mark.parametrize(
    "case",
    [
        ("close", 60.0, True),
        # The relay in the sandbox closes only its sending side.
        ("shutdown", 60.0, True),
        # A quick hang-up is the caller's own choice.
        ("close", 59.0, False),
        ("shutdown", 59.0, False),
        ("stay", 60.0, False),
    ],
)
def test_a_caller_that_gave_up_waiting_lost_its_call(
    tmp_path: Path, clock: list[float], first: bytes, case: tuple[str, float, bool]
) -> None:
    server, upstream = gateway()
    leave, waited, lost = case
    log = GatewayLog(1)
    whole = HEAD + b'{"usage": {"output_tokens": 1}}'
    with (
        server,
        serving(tmp_path / "s", upstream, log),
        socket.socket(socket.AF_UNIX) as caller,
    ):
        caller.connect(str(tmp_path / "s"))
        caller.settimeout(10)
        caller.sendall(raw_call())
        link = server.accept()[0]
        link.recv(65536)
        if first:
            link.sendall(first)
            read_to(caller, first)
        clock[0] = waited
        if leave == "close":
            caller.close()
        elif leave == "shutdown":
            caller.shutdown(socket.SHUT_WR)
        link.sendall(whole[len(first) :])
        link.close()
        wait_until(lambda: log.requests[0]["http_status"])
    log.exhausted = True
    expect_equal((log.stalled(waited * 10), log.starved()), (lost, lost))


def test_the_caller_hears_when_to_call_again(tmp_path: Path) -> None:
    server, upstream = gateway()
    log = GatewayLog(9)
    with (
        server,
        serving(tmp_path / "s", upstream, log),
        socket.socket(socket.AF_UNIX) as caller,
        caller.makefile("rb") as answer,
    ):
        caller.connect(str(tmp_path / "s"))
        caller.settimeout(10)
        caller.sendall(raw_call(extra=b"Content-Type: application/json; charset=utf-7\r\n"))
        link = server.accept()[0]
        sent = link.recv(65536).decode()
        link.sendall(b"HTTP/1.1 429 Slow\r\nRetry-After: 7\r\n X-Fold: 1\r\nX-Other: 1\r\n\r\n{}")
        link.close()
        seen = answer.read().decode()
    expect("\r\nRetry-After: 7 X-Fold: 1\r\n" in seen and "X-Other" not in seen, seen)
    expect("utf-7" not in sent and "Content-Type: application/json\r\n" in sent, sent)
