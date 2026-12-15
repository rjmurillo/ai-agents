"""Tests for ``open_url`` in the pinned Grok CLI installer.

Each test replaces ``http.client.HTTPSConnection`` with a scripted fake, so no request
leaves the machine.
"""

from __future__ import annotations

import http.client
import math
from http import HTTPStatus

import pytest

from scripts.ci import install_pinned_grok as installer
from tests.install_pinned_grok_fakes import (
    GOOD_URL,
    expect_at_most,
    expect_equal,
    expect_in,
    expect_not_in,
    install_fake_time,
)
from tests.install_pinned_grok_http_fakes import (
    FakeConnection,
    FakeHttpResponse,
    expect_closed,
    script_connections,
)

HOP_TIMEOUT = 7
RETRY_AFTER_SECONDS = 7
NO_DEADLINE = math.inf
LONG_TIMEOUT = 60
TIME_LEFT = 10.0
ALMOST_NO_TIME_LEFT = 0.2
PASSED_DEADLINE = -1.0


def test_open_url_returns_body_and_final_url_for_200(monkeypatch: pytest.MonkeyPatch) -> None:
    script = script_connections(monkeypatch, FakeHttpResponse(HTTPStatus.OK, body=b"abc"))
    with installer.net.open_url(GOOD_URL, HOP_TIMEOUT, NO_DEADLINE) as response:
        expect_equal(response.read(), b"abc", "body")
        expect_equal(response.geturl(), GOOD_URL, "final url")
    expect_equal(script.connections[0].timeout, HOP_TIMEOUT, "connection timeout")
    expect_equal(script.connections[0].host, "x.ai", "host")
    expect_equal(script.connections[0].port, None, "port")
    expect_closed(script.connections[0], "connection closed after the with block")


def test_open_url_follows_https_redirect(monkeypatch: pytest.MonkeyPatch) -> None:
    script = script_connections(
        monkeypatch,
        FakeHttpResponse(HTTPStatus.FOUND, location="https://cdn.x.ai/blob?sig=1"),
        FakeHttpResponse(HTTPStatus.OK, body=b"abc"),
    )
    with installer.net.open_url(GOOD_URL, HOP_TIMEOUT, NO_DEADLINE) as response:
        expect_equal(response.geturl(), "https://cdn.x.ai/blob?sig=1", "final url")
    expect_equal([c.host for c in script.connections], ["x.ai", "cdn.x.ai"], "hosts")
    expect_in("GET /blob?sig=1", script.connections[1].targets[0], "second request target")
    expect_closed(script.connections[0], "redirecting connection closed")


def test_open_url_refuses_redirect_to_http_without_connecting(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    script = script_connections(
        monkeypatch,
        FakeHttpResponse(HTTPStatus.FOUND, location="http://evil.example/grok"),
        FakeHttpResponse(HTTPStatus.OK, body=b"abc"),
    )
    with pytest.raises(installer.net.InstallerError) as info:
        installer.net.open_url(GOOD_URL, HOP_TIMEOUT, NO_DEADLINE)
    expect_equal(info.value.exit_code, installer.EXIT_EXTERNAL, "exit code")
    expect_equal(len(script.connections), 1, "connections opened")


@pytest.mark.parametrize(
    "reply",
    [
        FakeHttpResponse(HTTPStatus.NOT_FOUND),
        FakeHttpResponse(HTTPStatus.FOUND),
        FakeHttpResponse(HTTPStatus.NO_CONTENT),
    ],
)
def test_open_url_rejects_non_200_without_location(
    monkeypatch: pytest.MonkeyPatch, reply: FakeHttpResponse
) -> None:
    script = script_connections(monkeypatch, reply)
    with pytest.raises(installer.net.InstallerError) as info:
        installer.net.open_url(GOOD_URL, HOP_TIMEOUT, NO_DEADLINE)
    expect_equal(info.value.exit_code, installer.EXIT_EXTERNAL, "exit code")
    expect_equal(type(info.value), installer.net.InstallerError, "not a transient error")
    expect_closed(script.connections[0], "connection closed on failure")


@pytest.mark.parametrize(
    "status",
    [
        HTTPStatus.REQUEST_TIMEOUT,
        HTTPStatus.TOO_MANY_REQUESTS,
        HTTPStatus.INTERNAL_SERVER_ERROR,
        HTTPStatus.SERVICE_UNAVAILABLE,
    ],
)
def test_open_url_marks_retryable_statuses_transient(
    monkeypatch: pytest.MonkeyPatch, status: HTTPStatus
) -> None:
    script = script_connections(monkeypatch, FakeHttpResponse(status))
    with pytest.raises(installer.net.TransientError) as info:
        installer.net.open_url(GOOD_URL, HOP_TIMEOUT, NO_DEADLINE)
    expect_equal(info.value.exit_code, installer.EXIT_EXTERNAL, "exit code")
    expect_closed(script.connections[0], "connection closed on failure")


def test_open_url_reads_integer_retry_after_for_503(monkeypatch: pytest.MonkeyPatch) -> None:
    reply = FakeHttpResponse(HTTPStatus.SERVICE_UNAVAILABLE, retry_after=str(RETRY_AFTER_SECONDS))
    script_connections(monkeypatch, reply)
    with pytest.raises(installer.net.TransientError) as info:
        installer.net.open_url(GOOD_URL, HOP_TIMEOUT, NO_DEADLINE)
    expect_equal(info.value.retry_after, RETRY_AFTER_SECONDS, "retry after")


@pytest.mark.parametrize("value", ["Wed, 21 Oct 2026 07:28:00 GMT", "", "-3", "soon"])
def test_open_url_ignores_a_non_integer_retry_after(
    monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    script_connections(
        monkeypatch, FakeHttpResponse(HTTPStatus.TOO_MANY_REQUESTS, retry_after=value)
    )
    with pytest.raises(installer.net.TransientError) as info:
        installer.net.open_url(GOOD_URL, HOP_TIMEOUT, NO_DEADLINE)
    expect_equal(info.value.retry_after, None, "retry after")


def test_open_url_message_hides_the_query_of_a_redirect_hop(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    script_connections(
        monkeypatch,
        FakeHttpResponse(HTTPStatus.FOUND, location="https://cdn.x.ai/blob?sig=1#frag"),
        FakeHttpResponse(HTTPStatus.NOT_FOUND),
    )
    with pytest.raises(installer.net.InstallerError) as info:
        installer.net.open_url(GOOD_URL, HOP_TIMEOUT, NO_DEADLINE)
    expect_in("HTTP 404 from https://cdn.x.ai/blob", str(info.value), "message")
    expect_not_in("sig=1", str(info.value), "message")
    expect_not_in("frag", str(info.value), "message")


def test_open_url_stops_after_redirect_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    loop = [FakeHttpResponse(HTTPStatus.FOUND, location=GOOD_URL)] * (
        installer.net.MAX_REDIRECTS + 1
    )
    script = script_connections(monkeypatch, *loop)
    with pytest.raises(installer.net.InstallerError) as info:
        installer.net.open_url(GOOD_URL, HOP_TIMEOUT, NO_DEADLINE)
    expect_equal(info.value.exit_code, installer.EXIT_EXTERNAL, "exit code")
    expect_equal(len(script.connections), installer.net.MAX_REDIRECTS + 1, "connections opened")


def test_open_url_with_a_passed_deadline_opens_no_connection(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    install_fake_time(monkeypatch)
    script = script_connections(monkeypatch, FakeHttpResponse(HTTPStatus.OK, body=b"abc"))
    with pytest.raises(installer.net.InstallerError) as info:
        installer.net.open_url(GOOD_URL, HOP_TIMEOUT, PASSED_DEADLINE)
    expect_equal(info.value.exit_code, installer.EXIT_EXTERNAL, "exit code")
    expect_in("deadline", str(info.value), "message")
    expect_equal(len(script.connections), 0, "connections opened")


def test_open_url_cuts_the_hop_timeout_to_the_time_left(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    install_fake_time(monkeypatch)
    script = script_connections(monkeypatch, FakeHttpResponse(HTTPStatus.OK, body=b"abc"))
    with installer.net.open_url(GOOD_URL, LONG_TIMEOUT, TIME_LEFT):
        expect_at_most(script.connections[0].timeout, TIME_LEFT, "hop timeout")


def test_open_url_keeps_the_hop_timeout_at_the_floor_when_little_time_is_left(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    install_fake_time(monkeypatch)
    script = script_connections(monkeypatch, FakeHttpResponse(HTTPStatus.OK, body=b"abc"))
    with installer.net.open_url(GOOD_URL, LONG_TIMEOUT, ALMOST_NO_TIME_LEFT):
        expect_equal(
            script.connections[0].timeout,
            installer.net.MIN_SOCKET_TIMEOUT_SECONDS,
            "hop timeout",
        )


class _FailingConnection(FakeConnection):
    """A connection whose ``request`` or ``getresponse`` raises ``OSError``."""

    def __init__(self, host: str, port: int | None, timeout: float, *, fail_in: str) -> None:
        super().__init__(host, port, timeout, FakeHttpResponse(HTTPStatus.OK))
        self._fail_in = fail_in

    def request(self, method: str, target: str, headers: dict[str, str]) -> None:
        if self._fail_in == "request":
            message = "request failed"
            raise OSError(message)
        super().request(method, target, headers)

    def getresponse(self) -> FakeHttpResponse:
        if self._fail_in == "getresponse":
            message = "getresponse failed"
            raise OSError(message)
        return super().getresponse()


@pytest.mark.parametrize("fail_in", ["request", "getresponse"])
def test_open_url_closes_the_connection_when_the_send_fails(
    monkeypatch: pytest.MonkeyPatch, fail_in: str
) -> None:
    made: list[_FailingConnection] = []

    def factory(host: str, port: int | None = None, *, timeout: float) -> _FailingConnection:
        made.append(_FailingConnection(host, port, timeout, fail_in=fail_in))
        return made[-1]

    monkeypatch.setattr(http.client, "HTTPSConnection", factory)
    with pytest.raises(OSError, match=f"{fail_in} failed"):
        installer.net.open_url(GOOD_URL, HOP_TIMEOUT, NO_DEADLINE)
    expect_equal(len(made), 1, "connections opened")
    expect_closed(made[0], f"connection closed after {fail_in} raised")
