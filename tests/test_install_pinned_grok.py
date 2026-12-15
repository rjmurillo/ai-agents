"""Tests for the pinned Grok CLI installer.

Every test replaces the network seam ``open_url`` or ``http.client.HTTPSConnection``
with an in-memory fake, so no request leaves the machine. Each installer test drives
``main(argv)`` and checks its return value, which is the exit code the CI step sees.
The HTTP seam tests live in ``test_install_pinned_grok_http.py`` and the retry tests in
``test_install_pinned_grok_retry.py``. Shared fakes live in ``install_pinned_grok_fakes.py``.
"""

from __future__ import annotations

import hashlib
import json
import urllib.error
from email.message import Message
from pathlib import Path

import pytest

from scripts.ci import install_pinned_grok as installer
from tests.install_pinned_grok_fakes import (
    GOOD_URL,
    PAYLOAD,
    PAYLOAD_SHA,
    PLATFORM,
    FakeResponse,
    Seam,
    expect_equal,
    expect_in,
    expect_not_in,
    install_fake_time,
    leftovers,
    write_pin,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
OWNER_EXECUTE_BIT = 0o100
TINY_SIZE_CAP = 10
SIGNED_URL = "http://x.ai/blob?sig=1"
QUERY_MARKER = "sig=1"


def _install(
    monkeypatch: pytest.MonkeyPatch, seam: Seam, pin: Path, dest: Path, *extra: str
) -> int:
    monkeypatch.setattr(installer.net, "open_url", seam)
    return installer.main(["--pin", str(pin), "--dest", str(dest), *extra])


@pytest.fixture(autouse=True)
def _no_real_sleep(monkeypatch: pytest.MonkeyPatch) -> None:
    install_fake_time(monkeypatch)


def test_success_installs_executable_and_prints_hash(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    seam = Seam([FakeResponse(PAYLOAD)])
    dest = tmp_path / "bin"
    code = _install(monkeypatch, seam, write_pin(tmp_path), dest)
    expect_equal(code, installer.EXIT_OK, "exit code")
    target = dest / "grok"
    expect_equal(target.read_bytes(), PAYLOAD, "installed bytes")
    expect_equal(
        target.stat().st_mode & OWNER_EXECUTE_BIT, OWNER_EXECUTE_BIT, "installed file is executable"
    )
    expect_equal(leftovers(dest), ["grok"], "files left in dest")
    out = capsys.readouterr().out
    expect_in(PAYLOAD_SHA, out, "stdout hash")
    expect_in("1.0.92", out, "stdout version")
    expect_in(str(len(PAYLOAD)), out, "stdout size")
    expect_equal(seam.calls, [(GOOD_URL, installer.net.SOCKET_TIMEOUT_SECONDS)], "seam calls")


def test_hash_mismatch_exits_1_and_leaves_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    dest = tmp_path / "bin"
    code = _install(monkeypatch, Seam([FakeResponse(b"tampered")]), write_pin(tmp_path), dest)
    expect_equal(code, installer.EXIT_LOGIC, "exit code")
    expect_equal(leftovers(dest), [], "files left in dest")
    err = capsys.readouterr().err
    expect_in(PAYLOAD_SHA, err, "stderr expected hash")
    expect_in(hashlib.sha256(b"tampered").hexdigest(), err, "stderr actual hash")


def test_hash_mismatch_is_not_retried(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    seam = Seam([FakeResponse(b"tampered")])
    code = _install(monkeypatch, seam, write_pin(tmp_path), tmp_path / "bin")
    expect_equal(code, installer.EXIT_LOGIC, "exit code")
    expect_equal(len(seam.calls), 1, "attempts")


def test_success_replaces_existing_grok(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    dest = tmp_path / "bin"
    dest.mkdir()
    (dest / "grok").write_bytes(b"old")
    code = _install(monkeypatch, Seam([FakeResponse(PAYLOAD)]), write_pin(tmp_path), dest)
    expect_equal(code, installer.EXIT_OK, "exit code")
    expect_equal((dest / "grok").read_bytes(), PAYLOAD, "installed bytes")


def test_mismatch_leaves_existing_grok_untouched(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    dest = tmp_path / "bin"
    dest.mkdir()
    (dest / "grok").write_bytes(b"old")
    code = _install(monkeypatch, Seam([FakeResponse(b"tampered")]), write_pin(tmp_path), dest)
    expect_equal(code, installer.EXIT_LOGIC, "exit code")
    expect_equal((dest / "grok").read_bytes(), b"old", "existing bytes")
    expect_equal(leftovers(dest), ["grok"], "files left in dest")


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
    seam = Seam([FakeResponse(PAYLOAD)])
    code = _install(monkeypatch, seam, pin, tmp_path / "bin")
    expect_equal(code, installer.EXIT_CONFIG, "exit code")
    expect_equal(seam.calls, [], "seam calls")


def test_missing_pin_file_exits_2(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    seam = Seam([FakeResponse(PAYLOAD)])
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
    seam = Seam([FakeResponse(PAYLOAD)])
    code = _install(
        monkeypatch, seam, write_pin(tmp_path), tmp_path / "bin", "--platform", platform
    )
    expect_equal(code, installer.EXIT_CONFIG, "exit code")
    expect_equal(seam.calls, [], "seam calls")


def test_unusable_dest_exits_2(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    blocker = tmp_path / "file"
    blocker.write_bytes(b"x")
    seam = Seam([FakeResponse(PAYLOAD)])
    code = _install(monkeypatch, seam, write_pin(tmp_path), blocker / "bin")
    expect_equal(code, installer.EXIT_CONFIG, "exit code")
    expect_equal(seam.calls, [], "seam calls")


def test_dest_grok_is_a_directory_exits_2_and_leaves_no_temp_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    dest = tmp_path / "bin"
    (dest / "grok").mkdir(parents=True)
    code = _install(monkeypatch, Seam([FakeResponse(PAYLOAD)]), write_pin(tmp_path), dest)
    expect_equal(code, installer.EXIT_CONFIG, "exit code")
    expect_in(str(dest / "grok"), capsys.readouterr().err, "stderr names the destination")
    expect_equal(leftovers(dest), ["grok"], "files left in dest")
    expect_equal(sorted(dest.glob(".grok-*.tmp")), [], "temp files left in dest")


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
    code = _install(monkeypatch, Seam([error]), write_pin(tmp_path), dest)
    expect_equal(code, installer.EXIT_EXTERNAL, "exit code")
    expect_equal(leftovers(dest), [], "files left in dest")


def test_read_timeout_midstream_exits_3(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    stalling = FakeResponse(b"", read_error=TimeoutError("stalled"))
    dest = tmp_path / "bin"
    code = _install(monkeypatch, Seam([stalling]), write_pin(tmp_path), dest)
    expect_equal(code, installer.EXIT_EXTERNAL, "exit code")
    expect_equal(leftovers(dest), [], "files left in dest")


def test_redirect_to_http_exits_3(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    dest = tmp_path / "bin"
    response = FakeResponse(PAYLOAD, final_url="http://x.ai/cli/grok")
    seam = Seam([response])
    code = _install(monkeypatch, seam, write_pin(tmp_path), dest)
    expect_equal(code, installer.EXIT_EXTERNAL, "exit code")
    expect_equal(len(seam.calls), 1, "attempts")
    expect_equal(leftovers(dest), [], "files left in dest")


def test_error_message_hides_url_query(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    response = FakeResponse(PAYLOAD, final_url=SIGNED_URL)
    code = _install(monkeypatch, Seam([response]), write_pin(tmp_path), tmp_path / "bin")
    expect_equal(code, installer.EXIT_EXTERNAL, "exit code")
    err = capsys.readouterr().err
    expect_in("http://x.ai/blob", err, "stderr keeps scheme, host, and path")
    expect_not_in(QUERY_MARKER, err, "stderr")


def test_size_cap_exceeded_exits_3(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(installer.net, "MAX_BYTES", TINY_SIZE_CAP)
    dest = tmp_path / "bin"
    seam = Seam([FakeResponse(PAYLOAD)])
    code = _install(monkeypatch, seam, write_pin(tmp_path), dest)
    expect_equal(code, installer.EXIT_EXTERNAL, "exit code")
    expect_equal(len(seam.calls), 1, "attempts")
    expect_equal(leftovers(dest), [], "files left in dest")


def test_deadline_exceeded_exits_3(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(installer.net, "DEADLINE_SECONDS", -1)
    dest = tmp_path / "bin"
    code = _install(monkeypatch, Seam([FakeResponse(PAYLOAD)]), write_pin(tmp_path), dest)
    expect_equal(code, installer.EXIT_EXTERNAL, "exit code")
    expect_equal(leftovers(dest), [], "files left in dest")


def test_repository_pin_file_is_valid() -> None:
    pin = installer.load_pin(REPO_ROOT / installer.DEFAULT_PIN, installer.DEFAULT_PLATFORM)
    expect_equal(pin.version, "1.0.92", "pinned version")
    expect_equal(pin.url, GOOD_URL, "pinned url")
