#!/usr/bin/env python3
"""Install the xAI Grok Build CLI (``grok``) at a pinned version, fail closed.

The script reads a pin file, downloads ``https://x.ai/cli/grok-<version>-<platform>``,
checks the SHA-256 of the bytes against the pin, and only then moves the file to
``<dest>/grok`` with mode 0755. No login or credential is used. It is stdlib
only so a bare runner can start it with ``python -I``.

The hash in the pin file is computed by this repository. The vendor publishes
no checksum. The pin therefore proves that the bytes match what this repository
saw when the pin was set, not that the vendor signed them.

To bump the pin: download the new binary for each platform in the pin file,
compute its SHA-256 (``sha256sum``), and record the new ``version`` and the new
hash per platform in ``.github/cli-smoke/grok/pin.json`` in one change.

No automation bumps the pin. ``renovate.json`` has no rule for
``.github/cli-smoke/grok/pin.json`` (``grep -c grok renovate.json`` prints
``0``). A maintainer bumps ``pin.json`` by hand. When the vendor removes the
pinned version, the installer exits 3 and the message has ``HTTP 404``. The
download makes at most 3 attempts (2 retries) for a transient failure (socket
error, HTTP protocol error, HTTP 408, 429, or 5xx) under one deadline. A TLS
certificate failure, any other HTTP status, and a local write failure are not
retried. The deadline is checked before each attempt, each redirect hop, and
each chunk. It does not interrupt a read that is in progress, so the job
timeout is the hard limit.

Exit codes:
    0  installed, hash matched
    1  hash mismatch (logic): nothing is left at ``<dest>/grok`` from this run
    2  config: bad pin file, bad platform, or unusable ``--dest`` (this includes
       a failure to open, write, ``chmod``, or replace a file inside ``--dest``)
    3  external: network error, HTTP error, timeout, non-https final URL,
       size cap exceeded, or overall deadline exceeded
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import http.client
import json
import os
import re
import secrets
import ssl
import sys
import tempfile
import time
from http import HTTPStatus
from pathlib import Path
from typing import TYPE_CHECKING, BinaryIO, NamedTuple, NoReturn, Protocol, TypeAlias
from urllib.parse import SplitResult, urljoin, urlsplit

if TYPE_CHECKING:
    from types import TracebackType
    from typing import Self

EXIT_OK = 0
EXIT_LOGIC = 1
EXIT_CONFIG = 2
EXIT_EXTERNAL = 3

DEFAULT_PIN = ".github/cli-smoke/grok/pin.json"
DEFAULT_PLATFORM = "linux-x86_64"
URL_TEMPLATE = "https://x.ai/cli/grok-{version}-{platform}"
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
EXECUTABLE_MODE = 0o755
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

_VERSION_RE = re.compile(r"\d+\.\d+\.\d+")
_PLATFORM_RE = re.compile(r"[a-z0-9_]+-[a-z0-9_]+")
_SHA256_RE = re.compile(r"[0-9a-f]{64}")

sleep = time.sleep
monotonic = time.monotonic

JsonValue: TypeAlias = "str | int | float | bool | list[JsonValue] | dict[str, JsonValue] | None"


class _Response(Protocol):
    """The slice of a response this script uses."""

    def read(self, size: int = -1, /) -> bytes: ...

    def geturl(self) -> str: ...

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


class Pin(NamedTuple):
    """A validated version and the expected hash for one platform."""

    version: str
    platform: str
    sha256: str

    @property
    def url(self) -> str:
        return URL_TEMPLATE.format(version=self.version, platform=self.platform)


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

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self._connection.close()


def _fail(exit_code: int, message: str) -> NoReturn:
    """Stop with an ``InstallerError`` that carries ``exit_code``.

    Raises:
        InstallerError: Always.
    """
    raise InstallerError(message, exit_code)


def _read_pin_json(pin_path: Path) -> JsonValue:
    """Parse the pin file.

    Returns:
        The decoded JSON. A read or parse failure exits with ``EXIT_CONFIG``.
    """
    try:
        data: JsonValue = json.loads(pin_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        _fail(EXIT_CONFIG, f"pin file {pin_path} is not valid JSON: {exc}")
    except (OSError, UnicodeDecodeError) as exc:
        _fail(EXIT_CONFIG, f"cannot read pin file {pin_path}: {exc}")
    return data


def _require_match(value: JsonValue, pattern: re.Pattern[str], name: str) -> str:
    """Return ``value`` when it is a string that ``pattern`` fully matches.

    Returns:
        The matching string. Anything else exits with ``EXIT_CONFIG``.
    """
    match value:
        case str() as text if pattern.fullmatch(text):
            return text
        case _:
            _fail(EXIT_CONFIG, f"pin file field {name!r} is missing or malformed")


def load_pin(pin_path: Path, platform: str) -> Pin:
    """Read and validate the pin file for ``platform``.

    Returns:
        The validated pin. A bad file, platform, or field exits with ``EXIT_CONFIG``.
    """
    match _read_pin_json(pin_path):
        case {"version": version, "sha256": dict() as hashes}:
            pass
        case dict():
            _fail(EXIT_CONFIG, "pin file needs a 'version' string and a 'sha256' object")
        case _:
            _fail(EXIT_CONFIG, "pin file must be a JSON object")
    checked_version = _require_match(version, _VERSION_RE, "version")
    if _PLATFORM_RE.fullmatch(platform) is None or platform not in hashes:
        _fail(EXIT_CONFIG, f"platform {platform!r} is not valid or has no entry in the pin file")
    digest = _require_match(hashes[platform], _SHA256_RE, f"sha256[{platform}]")
    return Pin(checked_version, platform, digest)


def _display_url(url: str) -> str:
    # Scheme, host, and path only: a redirect hop can carry a signed query.
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.hostname or ''}{parts.path}"


def _split_https(url: str) -> SplitResult:
    """Split ``url``.

    Returns:
        The parts of an https URL with a host. Any other URL exits with ``EXIT_EXTERNAL``.
    """
    parts = urlsplit(url)
    match parts:
        case SplitResult(scheme="https", hostname=str()):
            return parts
        case _:
            _fail(EXIT_EXTERNAL, f"refusing non-https URL {_display_url(url)!r}")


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
    """
    parts = _split_https(url)
    connection = http.client.HTTPSConnection(str(parts.hostname), parts.port, timeout=timeout)
    target = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
    connection.request("GET", target, headers={"User-Agent": USER_AGENT})
    return connection, connection.getresponse()


def open_url(url: str, timeout: float, deadline: float) -> _Response:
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
        _check_deadline(deadline)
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
        message = f"HTTP {response.status} from {_display_url(url)}"
        if _is_transient_status(response.status):
            raise TransientError(message, _parse_retry_after(retry_after, response.status))
        _fail(EXIT_EXTERNAL, message)
    _fail(EXIT_EXTERNAL, f"more than {MAX_REDIRECTS} redirects")


def _is_transient_status(status: int) -> bool:
    return status in {HTTPStatus.REQUEST_TIMEOUT, HTTPStatus.TOO_MANY_REQUESTS} or (
        status >= HTTPStatus.INTERNAL_SERVER_ERROR
    )


def _check_deadline(deadline: float) -> None:
    if monotonic() > deadline:
        _fail(EXIT_EXTERNAL, f"download exceeded {DEADLINE_SECONDS} second deadline")


def _open_temp(temp_path: Path) -> BinaryIO:
    """Open ``temp_path`` for writing.

    Returns:
        The open handle. A failure exits with ``EXIT_CONFIG`` and is not retried.
    """
    try:
        return temp_path.open("wb")
    except OSError as exc:
        _fail(EXIT_CONFIG, f"cannot write {temp_path}: {exc}")


def _write_chunk(handle: BinaryIO, chunk: bytes, temp_path: Path) -> None:
    # Flush here so a full disk shows at this write, not at the close of the file.
    try:
        handle.write(chunk)
        handle.flush()
    except OSError as exc:
        _fail(EXIT_CONFIG, f"cannot write {temp_path}: {exc}")


def _stream_to_file(
    response: _Response, handle: BinaryIO, temp_path: Path, deadline: float
) -> tuple[str, int]:
    """Copy ``response`` into ``handle`` in chunks.

    Returns:
        The SHA-256 hex digest and the byte count. A passed deadline or size cap
        exits with ``EXIT_EXTERNAL``. A failed write exits with ``EXIT_CONFIG``.
    """
    digest = hashlib.sha256()
    total = 0
    while True:
        _check_deadline(deadline)
        chunk = response.read(CHUNK_BYTES)
        if not chunk:
            return digest.hexdigest(), total
        total += len(chunk)
        if total > MAX_BYTES:
            _fail(EXIT_EXTERNAL, f"download exceeded size cap of {MAX_BYTES} bytes")
        digest.update(chunk)
        _write_chunk(handle, chunk, temp_path)


def _attempt(url: str, temp_path: Path, deadline: float) -> tuple[str, int]:
    # Each attempt truncates the temp file and starts a fresh hash.
    with open_url(url, SOCKET_TIMEOUT_SECONDS, deadline) as response:
        _split_https(response.geturl())
        with _open_temp(temp_path) as handle:
            return _stream_to_file(response, handle, temp_path, deadline)


def _wait_seconds(attempt: int, retry_after: int | None, deadline: float) -> float:
    # Backoff plus jitter, raised to Retry-After (capped), then capped at the time left.
    jitter = secrets.randbelow(JITTER_STEPS) / JITTER_STEPS
    wait = BACKOFF_BASE_SECONDS * (1 << (attempt - 1)) + jitter
    if retry_after is not None:
        wait = max(wait, min(retry_after, RETRY_AFTER_CAP_SECONDS))
    return min(wait, max(0.0, deadline - monotonic()))


def _download(url: str, temp_path: Path) -> tuple[str, int]:
    """Download ``url`` into ``temp_path``, retrying a transient failure under one deadline.

    Returns:
        The SHA-256 hex digest and the byte count. A failure to open or write
        ``temp_path`` exits with ``EXIT_CONFIG`` and is not retried. Any other
        failure, or the last transient one after ``MAX_ATTEMPTS``, exits with
        ``EXIT_EXTERNAL``.
    """
    deadline = monotonic() + DEADLINE_SECONDS
    reason = ""
    for attempt in range(1, MAX_ATTEMPTS + 1):
        _check_deadline(deadline)
        retry_after: int | None = None
        try:
            return _attempt(url, temp_path, deadline)
        except TransientError as exc:
            reason, retry_after = str(exc), exc.retry_after
        except (ssl.SSLCertVerificationError, ValueError) as exc:
            # A certificate failure is a subclass of OSError but is permanent.
            _fail(EXIT_EXTERNAL, f"download of {_display_url(url)} failed: {exc}")
        except (OSError, http.client.HTTPException) as exc:
            reason = f"download of {_display_url(url)} failed: {exc}"
        if attempt < MAX_ATTEMPTS:
            wait = _wait_seconds(attempt, retry_after, deadline)
            print(f"retry {attempt}/{MAX_ATTEMPTS}: {reason}; waiting {wait:.1f}s", file=sys.stderr)
            sleep(wait)
    _fail(EXIT_EXTERNAL, f"{reason} (gave up after {MAX_ATTEMPTS} attempts)")


def _make_temp_file(dest: Path) -> Path:
    descriptor, name = tempfile.mkstemp(prefix=".grok-", suffix=".tmp", dir=dest)
    os.close(descriptor)
    return Path(name)


def _place(temp_path: Path, dest: Path) -> None:
    """Make ``temp_path`` executable and move it to ``<dest>/grok``, or exit ``EXIT_CONFIG``."""
    target = dest / "grok"
    try:
        temp_path.chmod(EXECUTABLE_MODE)
        temp_path.replace(target)
    except OSError as exc:
        _fail(EXIT_CONFIG, f"cannot write {target} inside --dest {dest}: {exc}")


def install(pin: Pin, dest: Path) -> int:
    """Download, verify, and place the binary.

    Returns:
        An exit code: ``EXIT_OK``, ``EXIT_LOGIC``, ``EXIT_CONFIG``, or ``EXIT_EXTERNAL``.
    """
    try:
        dest.mkdir(parents=True, exist_ok=True)
        temp_path = _make_temp_file(dest)
    except OSError as exc:
        print(f"error: cannot prepare destination {dest}: {exc}", file=sys.stderr)
        return EXIT_CONFIG
    try:
        actual, size = _download(pin.url, temp_path)
        if not hmac.compare_digest(actual, pin.sha256):
            print(
                f"error: SHA-256 mismatch for {pin.url}\n"
                f"  expected: {pin.sha256}\n  actual:   {actual}",
                file=sys.stderr,
            )
            return EXIT_LOGIC
        _place(temp_path, dest)
    except InstallerError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return exc.exit_code
    finally:
        temp_path.unlink(missing_ok=True)
    print(f"installed grok {pin.version} {pin.platform} {size} bytes sha256={actual}")
    return EXIT_OK


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Install the pinned Grok Build CLI.")
    parser.add_argument("--pin", type=Path, default=Path(DEFAULT_PIN), help="pin file path")
    parser.add_argument("--dest", type=Path, required=True, help="install directory")
    parser.add_argument("--platform", default=DEFAULT_PLATFORM, help="platform name")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Run the installer.

    Returns:
        The process exit code.
    """
    args = _parse_args(argv)
    try:
        pin = load_pin(args.pin, args.platform)
    except InstallerError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return exc.exit_code
    return install(pin, args.dest)


if __name__ == "__main__":
    raise SystemExit(main())
