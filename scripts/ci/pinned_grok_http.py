#!/usr/bin/env python3
"""HTTPS side of the pinned Grok installer: one verified GET with redirects.

This module holds what ``pinned_grok_download.py`` and ``install_pinned_grok.py`` share:
the exit codes, the limits, the error classes, the clock seams, and ``open_url``. It is
stdlib only, so ``python -I`` can start the installer.
"""

from __future__ import annotations

import http.client
import time
from http import HTTPStatus
from typing import TYPE_CHECKING, NoReturn, Protocol
from urllib.parse import SplitResult, urljoin, urlsplit

if TYPE_CHECKING:
    from types import TracebackType
    from typing import Self

EXIT_OK = 0
EXIT_LOGIC = 1
EXIT_CONFIG = 2
EXIT_EXTERNAL = 3

USER_AGENT = "pinned-cli-installer"
SOCKET_TIMEOUT_SECONDS = 60
MIN_SOCKET_TIMEOUT_SECONDS = 1
DEADLINE_SECONDS = 900
MAX_BYTES = 512 * 1024 * 1024
CHUNK_BYTES = 1024 * 1024
MAX_REDIRECTS = 5
MAX_ATTEMPTS = 3
BACKOFF_BASE_SECONDS = 2
JITTER_STEPS = 1000
RETRY_AFTER_CAP_SECONDS = 60
RETRY_AFTER_STATUSES = frozenset({HTTPStatus.TOO_MANY_REQUESTS, HTTPStatus.SERVICE_UNAVAILABLE})
REDIRECT_STATUSES = frozenset(
    {
        HTTPStatus.MOVED_PERMANENTLY,
        HTTPStatus.FOUND,
        HTTPStatus.SEE_OTHER,
        HTTPStatus.TEMPORARY_REDIRECT,
        HTTPStatus.PERMANENT_REDIRECT,
    }
)

sleep = time.sleep
monotonic = time.monotonic


class Response(Protocol):
    """The slice of a response this script uses."""

    def read(self, size: int = -1, /) -> bytes: ...

    def geturl(self) -> str: ...

    def getheader(self, name: str, /) -> str | None: ...

    def __enter__(self) -> Self: ...

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None: ...


class InstallerError(Exception):
    """A failure that maps to an exit code: ``EXIT_CONFIG`` or ``EXIT_EXTERNAL``."""

    def __init__(self, message: str, exit_code: int) -> None:
        super().__init__(message)
        self.exit_code = exit_code


class TransientError(InstallerError):
    """An HTTP status worth a retry. It always maps to ``EXIT_EXTERNAL``."""

    def __init__(self, message: str, retry_after: int | None = None) -> None:
        super().__init__(message, EXIT_EXTERNAL)
        self._retry_after = retry_after

    @property
    def retry_after(self) -> int | None:
        return self._retry_after


class _Fetched:
    """A 200 response that closes its connection when the ``with`` block ends."""

    def __init__(
        self, connection: http.client.HTTPSConnection, response: http.client.HTTPResponse, url: str
    ) -> None:
        self._connection = connection
        self._response = response
        self._url = url

    def read(self, size: int = -1, /) -> bytes:
        return self._response.read(size)

    def geturl(self) -> str:
        return self._url

    def getheader(self, name: str, /) -> str | None:
        return self._response.getheader(name)

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self._connection.close()


def fail(exit_code: int, message: str) -> NoReturn:
    """Stop with an ``InstallerError`` that carries ``exit_code``.

    Raises:
        InstallerError: Always.
    """
    raise InstallerError(message, exit_code)


def display_url(url: str) -> str:
    # Scheme, host, and path only: a redirect hop can carry a signed query.
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.hostname or ''}{parts.path}"


def split_https(url: str) -> SplitResult:
    """Split ``url``.

    Returns:
        The parts of an https URL with a host. Any other URL exits with ``EXIT_EXTERNAL``.
    """
    parts = urlsplit(url)
    match parts:
        case SplitResult(scheme="https", hostname=str()):
            return parts
        case _:
            fail(EXIT_EXTERNAL, f"refusing non-https URL {display_url(url)!r}")


def _parse_retry_after(value: str | None, status: int) -> int | None:
    # Integer seconds from a 429 or 503 Retry-After header. A date or junk gives None.
    usable = value is not None and status in RETRY_AFTER_STATUSES and value.strip().isdecimal()
    return int(str(value).strip()) if usable else None


def _send_get(
    url: str, timeout: float
) -> tuple[http.client.HTTPSConnection, http.client.HTTPResponse]:
    """Send one GET over verified TLS.

    Returns:
        The open connection and its response. The caller closes the connection.
        When ``request`` or ``getresponse`` raises, this function closes it first.
    """
    parts = split_https(url)
    connection = http.client.HTTPSConnection(str(parts.hostname), parts.port, timeout=timeout)
    target = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
    try:
        connection.request("GET", target, headers={"User-Agent": USER_AGENT})
        return connection, connection.getresponse()
    except BaseException:
        connection.close()
        raise


def open_url(url: str, timeout: float, deadline: float) -> Response:
    """Open ``url`` over https, following at most ``MAX_REDIRECTS`` redirects.

    Every hop must be https, so a redirect to http is refused before any
    connection to it. Each hop checks ``deadline`` and uses a socket timeout of
    ``timeout`` or the time left, whichever is less, but at least
    ``MIN_SOCKET_TIMEOUT_SECONDS``. Tests replace this seam.

    Returns:
        A response for the final 200 reply. A non-https hop, a status other than
        200 or a redirect, too many redirects, or a passed deadline exits with
        ``EXIT_EXTERNAL``.

    Raises:
        TransientError: The status is 408, 429, or 5xx, so the caller may retry.
    """
    for _ in range(MAX_REDIRECTS + 1):
        check_deadline(deadline)
        hop_timeout = max(MIN_SOCKET_TIMEOUT_SECONDS, min(timeout, deadline - monotonic()))
        connection, response = _send_get(url, hop_timeout)
        if response.status == HTTPStatus.OK:
            return _Fetched(connection, response, url)
        location = response.getheader("Location")
        retry_after = response.getheader("Retry-After")
        connection.close()
        if response.status in REDIRECT_STATUSES and location is not None:
            url = urljoin(url, location)
            continue
        message = f"HTTP {response.status} from {display_url(url)}"
        if _is_transient_status(response.status):
            raise TransientError(message, _parse_retry_after(retry_after, response.status))
        fail(EXIT_EXTERNAL, message)
    fail(EXIT_EXTERNAL, f"more than {MAX_REDIRECTS} redirects")


def _is_transient_status(status: int) -> bool:
    return status in {HTTPStatus.REQUEST_TIMEOUT, HTTPStatus.TOO_MANY_REQUESTS} or (
        status >= HTTPStatus.INTERNAL_SERVER_ERROR
    )


def check_deadline(deadline: float) -> None:
    if monotonic() > deadline:
        fail(EXIT_EXTERNAL, f"download exceeded {DEADLINE_SECONDS} second deadline")
