"""Fakes for the catalog fetch tests: a clock, a socket, a response, and a connection."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable


class FakeClock:
    """A clock that only moves when a fake read blocks."""

    def __init__(self) -> None:
        """Start at zero."""
        self._now = 0.0

    def __call__(self) -> float:
        """Read the time.

        Returns:
            The simulated time in seconds.
        """
        return self._now

    def advance(self, seconds: float) -> None:
        """Move the clock forward."""
        self._now += seconds


class FakeSock:
    """A socket that records each timeout set on it."""

    def __init__(self) -> None:
        """Start with no timeouts."""
        self._timeouts: list[float] = []

    @property
    def timeouts(self) -> list[float]:
        """Every timeout set so far, in order."""
        return self._timeouts

    def settimeout(self, value: float) -> None:
        """Record one timeout."""
        self._timeouts.append(value)


class FakeResponse:
    """A response whose `read1` blocks for `step` seconds, then yields one byte."""

    def __init__(self, clock: FakeClock, step: float, status: int = 200) -> None:
        """Bind the clock to advance, the blocking time per read, and the HTTP status."""
        self._status = status
        self._clock = clock
        self._step = step
        self._reads = 0

    @property
    def status(self) -> int:
        """The HTTP status the response reports."""
        return self._status

    @property
    def reads(self) -> int:
        """How many times `read1` ran."""
        return self._reads

    def read1(self, amount: int) -> bytes:
        """Block, then return one byte.

        Returns:
            A single byte, or nothing when zero bytes are asked.
        """
        self._reads += 1
        self._clock.advance(self._step)
        return b"x" if amount else b""


class FakeConn:
    """A connection that answers with one endless response and records its close."""

    def __init__(self, clock: FakeClock, step: float, status: int = 200) -> None:
        """Start open, with a socket and the response ready."""
        self._closed = False
        self._dialed: tuple[str, int | None, int] = ("", None, 0)
        self._line = ""
        self._sock = FakeSock()
        self._response = FakeResponse(clock, step, status)

    @property
    def sock(self) -> FakeSock:
        """The socket whose timeouts are recorded."""
        return self._sock

    @property
    def response(self) -> FakeResponse:
        """The endless response."""
        return self._response

    @property
    def closed(self) -> bool:
        """Whether `close` ran."""
        return self._closed

    @property
    def dialed(self) -> tuple[str, int | None, int]:
        """The host, port, and timeout this connection was made with."""
        return self._dialed

    @property
    def request_line(self) -> str:
        """The method, target, and sorted header names of the request."""
        return self._line

    def dial(self, host: str, port: int | None, timeout: int) -> None:
        """Record where the connection was made."""
        self._dialed = (host, port, timeout)

    def request(self, method: str, target: str, headers: dict[str, str]) -> None:
        """Record the request line."""
        self._line = f"{method} {target} {sorted(headers)}"

    def getresponse(self) -> FakeResponse:
        """Answer with the endless response.

        Returns:
            The response.
        """
        return self._response

    def close(self) -> None:
        """Record the close."""
        self._closed = True


def fake_connect(
    made: list[FakeConn], clock: FakeClock, step: float, status: int = 200
) -> Callable[..., FakeConn]:
    """Build a `connect` seam that records each connection it makes.

    Returns:
        The connect function for `fetch_url`.
    """

    def connect(host: str, port: int | None, timeout: int) -> FakeConn:
        conn = FakeConn(clock, step, status)
        conn.dial(host, port, timeout)
        made.append(conn)
        return conn

    return connect
