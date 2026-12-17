"""In-memory fakes for the HTTPS connection seam of the pinned Grok installer tests."""

from __future__ import annotations

import http.client
import io

import pytest


class FakeHttpResponse:
    """The slice of ``http.client.HTTPResponse`` that ``open_url`` reads."""

    def __init__(
        self,
        status: int,
        location: str | None = None,
        body: bytes = b"",
        retry_after: str | None = None,
    ) -> None:
        self._status = status
        self._headers = {"Location": location, "Retry-After": retry_after}
        self._stream = io.BytesIO(body)

    @property
    def status(self) -> int:
        return self._status

    def getheader(self, name: str) -> str | None:
        return self._headers.get(name)

    def read(self, size: int = -1) -> bytes:
        return self._stream.read(size)


class FakeConnection:
    """One scripted connection that records its host, target, timeout, and close."""

    def __init__(
        self, host: str, port: int | None, timeout: float, reply: FakeHttpResponse
    ) -> None:
        self._host = host
        self._port = port
        self._timeout = timeout
        self._reply = reply
        self._targets: list[str] = []
        self._closed = False

    @property
    def host(self) -> str:
        return self._host

    @property
    def port(self) -> int | None:
        return self._port

    @property
    def timeout(self) -> float:
        return self._timeout

    @property
    def targets(self) -> list[str]:
        return self._targets

    @property
    def closed(self) -> bool:
        return self._closed

    def request(self, method: str, target: str, headers: dict[str, str]) -> None:
        self._targets.append(f"{method} {target} {sorted(headers)}")

    def getresponse(self) -> FakeHttpResponse:
        return self._reply

    def close(self) -> None:
        self._closed = True


class ConnectionScript:
    """Stands in for ``HTTPSConnection`` and hands out one scripted reply per call."""

    def __init__(self, replies: list[FakeHttpResponse]) -> None:
        self._replies = list(replies)
        self._connections: list[FakeConnection] = []

    @property
    def connections(self) -> list[FakeConnection]:
        return self._connections

    def __call__(self, host: str, port: int | None = None, *, timeout: float) -> FakeConnection:
        connection = FakeConnection(host, port, timeout, self._replies.pop(0))
        self._connections.append(connection)
        return connection


def script_connections(
    monkeypatch: pytest.MonkeyPatch, *replies: FakeHttpResponse
) -> ConnectionScript:
    script = ConnectionScript(list(replies))
    monkeypatch.setattr(http.client, "HTTPSConnection", script)
    return script


def expect_closed(connection: FakeConnection, label: str) -> None:
    if not connection.closed:
        pytest.fail(f"{label}: connection to {connection.host} is still open")
