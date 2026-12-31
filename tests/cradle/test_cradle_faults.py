"""Tests for who gets the blame when a model call ends badly."""

from __future__ import annotations

import http.client
import json
import signal
import socket
import sys
import threading
import time
from typing import TYPE_CHECKING

import pytest

from scripts.cradle.proxy import GatewayLog, Upstream, serving
from scripts.cradle.reply import Reply
from scripts.cradle.tree import STOP_CHECK_SECONDS, Limit, held_interrupt, launch
from scripts.oneshot_cases.sandbox import run_tool
from tests.cradle.cradle_helpers import STREAM, serve_gateway, wait_until
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from collections.abc import Generator
    from pathlib import Path

BODY = json.dumps({"model": "claude-x", "max_tokens": 100, "messages": []}).encode()
#: How long a command runs when nothing stops it.
COMMAND_SECONDS = 30
#: The gateway sends the start of a reply and then closes the link.
CUT = b"HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\n\r\n" + STREAM[:200]
#: The same, but the gateway said how much would come.
SHORT = b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\nfff\r\n" + STREAM[:200]
ERROR = (
    b"HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\n\r\n"
    b'event: error\ndata: {"type": "error", "error": {"type": "overloaded_error"}}\n\n'
)


def raw_call(target: bytes = b"/v1/messages", extra: bytes = b"", body: bytes = BODY) -> bytes:
    head = b"POST %b HTTP/1.1\r\n%bContent-Length: %d\r\n\r\n"
    return head % (target, extra, len(body)) + body


def ask(path: Path, raw: bytes) -> bytes:
    """Send one call.

    Returns:
        All that came back.
    """
    with socket.socket(socket.AF_UNIX) as link, link.makefile("rb") as answer:
        link.settimeout(10)
        link.connect(str(path))
        link.sendall(raw)
        return answer.read()


def answer_all(server: socket.socket, reply: bytes, calls: int) -> None:
    for _ in range(calls):
        link = server.accept()[0]
        with link, link.makefile("rb") as call:
            call.readline()
            call.read(int(http.client.parse_headers(call)["Content-Length"]))
            link.sendall(reply)


def end(log: GatewayLog, status: int, *, tokens: int | None = 1) -> None:
    row, reply = log.admit("claude-x", 10.0), Reply()
    reply.tokens["output_tokens"] = tokens
    log.finish(row or {}, status, reply)


@pytest.mark.parametrize(("failed", "starved"), [(0, False), (1, False), (3, False), (4, True)])
def test_a_few_failed_calls_do_not_excuse_a_run_that_used_all_its_calls(
    failed: int, *, starved: bool
) -> None:
    log = GatewayLog(40)
    for index in range(40):
        end(log, 529 if index < failed else 200)
    expect_equal((log.admit("claude-x"), log.starved()), (None, starved))


@pytest.mark.parametrize(("failed", "starved"), [(1, False), (20, True)])
def test_a_few_lost_tokens_do_not_excuse_a_run_that_used_all_its_tokens(
    failed: int, *, starved: bool
) -> None:
    log = GatewayLog(400, max_units=400)
    for _ in range(failed):
        end(log, 200, tokens=None)
    while row := log.admit("claude-x", 10.0):
        reply = Reply()
        reply.tokens["output_tokens"] = 2
        log.finish(row, 200, reply)
    expect_equal(log.starved(), starved)


@pytest.mark.parametrize(
    ("status", "starved"), [(401, True), (429, True), (400, False), (413, False)]
)
def test_a_refusal_for_a_reason_of_the_gateway_counts(status: int, *, starved: bool) -> None:
    log = GatewayLog(9)
    for _ in range(9):
        end(log, status, tokens=None)
    expect_equal((log.admit("claude-x"), log.starved()), (None, starved))


def test_a_run_with_calls_left_is_not_starved() -> None:
    log = GatewayLog(9)
    for _ in range(8):
        end(log, 529)
    expect(not log.starved(), "the run had a call left")


def test_only_the_limit_that_ended_the_run_counts() -> None:
    log = GatewayLog(40, max_units=60)
    end(log, 200, tokens=None)
    for _ in range(39):
        end(log, 200, tokens=0)
    expect_equal((log.admit("claude-x"), log.units), (None, 10.0))
    expect(not log.starved(), "one lost call of forty excuses the run")


@pytest.mark.parametrize("reply", [CUT, SHORT, ERROR, b""])
def test_a_gateway_that_breaks_off_gets_the_blame(tmp_path: Path, reply: bytes) -> None:
    log = GatewayLog(3)
    with socket.create_server(("127.0.0.1", 0)) as rude:
        threading.Thread(target=answer_all, args=(rude, reply, 3), daemon=True).start()
        upstream = Upstream("127.0.0.1", rude.getsockname()[1], "", "key")
        with serving(tmp_path / "s", upstream, log):
            for _ in range(4):
                ask(tmp_path / "s", raw_call())
    expect_equal((len(log.requests), log.starved()), (3, True))


def call_and_hang_up(path: Path, log: GatewayLog) -> None:
    before = log.units
    with socket.socket(socket.AF_UNIX) as link:
        link.connect(str(path))
        link.sendall(raw_call())
    wait_until(lambda: log.units > before)


def test_a_caller_that_hangs_up_gets_the_blame(tmp_path: Path) -> None:
    log, path = GatewayLog(2), tmp_path / "s"
    with (
        serve_gateway(pause=0.3) as slow,
        serving(path, Upstream("127.0.0.1", slow.port, "", "key"), log),
    ):
        call_and_hang_up(path, log)
        call_and_hang_up(path, log)
        expect(b" 403 " in ask(path, raw_call()), "a third call passed")
    expect_equal((len(log.requests), log.exhausted, log.starved()), (2, True, False))


TARGET, HEADER, LENGTH = "only message calls", "a header", "the body"


@pytest.mark.parametrize(
    ("raw", "reason"),
    [
        (raw_call(b"/v1/messages?\x01"), TARGET),
        (raw_call(b"/v1/messages?\x7f"), TARGET),
        (raw_call(b"/v1/messages?\xe9"), TARGET),
        (raw_call(extra=b"Anthropic-Beta: a\xe9\r\n"), HEADER),
        (raw_call(extra=b"Anthropic-Beta: a\r\n b\r\n"), HEADER),
        (raw_call(extra=b"X-App: \x01\r\n"), HEADER),
        (b"POST /v1/messages HTTP/1.1\r\nContent-Length: " + b"9" * 5000 + b"\r\n\r\n", LENGTH),
    ],
)
def test_a_call_that_cannot_be_sent_is_refused(tmp_path: Path, raw: bytes, reason: str) -> None:
    log = GatewayLog(9)
    with serve_gateway() as gateway:
        with serving(tmp_path / "s", Upstream("127.0.0.1", gateway.port, "", "key"), log):
            expect(b" 403 " in ask(tmp_path / "s", raw), "the proxy did not refuse")
        expect_equal((gateway.seen, log.requests), ([], []))
    expect_equal([row["reason"].startswith(reason) for row in log.refused], [True])


@pytest.mark.parametrize("longest", [None, "10", 10**400])
def test_a_token_count_needs_no_reply_limit(tmp_path: Path, longest: str | int | None) -> None:
    log = GatewayLog(9)
    body = json.dumps({"model": "claude-x", "messages": [], "max_tokens": longest}).encode()
    call = raw_call(b"/v1/messages/count_tokens", body=body)
    with (
        serve_gateway() as gateway,
        serving(tmp_path / "s", Upstream("127.0.0.1", gateway.port, "", "key"), log),
    ):
        expect(b" 200 " in ask(tmp_path / "s", call), "the count failed")
    expect_equal((log.requests, log.counts), ([], 1))


@pytest.mark.parametrize("before", [True, False], ids=["before-the-start", "while-it-runs"])
def test_a_stopped_command_keeps_its_output(tmp_path: Path, *, before: bool) -> None:
    stop, limit = threading.Event(), 20

    def press() -> None:
        wait_until((tmp_path / "ready").exists)
        stop.set()

    person = threading.Thread(target=press)
    if before:
        stop.set()
    else:
        person.start()
    argv = ["sh", "-c", "echo paid; : >ready; exec sleep 30"]
    done = launch(argv, "", tmp_path, Limit(limit, stop))
    expect_equal((done.code, done.fault), (None, "Ctrl+C stopped the run"))
    expect(before or done.stream == b"paid\n", f"the output is {done.stream!r}")
    expect(done.wall_seconds < limit, "the command ran on")


@pytest.fixture
def plain_ctrl_c() -> Generator[None]:
    """Give Ctrl+C its usual meaning, whatever started pytest."""
    old = signal.signal(signal.SIGINT, signal.default_int_handler)
    yield
    signal.signal(signal.SIGINT, old)


@pytest.mark.usefixtures("plain_ctrl_c")
def test_a_second_ctrl_c_kills_the_command_at_once(tmp_path: Path) -> None:
    main = threading.main_thread().ident or 0

    def press_twice() -> None:
        wait_until((tmp_path / "ready").exists)
        time.sleep(STOP_CHECK_SECONDS)
        signal.pthread_kill(main, signal.SIGINT)
        wait_until(stop.is_set)
        signal.pthread_kill(main, signal.SIGINT)

    started = time.monotonic()
    argv = ["sh", "-c", f": >ready; sleep {COMMAND_SECONDS} & wait"]
    with held_interrupt() as stop:
        person = threading.Thread(target=press_twice)
        person.start()
        # The flag is not the limit's, so only the interrupt can end the wait.
        with pytest.raises(KeyboardInterrupt):
            launch(argv, "", tmp_path, Limit(COMMAND_SECONDS))
    person.join()
    expect(time.monotonic() - started < COMMAND_SECONDS / 2, "the command ran on")


def test_a_stop_before_the_start_runs_nothing(tmp_path: Path) -> None:
    stop = threading.Event()
    stop.set()
    # There is no such program, so a start raises.
    done = launch([str(tmp_path / "none")], "", tmp_path, Limit(COMMAND_SECONDS, stop))
    expect_equal(done.stream, b"")


def test_a_run_that_ignores_ctrl_c_goes_on() -> None:
    old = signal.signal(signal.SIGINT, signal.SIG_IGN)
    try:
        with held_interrupt() as stop:
            signal.raise_signal(signal.SIGINT)
            expect(not stop.is_set(), "the press counts")
    finally:
        signal.signal(signal.SIGINT, old)


@pytest.mark.usefixtures("plain_ctrl_c")
def test_only_the_second_ctrl_c_interrupts() -> None:
    old = signal.getsignal(signal.SIGINT)
    with held_interrupt() as stop:
        expect(not stop.is_set(), "nobody pressed yet")
        signal.raise_signal(signal.SIGINT)
        expect(stop.is_set(), "the first press is lost")
        with pytest.raises(KeyboardInterrupt):
            signal.raise_signal(signal.SIGINT)
    expect_equal(signal.getsignal(signal.SIGINT), old)


def test_a_command_has_its_own_session(tmp_path: Path) -> None:
    code = "import os; print(os.getsid(0) == os.getpid())"
    expect_equal(launch([sys.executable, "-c", code], "", tmp_path, Limit(20)).stream, b"True\n")
    expect_equal(run_tool([sys.executable, "-c", code], tmp_path), "True\n")
