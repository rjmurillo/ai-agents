#!/usr/bin/env python3
"""Install the xAI Grok Build CLI (``grok``) at a pinned version, fail closed.

The script reads a pin file, downloads ``https://x.ai/cli/grok-<version>-<platform>``,
checks the SHA-256 of the bytes against the pin, and only then moves the file to
``<dest>/grok`` with mode 0755. No login or credential is used. It is stdlib
only so a bare runner can start it with ``python -I``. The fetch code lives
beside this file in ``pinned_grok_http.py`` and ``pinned_grok_download.py``.

The hash in the pin file is computed by this repository. The vendor publishes
no checksum. The pin therefore proves that the bytes match what this repository
saw when the pin was set, not that the vendor signed them.

To bump the pin: download the new binary for each platform in the pin file,
compute its SHA-256 (``sha256sum``), and record the new ``version`` and the new
hash per platform in ``.github/cli-smoke/grok/pin.json`` in one change.

No automation bumps the pin. ``renovate.json`` has no rule for
``.github/cli-smoke/grok/pin.json`` (``grep -c grok renovate.json`` prints
``0``). A maintainer bumps ``pin.json`` by hand. When the vendor removes the
pinned version, the installer exits 3 and the message has ``HTTP 404``. The pin
assumes that the vendor keeps old versions online. On 2026-12-15 the URL
answered HTTP 200 for versions 1.0.52, 1.0.80, 1.0.90, 1.0.91, and 1.0.92. If
the vendor stops, ``smoke-grok`` fails, and ``CLI Smoke Result`` fails with it
on each pull request that touches a smoke path, until the pin moves. The
download makes at most 3 attempts (2 retries) for a transient failure (socket
error, HTTP protocol error, HTTP 408, 429, 5xx, or a body shorter than
``Content-Length``) under one deadline. A TLS
certificate failure, any other HTTP status, and a local write failure are not
retried. The deadline is checked before each attempt, each redirect hop, and
each chunk. It does not interrupt a read that is in progress, so the job
timeout is the hard limit.

Exit codes:
    0  installed, hash matched
    1  hash mismatch (logic): nothing is left at ``<dest>/grok`` from this run
    2  config: bad pin file, bad platform, or unusable ``--dest`` (this includes
       a failure to open, write, close, ``chmod``, or replace a file inside
       ``--dest``)
    3  external: network error, HTTP error, timeout, non-https final URL,
       size cap exceeded, or overall deadline exceeded
"""

from __future__ import annotations

import argparse
import hmac
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from typing import NamedTuple, NoReturn, TypeAlias

# ``python -I`` leaves the script directory off ``sys.path``. Append, never insert
# first, so no file beside this one can shadow a standard library module.
sys.path.append(str(Path(__file__).resolve().parent))

import pinned_grok_download as fetch
import pinned_grok_http as net

# ``fetch`` and ``net`` are listed so a test can reach the one module object each
# that this script reads its seams from.
__all__ = [
    "EXIT_CONFIG",
    "EXIT_EXTERNAL",
    "EXIT_LOGIC",
    "EXIT_OK",
    "Pin",
    "fetch",
    "install",
    "load_pin",
    "main",
    "net",
]

EXIT_OK: int = net.EXIT_OK
EXIT_LOGIC: int = net.EXIT_LOGIC
EXIT_CONFIG: int = net.EXIT_CONFIG
EXIT_EXTERNAL: int = net.EXIT_EXTERNAL

DEFAULT_PIN = ".github/cli-smoke/grok/pin.json"
DEFAULT_PLATFORM = "linux-x86_64"
URL_TEMPLATE = "https://x.ai/cli/grok-{version}-{platform}"
EXECUTABLE_MODE = 0o755

_VERSION_RE = re.compile(r"\d+\.\d+\.\d+")
_PLATFORM_RE = re.compile(r"[a-z0-9_]+-[a-z0-9_]+")
_SHA256_RE = re.compile(r"[0-9a-f]{64}")

JsonValue: TypeAlias = "str | int | float | bool | list[JsonValue] | dict[str, JsonValue] | None"


class Pin(NamedTuple):
    """A validated version and the expected hash for one platform."""

    version: str
    platform: str
    sha256: str

    @property
    def url(self) -> str:
        return URL_TEMPLATE.format(version=self.version, platform=self.platform)


def _fail(exit_code: int, message: str) -> NoReturn:
    """Stop with an ``InstallerError`` that carries ``exit_code``.

    The type checker reads the sibling import as untyped, so ``net.fail`` would
    not count as ``NoReturn`` here. This local copy does.

    Raises:
        InstallerError: Always.
    """
    raise net.InstallerError(message, exit_code)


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
        actual, size = fetch.download_file(pin.url, temp_path)
        if not hmac.compare_digest(actual, pin.sha256):
            print(
                f"error: SHA-256 mismatch for {pin.url}\n"
                f"  expected: {pin.sha256}\n  actual:   {actual}",
                file=sys.stderr,
            )
            return EXIT_LOGIC
        _place(temp_path, dest)
    except net.InstallerError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return int(exc.exit_code)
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
    except net.InstallerError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return int(exc.exit_code)
    return install(pin, args.dest)


if __name__ == "__main__":
    raise SystemExit(main())
