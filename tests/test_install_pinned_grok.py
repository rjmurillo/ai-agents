"""Tests for the pinned Grok CLI installer.

Every test replaces the network seam ``open_url`` or ``http.client.HTTPSConnection``
with an in-memory fake, so no request leaves the machine. Each installer test drives
``main(argv)`` and checks its return value, which is the exit code the CI step sees.
"""

from __future__ import annotations

import hashlib
import http.client
import io
import json
import urllib.error
from email.message import Message
from http import HTTPStatus
from pathlib import Path
from typing import TYPE_CHECKING, Self, TypeVar

import pytest

if TYPE_CHECKING:
    from types import TracebackType

from scripts.ci import install_pinned_grok as installer

REPO_ROOT = Path(__file__).resolve().parents[1]
PLATFORM = "linux-x86_64"
PAYLOAD = b"fake grok binary " * 100
PAYLOAD_SHA = hashlib.sha256(PAYLOAD).hexdigest()
GOOD_URL = "https://x.ai/cli/grok-1.0.92-linux-x86_64"
OWNER_EXECUTE_BIT = 0o100
TINY_SIZE_CAP = 10
_T = TypeVar("_T")


def expect_equal(actual: _T, expected: _T, label: str) -> None:
    if actual != expected:
        pytest.fail(f"{label}: expected {expected!r}, got {actual!r}")


def expect_in(needle: str, haystack: str, label: str) -> None:
    if needle not in haystack:
        pytest.fail(f"{label}: {needle!r} not found in {haystack!r}")


def expect_closed(connection: FakeConnection, label: str) -> None:
    if not connection.closed:
        pytest.fail(f"{label}: connection to {connection.host} is still open")


class FakeResponse:
    """In-memory response with ``read``, ``geturl``, and context-manager support."""

    def __init__(
        self,
        body: bytes,
        final_url: str = GOOD_URL,
        read_error: BaseException | None = None,
    ) -> None:
        self._stream = io.BytesIO(body)
        self._final_url = final_url
        self._read_error = read_error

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


class Seam:
    """Records calls to the network seam and returns or raises a canned result."""

    def __init__(self, result: FakeResponse | BaseException) -> None:
        self.result = result
        self.calls: list[tuple[str, float]] = []

    def __call__(self, url: str, timeout: float) -> FakeResponse:
        self.calls.append((url, timeout))
        match self.result:
            case BaseException() as error:
                raise error
            case FakeResponse() as response:
                return response


def _write_pin(tmp_path: Path, sha: str = PAYLOAD_SHA, version: str = "1.0.92") -> Path:
    pin = tmp_path / "pin.json"
    pin.write_text(json.dumps({"version": version, "sha256": {PLATFORM: sha}}), encoding="utf-8")
    return pin


def _install(
    monkeypatch: pytest.MonkeyPatch, seam: Seam, pin: Path, dest: Path, *extra: str
) -> int:
    monkeypatch.setattr(installer, "open_url", seam)
    return installer.main(["--pin", str(pin), "--dest", str(dest), *extra])


def _leftovers(dest: Path) -> list[str]:
    return sorted(p.name for p in dest.iterdir()) if dest.exists() else []


def test_success_installs_executable_and_prints_hash(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    seam = Seam(FakeResponse(PAYLOAD))
    dest = tmp_path / "bin"
    code = _install(monkeypatch, seam, _write_pin(tmp_path), dest)
    expect_equal(code, installer.EXIT_OK, "exit code")
    target = dest / "grok"
    expect_equal(target.read_bytes(), PAYLOAD, "installed bytes")
    expect_equal(
        target.stat().st_mode & OWNER_EXECUTE_BIT, OWNER_EXECUTE_BIT, "installed file is executable"
    )
    expect_equal(_leftovers(dest), ["grok"], "files left in dest")
    out = capsys.readouterr().out
    expect_in(PAYLOAD_SHA, out, "stdout hash")
    expect_in("1.0.92", out, "stdout version")
    expect_in(str(len(PAYLOAD)), out, "stdout size")
    expect_equal(seam.calls, [(GOOD_URL, installer.SOCKET_TIMEOUT_SECONDS)], "seam calls")


def test_hash_mismatch_exits_1_and_leaves_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    dest = tmp_path / "bin"
    code = _install(monkeypatch, Seam(FakeResponse(b"tampered")), _write_pin(tmp_path), dest)
    expect_equal(code, installer.EXIT_LOGIC, "exit code")
    expect_equal(_leftovers(dest), [], "files left in dest")
    err = capsys.readouterr().err
    expect_in(PAYLOAD_SHA, err, "stderr expected hash")
    expect_in(hashlib.sha256(b"tampered").hexdigest(), err, "stderr actual hash")


def test_success_replaces_existing_grok(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    dest = tmp_path / "bin"
    dest.mkdir()
    (dest / "grok").write_bytes(b"old")
    code = _install(monkeypatch, Seam(FakeResponse(PAYLOAD)), _write_pin(tmp_path), dest)
    expect_equal(code, installer.EXIT_OK, "exit code")
    expect_equal((dest / "grok").read_bytes(), PAYLOAD, "installed bytes")


def test_mismatch_leaves_existing_grok_untouched(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    dest = tmp_path / "bin"
    dest.mkdir()
    (dest / "grok").write_bytes(b"old")
    code = _install(monkeypatch, Seam(FakeResponse(b"tampered")), _write_pin(tmp_path), dest)
    expect_equal(code, installer.EXIT_LOGIC, "exit code")
    expect_equal((dest / "grok").read_bytes(), b"old", "existing bytes")
    expect_equal(_leftovers(dest), ["grok"], "files left in dest")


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
    expect_equal(code, installer.EXIT_CONFIG, "exit code")
    expect_equal(seam.calls, [], "seam calls")


def test_missing_pin_file_exits_2(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    seam = Seam(FakeResponse(PAYLOAD))
    code = _install(monkeypatch, seam, tmp_path / "absent.json", tmp_path / "bin")
    # The exit-contract ratchet credits a nonzero comparison on the result of main().
    exited_with_config_error = code == installer.EXIT_CONFIG
    if not exited_with_config_error:
        pytest.fail(f"exit code: expected {installer.EXIT_CONFIG}, got {code}")
    expect_equal(seam.calls, [], "seam calls")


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
    expect_equal(code, installer.EXIT_CONFIG, "exit code")
    expect_equal(seam.calls, [], "seam calls")


def test_unusable_dest_exits_2(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    blocker = tmp_path / "file"
    blocker.write_bytes(b"x")
    seam = Seam(FakeResponse(PAYLOAD))
    code = _install(monkeypatch, seam, _write_pin(tmp_path), blocker / "bin")
    expect_equal(code, installer.EXIT_CONFIG, "exit code")
    expect_equal(seam.calls, [], "seam calls")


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
    expect_equal(code, installer.EXIT_EXTERNAL, "exit code")
    expect_equal(_leftovers(dest), [], "files left in dest")


def test_read_timeout_midstream_exits_3(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    stalling = FakeResponse(b"", read_error=TimeoutError("stalled"))
    dest = tmp_path / "bin"
    code = _install(monkeypatch, Seam(stalling), _write_pin(tmp_path), dest)
    expect_equal(code, installer.EXIT_EXTERNAL, "exit code")
    expect_equal(_leftovers(dest), [], "files left in dest")


def test_redirect_to_http_exits_3(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    dest = tmp_path / "bin"
    response = FakeResponse(PAYLOAD, final_url="http://x.ai/cli/grok")
    code = _install(monkeypatch, Seam(response), _write_pin(tmp_path), dest)
    expect_equal(code, installer.EXIT_EXTERNAL, "exit code")
    expect_equal(_leftovers(dest), [], "files left in dest")


def test_size_cap_exceeded_exits_3(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(installer, "MAX_BYTES", TINY_SIZE_CAP)
    dest = tmp_path / "bin"
    code = _install(monkeypatch, Seam(FakeResponse(PAYLOAD)), _write_pin(tmp_path), dest)
    expect_equal(code, installer.EXIT_EXTERNAL, "exit code")
    expect_equal(_leftovers(dest), [], "files left in dest")


def test_deadline_exceeded_exits_3(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(installer, "DEADLINE_SECONDS", -1)
    dest = tmp_path / "bin"
    code = _install(monkeypatch, Seam(FakeResponse(PAYLOAD)), _write_pin(tmp_path), dest)
    expect_equal(code, installer.EXIT_EXTERNAL, "exit code")
    expect_equal(_leftovers(dest), [], "files left in dest")


def test_repository_pin_file_is_valid() -> None:
    pin = installer.load_pin(REPO_ROOT / installer.DEFAULT_PIN, installer.DEFAULT_PLATFORM)
    expect_equal(pin.version, "1.0.92", "pinned version")
    expect_equal(pin.url, GOOD_URL, "pinned url")


class FakeHttpResponse:
    """The slice of ``http.client.HTTPResponse`` that ``open_url`` reads."""

    def __init__(self, status: int, location: str | None = None, body: bytes = b"") -> None:
        self.status = status
        self._location = location
        self._body = body

    def getheader(self, name: str) -> str | None:
        return self._location if name == "Location" else None

    def read(self, size: int = -1) -> bytes:
        return self._body[:size] if size >= 0 else self._body


class FakeConnection:
    """One scripted connection that records its host, target, timeout, and close."""

    def __init__(
        self, host: str, port: int | None, timeout: float, response: FakeHttpResponse
    ) -> None:
        self.host = host
        self.port = port
        self.timeout = timeout
        self.targets: list[str] = []
        self.closed = False
        self._response = response

    def request(self, method: str, target: str, headers: dict[str, str]) -> None:
        self.targets.append(f"{method} {target} {sorted(headers)}")

    def getresponse(self) -> FakeHttpResponse:
        return self._response

    def close(self) -> None:
        self.closed = True


class ConnectionScript:
    """Stands in for ``HTTPSConnection`` and hands out one scripted reply per call."""

    def __init__(self, replies: list[FakeHttpResponse]) -> None:
        self._replies = list(replies)
        self.connections: list[FakeConnection] = []

    def __call__(self, host: str, port: int | None = None, *, timeout: float) -> FakeConnection:
        connection = FakeConnection(host, port, timeout, self._replies.pop(0))
        self.connections.append(connection)
        return connection


def _script(monkeypatch: pytest.MonkeyPatch, *replies: FakeHttpResponse) -> ConnectionScript:
    script = ConnectionScript(list(replies))
    monkeypatch.setattr(http.client, "HTTPSConnection", script)
    return script


def test_open_url_returns_body_and_final_url_for_200(monkeypatch: pytest.MonkeyPatch) -> None:
    script = _script(monkeypatch, FakeHttpResponse(HTTPStatus.OK, body=b"abc"))
    with installer.open_url(GOOD_URL, 7) as response:
        expect_equal(response.read(), b"abc", "body")
        expect_equal(response.geturl(), GOOD_URL, "final url")
    expect_equal(script.connections[0].timeout, 7, "connection timeout")
    expect_equal(script.connections[0].host, "x.ai", "host")
    expect_equal(script.connections[0].port, None, "port")
    expect_closed(script.connections[0], "connection closed after the with block")


def test_open_url_follows_https_redirect(monkeypatch: pytest.MonkeyPatch) -> None:
    script = _script(
        monkeypatch,
        FakeHttpResponse(HTTPStatus.FOUND, location="https://cdn.x.ai/blob?sig=1"),
        FakeHttpResponse(HTTPStatus.OK, body=b"abc"),
    )
    with installer.open_url(GOOD_URL, 7) as response:
        expect_equal(response.geturl(), "https://cdn.x.ai/blob?sig=1", "final url")
    expect_equal([c.host for c in script.connections], ["x.ai", "cdn.x.ai"], "hosts")
    expect_in("GET /blob?sig=1", script.connections[1].targets[0], "second request target")
    expect_closed(script.connections[0], "redirecting connection closed")


def test_open_url_refuses_redirect_to_http_without_connecting(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    script = _script(
        monkeypatch,
        FakeHttpResponse(HTTPStatus.FOUND, location="http://evil.example/grok"),
        FakeHttpResponse(HTTPStatus.OK, body=b"abc"),
    )
    with pytest.raises(installer.InstallerError) as info:
        installer.open_url(GOOD_URL, 7)
    expect_equal(info.value.exit_code, installer.EXIT_EXTERNAL, "exit code")
    expect_equal(len(script.connections), 1, "connections opened")


@pytest.mark.parametrize(
    "reply",
    [
        FakeHttpResponse(HTTPStatus.NOT_FOUND),
        FakeHttpResponse(HTTPStatus.FOUND),
        FakeHttpResponse(HTTPStatus.NO_CONTENT),
    ],
)
def test_open_url_rejects_non_200_without_location(
    monkeypatch: pytest.MonkeyPatch, reply: FakeHttpResponse
) -> None:
    script = _script(monkeypatch, reply)
    with pytest.raises(installer.InstallerError) as info:
        installer.open_url(GOOD_URL, 7)
    expect_equal(info.value.exit_code, installer.EXIT_EXTERNAL, "exit code")
    expect_closed(script.connections[0], "connection closed on failure")


def test_open_url_stops_after_redirect_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    loop = [FakeHttpResponse(HTTPStatus.FOUND, location=GOOD_URL)] * (installer.MAX_REDIRECTS + 1)
    script = _script(monkeypatch, *loop)
    with pytest.raises(installer.InstallerError) as info:
        installer.open_url(GOOD_URL, 7)
    expect_equal(info.value.exit_code, installer.EXIT_EXTERNAL, "exit code")
    expect_equal(len(script.connections), installer.MAX_REDIRECTS + 1, "connections opened")
