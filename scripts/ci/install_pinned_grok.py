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

Exit codes:
    0  installed, hash matched
    1  hash mismatch (logic): nothing is left at ``<dest>/grok`` from this run
    2  config: bad pin file, bad platform, or unusable ``--dest``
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
import sys
import tempfile
import time
from http import HTTPStatus
from pathlib import Path
from typing import TYPE_CHECKING, BinaryIO, NoReturn, Protocol, TypeAlias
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
DEADLINE_SECONDS = 900
MAX_BYTES = 512 * 1024 * 1024
CHUNK_BYTES = 1024 * 1024
MAX_REDIRECTS = 5
EXECUTABLE_MODE = 0o755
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


class Pin:
    """A validated version and the expected hash for one platform."""

    def __init__(self, version: str, platform: str, sha256: str) -> None:
        self.version = version
        self.platform = platform
        self.sha256 = sha256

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
            _fail(EXIT_EXTERNAL, f"refusing non-https URL {url!r}")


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


def open_url(url: str, timeout: float) -> _Response:
    """Open ``url`` over https, following at most ``MAX_REDIRECTS`` redirects.

    Every hop must be https, so a redirect to http is refused before any
    connection to it. Tests replace this seam.

    Returns:
        A response for the final 200 reply. A non-https hop, a status other than
        200 or a redirect, or too many redirects exits with ``EXIT_EXTERNAL``.
    """
    for _ in range(MAX_REDIRECTS + 1):
        connection, response = _send_get(url, timeout)
        if response.status == HTTPStatus.OK:
            return _Fetched(connection, response, url)
        location = response.getheader("Location")
        connection.close()
        if response.status not in REDIRECT_STATUSES or location is None:
            _fail(EXIT_EXTERNAL, f"HTTP {response.status} from {url}")
        url = urljoin(url, location)
    _fail(EXIT_EXTERNAL, f"more than {MAX_REDIRECTS} redirects")


def _stream_to_file(response: _Response, handle: BinaryIO, deadline: float) -> tuple[str, int]:
    """Copy ``response`` into ``handle`` in chunks.

    Returns:
        The SHA-256 hex digest and the byte count. A passed deadline or size cap
        exits with ``EXIT_EXTERNAL``.
    """
    digest = hashlib.sha256()
    total = 0
    while True:
        if time.monotonic() > deadline:
            _fail(EXIT_EXTERNAL, f"download exceeded {DEADLINE_SECONDS} second deadline")
        chunk = response.read(CHUNK_BYTES)
        if not chunk:
            return digest.hexdigest(), total
        total += len(chunk)
        if total > MAX_BYTES:
            _fail(EXIT_EXTERNAL, f"download exceeded size cap of {MAX_BYTES} bytes")
        digest.update(chunk)
        handle.write(chunk)


def _download(url: str, temp_path: Path) -> tuple[str, int]:
    """Download ``url`` into ``temp_path``.

    Returns:
        The SHA-256 hex digest and the byte count. Any network, HTTP, TLS, or
        limit failure exits with ``EXIT_EXTERNAL``.
    """
    deadline = time.monotonic() + DEADLINE_SECONDS
    try:
        with open_url(url, SOCKET_TIMEOUT_SECONDS) as response:
            _split_https(response.geturl())
            with temp_path.open("wb") as handle:
                return _stream_to_file(response, handle, deadline)
    except (OSError, http.client.HTTPException, ValueError) as exc:
        _fail(EXIT_EXTERNAL, f"download of {url} failed: {exc}")


def _make_temp_file(dest: Path) -> Path:
    """Create an empty temp file in ``dest``.

    Returns:
        The path of the new file.
    """
    descriptor, name = tempfile.mkstemp(prefix=".grok-", suffix=".tmp", dir=dest)
    os.close(descriptor)
    return Path(name)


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
        temp_path.chmod(EXECUTABLE_MODE)
        temp_path.replace(dest / "grok")
    except InstallerError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return exc.exit_code
    except OSError as exc:
        print(f"error: cannot write to {dest}: {exc}", file=sys.stderr)
        return EXIT_EXTERNAL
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
