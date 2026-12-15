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
from pathlib import Path
from typing import BinaryIO, Protocol
from urllib.request import Request, urlopen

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

_VERSION_RE = re.compile(r"\d+\.\d+\.\d+")
_PLATFORM_RE = re.compile(r"[a-z0-9_]+-[a-z0-9_]+")
_SHA256_RE = re.compile(r"[0-9a-f]{64}")


class _Response(Protocol):
    """The slice of a urllib response this script uses."""

    def read(self, size: int = -1, /) -> bytes: ...

    def geturl(self) -> str: ...

    def __enter__(self) -> _Response: ...

    def __exit__(self, *exc: object) -> None: ...


class ConfigError(Exception):
    """The pin file or an argument is invalid (exit 2)."""


class ExternalError(Exception):
    """The download failed or broke a limit (exit 3)."""


class Pin:
    """A validated version and the expected hash for one platform."""

    def __init__(self, version: str, platform: str, sha256: str) -> None:
        self.version = version
        self.platform = platform
        self.sha256 = sha256

    @property
    def url(self) -> str:
        return URL_TEMPLATE.format(version=self.version, platform=self.platform)


def load_pin(pin_path: Path, platform: str) -> Pin:
    """Read and validate the pin file for ``platform``."""
    try:
        raw = pin_path.read_text(encoding="utf-8")
        data: object = json.loads(raw)
    except (OSError, UnicodeDecodeError) as exc:
        raise ConfigError(f"cannot read pin file {pin_path}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise ConfigError(f"pin file {pin_path} is not valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ConfigError("pin file must be a JSON object")
    version = _require_match(data.get("version"), _VERSION_RE, "version")
    if _PLATFORM_RE.fullmatch(platform) is None:
        raise ConfigError(f"platform {platform!r} is not a valid platform name")
    hashes = data.get("sha256")
    if not isinstance(hashes, dict):
        raise ConfigError("pin file 'sha256' must be an object")
    if platform not in hashes:
        raise ConfigError(f"platform {platform!r} has no entry in the pin file")
    digest = _require_match(hashes[platform], _SHA256_RE, f"sha256[{platform}]")
    return Pin(version, platform, digest)


def _require_match(value: object, pattern: re.Pattern[str], name: str) -> str:
    if not isinstance(value, str) or pattern.fullmatch(value) is None:
        raise ConfigError(f"pin file field {name!r} is missing or malformed")
    return value


def _open_url(url: str, timeout: float) -> _Response:
    """Open ``url`` and return a response. Tests replace this seam."""
    request = Request(url, headers={"User-Agent": USER_AGENT})
    return urlopen(request, timeout=timeout)  # type: ignore[no-any-return]


def _stream_to_file(response: _Response, handle: BinaryIO, deadline: float) -> tuple[str, int]:
    """Copy ``response`` into ``handle`` in chunks. Return (sha256 hex, bytes)."""
    digest = hashlib.sha256()
    total = 0
    while True:
        if time.monotonic() > deadline:
            raise ExternalError(f"download exceeded {DEADLINE_SECONDS} second deadline")
        chunk = response.read(CHUNK_BYTES)
        if not chunk:
            return digest.hexdigest(), total
        total += len(chunk)
        if total > MAX_BYTES:
            raise ExternalError(f"download exceeded size cap of {MAX_BYTES} bytes")
        digest.update(chunk)
        handle.write(chunk)


def _download(url: str, temp_path: Path) -> tuple[str, int]:
    """Download ``url`` into ``temp_path``. Return (sha256 hex, bytes)."""
    deadline = time.monotonic() + DEADLINE_SECONDS
    try:
        with _open_url(url, SOCKET_TIMEOUT_SECONDS) as response:
            final_url = response.geturl()
            if not str(final_url).startswith("https://"):
                raise ExternalError(f"refusing non-https final URL {final_url!r}")
            with temp_path.open("wb") as handle:
                return _stream_to_file(response, handle, deadline)
    except ExternalError:
        raise
    except (OSError, http.client.HTTPException) as exc:
        raise ExternalError(f"download of {url} failed: {exc}") from exc


def _make_temp_file(dest: Path) -> Path:
    descriptor, name = tempfile.mkstemp(prefix=".grok-", suffix=".tmp", dir=dest)
    os.close(descriptor)
    return Path(name)


def _discard(path: Path) -> None:
    try:
        path.unlink()
    except FileNotFoundError:
        pass


def install(pin: Pin, dest: Path) -> int:
    """Download, verify, and place the binary. Return an exit code."""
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
        temp_path.chmod(0o755)
        os.replace(temp_path, dest / "grok")
    except ExternalError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_EXTERNAL
    except OSError as exc:
        print(f"error: cannot write to {dest}: {exc}", file=sys.stderr)
        return EXIT_EXTERNAL
    finally:
        _discard(temp_path)
    print(f"installed grok {pin.version} {pin.platform} {size} bytes sha256={actual}")
    return EXIT_OK


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Install the pinned Grok Build CLI.")
    parser.add_argument("--pin", type=Path, default=Path(DEFAULT_PIN), help="pin file path")
    parser.add_argument("--dest", type=Path, required=True, help="install directory")
    parser.add_argument("--platform", default=DEFAULT_PLATFORM, help="platform name")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    try:
        pin = load_pin(args.pin, args.platform)
    except ConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_CONFIG
    return install(pin, args.dest)


if __name__ == "__main__":
    raise SystemExit(main())
