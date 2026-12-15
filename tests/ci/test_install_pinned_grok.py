"""Tests for the pinned Grok CLI installer.

Every test replaces the network seam ``_open_url`` with an in-memory fake, so
no request leaves the machine. Each test drives ``main(argv)`` and asserts its
return value, which is the exit code the CI step sees.
"""

from __future__ import annotations

import hashlib
import io
import json
import urllib.error
from email.message import Message
from pathlib import Path
from typing import Any

import pytest

from scripts.ci import install_pinned_grok as installer

REPO_ROOT = Path(__file__).resolve().parents[2]
PLATFORM = "linux-x86_64"
PAYLOAD = b"fake grok binary " * 100
PAYLOAD_SHA = hashlib.sha256(PAYLOAD).hexdigest()
GOOD_URL = "https://x.ai/cli/grok-1.0.92-linux-x86_64"


class FakeResponse:
    """In-memory response with ``read``, ``geturl``, and context-manager support."""

    def __init__(self, body: bytes, final_url: str = GOOD_URL) -> None:
        self._stream = io.BytesIO(body)
        self._final_url = final_url

    def read(self, size: int = -1) -> bytes:
        return self._stream.read(size)

    def geturl(self) -> str:
        return self._final_url

    def __enter__(self) -> FakeResponse:
        return self

    def __exit__(self, *_exc: object) -> None:
        return None


class Seam:
    """Records calls to the network seam and returns or raises a canned result."""

    def __init__(self, result: Any = None) -> None:
        self.result = result
        self.calls: list[tuple[str, float]] = []

    def __call__(self, url: str, timeout: float) -> Any:
        self.calls.append((url, timeout))
        if isinstance(self.result, BaseException):
            raise self.result
        return self.result


def _write_pin(tmp_path: Path, sha: str = PAYLOAD_SHA, version: str = "1.0.92") -> Path:
    pin = tmp_path / "pin.json"
    pin.write_text(json.dumps({"version": version, "sha256": {PLATFORM: sha}}), encoding="utf-8")
    return pin


def _install(
    monkeypatch: pytest.MonkeyPatch, seam: Seam, pin: Path, dest: Path, *extra: str
) -> int:
    monkeypatch.setattr(installer, "_open_url", seam)
    return installer.main(["--pin", str(pin), "--dest", str(dest), *extra])


def _leftovers(dest: Path) -> list[str]:
    return sorted(p.name for p in dest.iterdir()) if dest.exists() else []


def test_success_installs_executable_and_prints_hash(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    seam = Seam(FakeResponse(PAYLOAD))
    dest = tmp_path / "bin"
    code = _install(monkeypatch, seam, _write_pin(tmp_path), dest)
    assert code == 0
    target = dest / "grok"
    assert target.read_bytes() == PAYLOAD
    assert target.stat().st_mode & 0o100
    assert _leftovers(dest) == ["grok"]
    out = capsys.readouterr().out
    assert PAYLOAD_SHA in out
    assert "1.0.92" in out
    assert str(len(PAYLOAD)) in out
    assert seam.calls == [(GOOD_URL, installer.SOCKET_TIMEOUT_SECONDS)]


def test_hash_mismatch_exits_1_and_leaves_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    dest = tmp_path / "bin"
    code = _install(monkeypatch, Seam(FakeResponse(b"tampered")), _write_pin(tmp_path), dest)
    assert code == 1
    assert _leftovers(dest) == []
    err = capsys.readouterr().err
    assert PAYLOAD_SHA in err
    assert hashlib.sha256(b"tampered").hexdigest() in err


def test_success_replaces_existing_grok(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    dest = tmp_path / "bin"
    dest.mkdir()
    (dest / "grok").write_bytes(b"old")
    code = _install(monkeypatch, Seam(FakeResponse(PAYLOAD)), _write_pin(tmp_path), dest)
    assert code == 0
    assert (dest / "grok").read_bytes() == PAYLOAD


def test_mismatch_leaves_existing_grok_untouched(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    dest = tmp_path / "bin"
    dest.mkdir()
    (dest / "grok").write_bytes(b"old")
    code = _install(monkeypatch, Seam(FakeResponse(b"tampered")), _write_pin(tmp_path), dest)
    assert code == 1
    assert (dest / "grok").read_bytes() == b"old"
    assert _leftovers(dest) == ["grok"]


@pytest.mark.parametrize(
    "content",
    [
        "not json {",
        "[1, 2]",
        json.dumps({"version": "1.0", "sha256": {PLATFORM: PAYLOAD_SHA}}),
        json.dumps({"version": "1.0.92; rm", "sha256": {PLATFORM: PAYLOAD_SHA}}),
        json.dumps({"sha256": {PLATFORM: PAYLOAD_SHA}}),
        json.dumps({"version": "1.0.92"}),
        json.dumps({"version": "1.0.92", "sha256": [PAYLOAD_SHA]}),
        json.dumps({"version": "1.0.92", "sha256": {"darwin-arm64": PAYLOAD_SHA}}),
        json.dumps({"version": "1.0.92", "sha256": {PLATFORM: PAYLOAD_SHA[:63]}}),
        json.dumps({"version": "1.0.92", "sha256": {PLATFORM: PAYLOAD_SHA.upper()}}),
        json.dumps({"version": "1.0.92", "sha256": {PLATFORM: 7}}),
    ],
)
def test_bad_pin_exits_2_without_network(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, content: str
) -> None:
    pin = tmp_path / "pin.json"
    pin.write_text(content, encoding="utf-8")
    seam = Seam(FakeResponse(PAYLOAD))
    code = _install(monkeypatch, seam, pin, tmp_path / "bin")
    assert code == 2
    assert seam.calls == []


def test_missing_pin_file_exits_2(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    seam = Seam(FakeResponse(PAYLOAD))
    code = _install(monkeypatch, seam, tmp_path / "absent.json", tmp_path / "bin")
    assert code == 2
    assert seam.calls == []


@pytest.mark.parametrize(
    "platform", ["darwin-arm64", "linux/x86_64", "../linux-x86_64", "UPPER-CASE"]
)
def test_bad_platform_exits_2_without_network(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, platform: str
) -> None:
    seam = Seam(FakeResponse(PAYLOAD))
    code = _install(
        monkeypatch, seam, _write_pin(tmp_path), tmp_path / "bin", "--platform", platform
    )
    assert code == 2
    assert seam.calls == []


def test_unusable_dest_exits_2(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    blocker = tmp_path / "file"
    blocker.write_bytes(b"x")
    seam = Seam(FakeResponse(PAYLOAD))
    code = _install(monkeypatch, seam, _write_pin(tmp_path), blocker / "bin")
    assert code == 2
    assert seam.calls == []


@pytest.mark.parametrize(
    "error",
    [
        urllib.error.URLError("dns failure"),
        urllib.error.HTTPError(GOOD_URL, 404, "Not Found", Message(), None),
        TimeoutError("timed out"),
        ConnectionResetError("reset"),
    ],
)
def test_network_failures_exit_3(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, error: BaseException
) -> None:
    dest = tmp_path / "bin"
    code = _install(monkeypatch, Seam(error), _write_pin(tmp_path), dest)
    assert code == 3
    assert _leftovers(dest) == []


def test_read_timeout_midstream_exits_3(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    class Stalling(FakeResponse):
        def read(self, size: int = -1) -> bytes:
            raise TimeoutError("stalled")

    dest = tmp_path / "bin"
    code = _install(monkeypatch, Seam(Stalling(b"")), _write_pin(tmp_path), dest)
    assert code == 3
    assert _leftovers(dest) == []


def test_redirect_to_http_exits_3(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    dest = tmp_path / "bin"
    response = FakeResponse(PAYLOAD, final_url="http://x.ai/cli/grok")
    code = _install(monkeypatch, Seam(response), _write_pin(tmp_path), dest)
    assert code == 3
    assert _leftovers(dest) == []


def test_size_cap_exceeded_exits_3(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(installer, "MAX_BYTES", 10)
    dest = tmp_path / "bin"
    code = _install(monkeypatch, Seam(FakeResponse(PAYLOAD)), _write_pin(tmp_path), dest)
    assert code == 3
    assert _leftovers(dest) == []


def test_deadline_exceeded_exits_3(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(installer, "DEADLINE_SECONDS", -1)
    dest = tmp_path / "bin"
    code = _install(monkeypatch, Seam(FakeResponse(PAYLOAD)), _write_pin(tmp_path), dest)
    assert code == 3
    assert _leftovers(dest) == []


def test_repository_pin_file_is_valid() -> None:
    pin = installer.load_pin(REPO_ROOT / installer.DEFAULT_PIN, installer.DEFAULT_PLATFORM)
    assert pin.version == "1.0.92"
    assert pin.url == GOOD_URL
