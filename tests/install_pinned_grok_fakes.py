"""In-memory fakes shared by the pinned Grok installer tests.

No fake opens a socket or sleeps. ``install_fake_time`` replaces the installer's
``sleep`` and ``monotonic`` seams, so a retry test finishes at once.
"""

from __future__ import annotations

import errno
import hashlib
import io
import json
from typing import TYPE_CHECKING, Self, TypeVar

import pytest

from scripts.ci import install_pinned_grok as installer

if TYPE_CHECKING:
    from pathlib import Path
    from types import TracebackType

PLATFORM = "linux-x86_64"
PAYLOAD = b"fake grok binary " * 100
PAYLOAD_SHA = hashlib.sha256(PAYLOAD).hexdigest()
GOOD_URL = "https://x.ai/cli/grok-1.0.92-linux-x86_64"
_T = TypeVar("_T")


def expect_equal(actual: _T, expected: _T, label: str) -> None:
    if actual != expected:
        pytest.fail(f"{label}: expected {expected!r}, got {actual!r}")


def expect_in(needle: str, haystack: str, label: str) -> None:
    if needle not in haystack:
        pytest.fail(f"{label}: {needle!r} not found in {haystack!r}")


def expect_not_in(needle: str, haystack: str, label: str) -> None:
    if needle in haystack:
        pytest.fail(f"{label}: {needle!r} found in {haystack!r}")


def expect_at_most(actual: float, limit: float, label: str) -> None:
    if actual > limit:
        pytest.fail(f"{label}: {actual!r} is above {limit!r}")


def expect_at_least(actual: float, limit: float, label: str) -> None:
    if actual < limit:
        pytest.fail(f"{label}: {actual!r} is below {limit!r}")


def write_pin(tmp_path: Path, sha: str = PAYLOAD_SHA, version: str = "1.0.92") -> Path:
    pin = tmp_path / "pin.json"
    pin.write_text(json.dumps({"version": version, "sha256": {PLATFORM: sha}}), encoding="utf-8")
    return pin


def leftovers(dest: Path) -> list[str]:
    return sorted(p.name for p in dest.iterdir()) if dest.exists() else []


class FakeTime:
    """A clock that only moves when ``sleep`` runs, and records every wait."""

    def __init__(self, extra_per_sleep: float = 0.0) -> None:
        self._now = 0.0
        self._extra_per_sleep = extra_per_sleep
        self._waits: list[float] = []

    @property
    def waits(self) -> list[float]:
        return self._waits

    def sleep(self, seconds: float) -> None:
        self._waits.append(seconds)
        self._now += seconds + self._extra_per_sleep

    def monotonic(self) -> float:
        return self._now


def install_fake_time(monkeypatch: pytest.MonkeyPatch, extra_per_sleep: float = 0.0) -> FakeTime:
    fake = FakeTime(extra_per_sleep)
    monkeypatch.setattr(installer.net, "sleep", fake.sleep)
    monkeypatch.setattr(installer.net, "monotonic", fake.monotonic)
    return fake


class FakeResponse:
    """In-memory response with ``read``, ``geturl``, ``getheader``, and context-manager support."""

    def __init__(
        self,
        body: bytes,
        final_url: str = GOOD_URL,
        read_error: BaseException | None = None,
        content_length: str | None = None,
    ) -> None:
        self._stream = io.BytesIO(body)
        self._final_url = final_url
        self._read_error = read_error
        self._content_length = content_length

    def getheader(self, name: str, /) -> str | None:
        return self._content_length if name.lower() == "content-length" else None

    def read(self, size: int = -1, /) -> bytes:
        if self._read_error is not None:
            raise self._read_error
        return self._stream.read(size)

    def geturl(self) -> str:
        return self._final_url

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self._stream.close()


class FullDiskHandle:
    """A writable handle whose every write fails with ``ENOSPC``."""

    def __init__(self) -> None:
        self._error = OSError(errno.ENOSPC, "No space left on device")
        self._closed = False

    def write(self, _data: bytes) -> int:
        raise self._error

    def flush(self) -> None:
        raise self._error

    def close(self) -> None:
        self._closed = True

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        """Nothing to release: the handle holds no file."""


class FailingCloseHandle(io.BytesIO):
    """An in-memory handle whose close fails once with ``EIO``, then counts as closed."""

    def close(self) -> None:
        if self.closed:
            return
        super().close()
        raise OSError(errno.EIO, "Input/output error")


class BrokenHandle:
    """A handle whose ``close`` always fails, and whose ``flush`` fails on request.

    CPython keeps buffered data after a failed flush, so the close that follows fails too.
    """

    def __init__(self, *, fail_flush: bool) -> None:
        self._fail_flush = fail_flush
        self._written = 0
        self._close_error = OSError(errno.EIO, "Input/output error")

    def write(self, data: bytes) -> int:
        self._written += len(data)
        return len(data)

    def flush(self) -> None:
        if self._fail_flush:
            raise OSError(errno.ENOSPC, "No space left on device")

    def close(self) -> None:
        raise self._close_error

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()


class Seam:
    """Stands in for ``open_url``: one canned result per call, the last one repeats."""

    def __init__(self, results: list[FakeResponse | BaseException]) -> None:
        self._results = list(results)
        self._calls: list[tuple[str, float]] = []

    @property
    def calls(self) -> list[tuple[str, float]]:
        return self._calls

    def __call__(self, url: str, timeout: float, _deadline: float) -> FakeResponse:
        self._calls.append((url, timeout))
        result = self._results[min(len(self._calls), len(self._results)) - 1]
        match result:
            case BaseException() as error:
                raise error
            case FakeResponse() as response:
                return response


def run_main(
    monkeypatch: pytest.MonkeyPatch, seam: Seam, pin: Path, dest: Path, *extra: str
) -> int:
    monkeypatch.setattr(installer.net, "open_url", seam)
    return installer.main(["--pin", str(pin), "--dest", str(dest), *extra])
