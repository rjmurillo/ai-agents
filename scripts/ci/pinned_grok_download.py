#!/usr/bin/env python3
"""Download the pinned Grok binary into a temp file with a bounded retry.

``install_pinned_grok.py`` owns the pin, the hash check, and the final move. This module
streams one URL into a temp file and retries a transient failure. A failure to open,
write, or close the temp file exits with ``EXIT_CONFIG`` and is not retried. Every seam
(``open_url``, ``sleep``, ``monotonic``, and the limits) is read through ``pinned_grok_http``
at call time. It is stdlib only, so ``python -I`` can start the installer.
"""

from __future__ import annotations

import contextlib
import hashlib
import http.client
import secrets
import ssl
import sys
from typing import TYPE_CHECKING, BinaryIO, NoReturn

import pinned_grok_http as net

if TYPE_CHECKING:
    from pathlib import Path


def _fail(exit_code: int, message: str) -> NoReturn:
    """Stop with an ``InstallerError`` that carries ``exit_code``.

    The type checker reads the sibling import as untyped, so ``net.fail`` would
    not count as ``NoReturn`` here. This local copy does.

    Raises:
        InstallerError: Always.
    """
    raise net.InstallerError(message, exit_code)


def _open_temp(temp_path: Path) -> BinaryIO:
    """Open ``temp_path`` for writing.

    Returns:
        The open handle. A failure exits with ``net.EXIT_CONFIG`` and is not retried.
    """
    try:
        return temp_path.open("wb")
    except OSError as exc:
        _fail(net.EXIT_CONFIG, f"cannot write {temp_path}: {exc}")


def _close_temp(handle: BinaryIO, temp_path: Path) -> None:
    # Called only after a clean stream, so a close error never hides a network error.
    try:
        handle.close()
    except OSError as exc:
        _fail(net.EXIT_CONFIG, f"cannot write {temp_path}: {exc}")


def _abandon_temp(handle: BinaryIO) -> None:
    # The error already in flight is the one the caller must see, so a close error here is
    # dropped. CPython keeps buffered data after a failed flush, so this close can fail again.
    with contextlib.suppress(OSError):
        handle.close()


def _write_chunk(handle: BinaryIO, chunk: bytes, temp_path: Path) -> None:
    # Flush here so a full disk shows at this write, not at the close of the file.
    try:
        handle.write(chunk)
        handle.flush()
    except OSError as exc:
        _fail(net.EXIT_CONFIG, f"cannot write {temp_path}: {exc}")


def _declared_length(response: net.Response) -> int | None:
    # A missing or non-numeric Content-Length means no completeness check.
    value = response.getheader("Content-Length")
    return int(value) if value is not None and value.strip().isdecimal() else None


def _require_complete(declared: int | None, total: int) -> None:
    # http.client returns b"" when the peer closes early, so an empty read proves nothing.
    if declared is not None and total < declared:
        message = f"body ended after {total} of {declared} bytes (Content-Length)"
        raise net.TransientError(message)


def _stream_to_file(
    response: net.Response, handle: BinaryIO, temp_path: Path, deadline: float
) -> tuple[str, int]:
    """Copy ``response`` into ``handle`` in chunks.

    Returns:
        The SHA-256 hex digest and the byte count. A passed deadline or size cap
        exits with ``net.EXIT_EXTERNAL``. A failed write exits with ``net.EXIT_CONFIG``.
        A body shorter than its ``Content-Length`` raises ``net.TransientError``.
    """
    digest = hashlib.sha256()
    declared = _declared_length(response)
    total = 0
    while True:
        net.check_deadline(deadline)
        chunk = response.read(net.CHUNK_BYTES)
        if not chunk:
            _require_complete(declared, total)
            return digest.hexdigest(), total
        total += len(chunk)
        if total > net.MAX_BYTES:
            _fail(net.EXIT_EXTERNAL, f"download exceeded size cap of {net.MAX_BYTES} bytes")
        digest.update(chunk)
        _write_chunk(handle, chunk, temp_path)


def _attempt(url: str, temp_path: Path, deadline: float) -> tuple[str, int]:
    # Each attempt truncates the temp file and starts a fresh hash.
    with net.open_url(url, net.SOCKET_TIMEOUT_SECONDS, deadline) as response:
        net.split_https(response.geturl())
        handle = _open_temp(temp_path)
        try:
            result = _stream_to_file(response, handle, temp_path, deadline)
            _close_temp(handle, temp_path)
        except BaseException:
            _abandon_temp(handle)
            raise
    return result


def _wait_seconds(attempt: int, retry_after: int | None, deadline: float) -> float:
    # Backoff plus jitter, raised to Retry-After (capped), then capped at the time left.
    jitter = secrets.randbelow(net.JITTER_STEPS) / net.JITTER_STEPS
    wait: float = net.BACKOFF_BASE_SECONDS * (1 << (attempt - 1)) + jitter
    if retry_after is not None:
        wait = max(wait, min(retry_after, net.RETRY_AFTER_CAP_SECONDS))
    time_left: float = deadline - net.monotonic()
    return min(wait, max(0.0, time_left))


def download_file(url: str, temp_path: Path) -> tuple[str, int]:
    """Download ``url`` into ``temp_path``, retrying a transient failure under one deadline.

    Returns:
        The SHA-256 hex digest and the byte count. A failure to open, write, or close
        ``temp_path`` exits with ``net.EXIT_CONFIG`` and is not retried. Any other
        failure, or the last transient one after ``net.MAX_ATTEMPTS``, exits with
        ``net.EXIT_EXTERNAL``.
    """
    deadline = net.monotonic() + net.DEADLINE_SECONDS
    print(f"downloading {net.display_url(url)}", file=sys.stderr)
    reason = ""
    for attempt in range(1, net.MAX_ATTEMPTS + 1):
        net.check_deadline(deadline)
        retry_after: int | None = None
        try:
            return _attempt(url, temp_path, deadline)
        except net.TransientError as exc:
            reason, retry_after = str(exc), exc.retry_after
        except (ssl.SSLCertVerificationError, ValueError) as exc:
            # A certificate failure is a subclass of OSError but is permanent.
            _fail(net.EXIT_EXTERNAL, f"download of {net.display_url(url)} failed: {exc}")
        except (OSError, http.client.HTTPException) as exc:
            reason = f"download of {net.display_url(url)} failed: {exc}"
        if attempt < net.MAX_ATTEMPTS:
            wait = _wait_seconds(attempt, retry_after, deadline)
            print(
                f"retry {attempt}/{net.MAX_ATTEMPTS}: {reason}; waiting {wait:.1f}s",
                file=sys.stderr,
            )
            net.sleep(wait)
    _fail(net.EXIT_EXTERNAL, f"{reason} (gave up after {net.MAX_ATTEMPTS} attempts)")
