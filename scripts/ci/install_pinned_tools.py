#!/usr/bin/env python3
"""Install the pinned release binaries that the git hooks and CI jobs run.

One pin table serves ``scripts/bootstrap-vm.sh`` and the workflows, so a
workstation and a runner use the same release. Each download must match its SHA-256
before anything reads the archive, and only the named binary leaves the archive.

A tool already installed at the pinned version is left alone. In GitHub Actions the
install directory is added to ``GITHUB_PATH`` for the later steps.

This program uses the standard library only, because it runs before the project
environment exists.

EXIT CODES (ADR-035):
  0  - Success: every tool is installed at its pinned version
  2  - Error: usage/configuration (unsupported machine, checksum or archive mismatch)
  3  - Error: a download failed
"""

from __future__ import annotations

import argparse
import hashlib
import http.client
import io
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import NamedTuple

EXIT_SUCCESS = 0
EXIT_CONFIG = 2
EXIT_EXTERNAL = 3

DOWNLOAD_TIMEOUT_SECONDS = 60
DOWNLOAD_ATTEMPTS = 3
RETRY_DELAY_SECONDS = 2
MAX_ARCHIVE_BYTES = 64 * 1024 * 1024


class Pin(NamedTuple):
    """One released binary: where it is, and the digest each archive must have."""

    version: str
    url: str
    version_argument: str
    archives: dict[str, tuple[str, str]]


PINS = {
    "actionlint": Pin(
        version="1.7.11",
        url=(
            "https://github.com/rhysd/actionlint/releases/download/"
            "v{version}/actionlint_{version}_linux_{arch}.tar.gz"
        ),
        version_argument="-version",
        archives={
            "x86_64": (
                "amd64",
                "900919a84f2229bac68ca9cd4103ea297abc35e9689ebb842c6e34a3d1b01b0a",
            ),
            "aarch64": (
                "arm64",
                "21bc0dfb57a913fe175298c2a9e906ee630f747cb66d0a934d0d4b69f4ee1235",
            ),
        },
    ),
    "gitleaks": Pin(
        version="8.30.1",
        url=(
            "https://github.com/gitleaks/gitleaks/releases/download/"
            "v{version}/gitleaks_{version}_linux_{arch}.tar.gz"
        ),
        version_argument="version",
        archives={
            "x86_64": (
                "x64",
                "551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb",
            ),
            "aarch64": (
                "arm64",
                "e4a487ee7ccd7d3a7f7ec08657610aa3606637dab924210b3aee62570fb4b080",
            ),
        },
    ),
}


def is_installed(tool: str, pin: Pin) -> bool:
    """Compare the version of the tool on PATH with the pin.

    Returns:
        True when they are the same.
    """
    binary = shutil.which(tool)
    if binary is None:
        return False
    try:
        result = subprocess.run(
            [binary, pin.version_argument],
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=DOWNLOAD_TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    first_line = result.stdout.strip().partition("\n")[0]
    return first_line.strip() == pin.version


def _https_opener() -> urllib.request.OpenerDirector:
    """Build an opener that follows redirects and refuses any scheme but HTTPS.

    Returns:
        An opener with no ``file:``, ``ftp:``, or ``http:`` handler.
    """
    opener = urllib.request.OpenerDirector()
    opener.add_handler(urllib.request.UnknownHandler())
    opener.add_handler(urllib.request.HTTPRedirectHandler())
    opener.add_handler(urllib.request.ProxyHandler())
    opener.add_handler(urllib.request.HTTPSHandler())
    opener.add_handler(urllib.request.HTTPDefaultErrorHandler())
    opener.add_handler(urllib.request.HTTPErrorProcessor())
    return opener


def fetch(url: str) -> bytes:
    """Read ``url`` once, and stop one byte past the size limit.

    Returns:
        The body, cut at ``MAX_ARCHIVE_BYTES + 1``.

    Raises:
        OSError: The read failed, or the body ended before its stated length.
    """
    limit = MAX_ARCHIVE_BYTES + 1
    try:
        with _https_opener().open(url, timeout=DOWNLOAD_TIMEOUT_SECONDS) as response:
            stated = int(response.headers.get("Content-Length") or 0)
            body: bytes = response.read(limit)
    except http.client.HTTPException as error:
        message = f"{url}: {error!r}"
        raise OSError(message) from error
    if len(body) < min(stated, limit):
        message = f"{url}: the body ended after {len(body)} of {stated} bytes"
        raise OSError(message)
    return body


def download(url: str) -> bytes:
    """Read ``url``, and retry a failed read a fixed number of times.

    Returns:
        The whole body.

    Raises:
        ValueError: The body is larger than ``MAX_ARCHIVE_BYTES``.
    """
    for attempt in range(1, DOWNLOAD_ATTEMPTS):
        try:
            body = fetch(url)
            break
        except OSError:
            time.sleep(RETRY_DELAY_SECONDS * attempt)
    else:
        body = fetch(url)
    if len(body) > MAX_ARCHIVE_BYTES:
        message = f"{url} is larger than {MAX_ARCHIVE_BYTES} bytes"
        raise ValueError(message)
    return body


def read_binary(archive: bytes, tool: str, digest: str) -> bytes:
    """Check the archive digest, then read the one member named ``tool``.

    Returns:
        The content of that member.

    Raises:
        ValueError: The digest differs, or the archive holds no such file.
    """
    actual = hashlib.sha256(archive).hexdigest()
    if actual != digest:
        message = f"{tool}: the archive has SHA-256 {actual}, and the pin is {digest}"
        raise ValueError(message)
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as bundle:
        for member in bundle:
            source = bundle.extractfile(member) if member.name == tool else None
            if source is not None:
                return source.read()
    message = f"{tool}: the archive holds no file named {tool}"
    raise ValueError(message)


def install(tool: str, pin: Pin, machine: str, bin_dir: Path) -> None:
    """Download, check, and place one binary. The final rename is atomic.

    Raises:
        ValueError: No archive is pinned for ``machine``, or the archive is wrong.
    """
    if machine not in pin.archives:
        message = f"{tool}: no pinned archive for machine {machine!r}"
        raise ValueError(message)
    arch, digest = pin.archives[machine]
    content = read_binary(download(pin.url.format(version=pin.version, arch=arch)), tool, digest)
    bin_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=bin_dir, prefix=f".{tool}-", delete=False) as handle:
        handle.write(content)
    staged = Path(handle.name)
    staged.chmod(0o755)
    staged.replace(bin_dir / tool)


def main(argv: list[str] | None = None) -> int:
    """Install each requested tool.

    Returns:
        An ADR-035 exit code.
    """
    parser = argparse.ArgumentParser(description="Install the pinned hook and CI binaries.")
    parser.add_argument("tools", nargs="*", metavar="TOOL", help=f"default: {', '.join(PINS)}")
    parser.add_argument("--bin-dir", type=Path, default=Path.home() / ".local" / "bin")
    args = parser.parse_args(argv)
    unknown = sorted(set(args.tools) - set(PINS))
    if unknown:
        print(f"ERROR: no pin for {', '.join(unknown)}", file=sys.stderr)
        return EXIT_CONFIG

    for tool in args.tools or PINS:
        pin = PINS[tool]
        if is_installed(tool, pin):
            print(f"{tool} {pin.version} is already installed")
            continue
        try:
            install(tool, pin, platform.machine(), args.bin_dir)
        except (ValueError, tarfile.TarError) as error:
            print(f"ERROR: {error}", file=sys.stderr)
            return EXIT_CONFIG
        except OSError as error:
            print(f"ERROR: {tool}: {error}", file=sys.stderr)
            return EXIT_EXTERNAL
        print(f"Installed {tool} {pin.version} in {args.bin_dir}")

    path_file = os.environ.get("GITHUB_PATH")
    if path_file:
        with Path(path_file).open("a", encoding="utf-8") as handle:
            handle.write(f"{args.bin_dir}\n")
    return EXIT_SUCCESS


if __name__ == "__main__":
    sys.exit(main())
