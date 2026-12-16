"""Tests for local write failures and TLS certificate failures in the pinned Grok installer.

Neither failure may be retried: each test checks one network attempt and no recorded wait.
"""

from __future__ import annotations

import ssl
from typing import TYPE_CHECKING

import pytest

from scripts.ci import install_pinned_grok as installer
from tests.install_pinned_grok_fakes import (
    PAYLOAD,
    BrokenHandle,
    FailingCloseHandle,
    FakeResponse,
    FakeTime,
    FullDiskHandle,
    Seam,
    expect_equal,
    expect_in,
    expect_not_in,
    install_fake_time,
    leftovers,
    run_main,
    write_pin,
)

if TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture
def fake_time(monkeypatch: pytest.MonkeyPatch) -> FakeTime:
    return install_fake_time(monkeypatch)


def test_unopenable_temp_file_exits_2_without_retry(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fake_time: FakeTime,
    capsys: pytest.CaptureFixture[str],
) -> None:
    dest = tmp_path / "bin"
    missing = tmp_path / "no-such-dir" / ".grok-x.tmp"
    monkeypatch.setattr(installer, "_make_temp_file", lambda _dest: missing)
    seam = Seam([FakeResponse(PAYLOAD)])
    code = run_main(monkeypatch, seam, write_pin(tmp_path), dest)
    expect_equal(code, installer.EXIT_CONFIG, "exit code")
    expect_equal(len(seam.calls), 1, "attempts")
    expect_equal(fake_time.waits, [], "waits")
    expect_in(str(missing), capsys.readouterr().err, "stderr names the temp path")
    expect_equal(sorted(dest.glob(".grok-*.tmp")), [], "temp files left in dest")


def test_chunk_write_failure_exits_2_without_retry(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fake_time: FakeTime,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(installer.fetch, "_open_temp", lambda _path: FullDiskHandle())
    dest = tmp_path / "bin"
    seam = Seam([FakeResponse(PAYLOAD)])
    code = run_main(monkeypatch, seam, write_pin(tmp_path), dest)
    expect_equal(code, installer.EXIT_CONFIG, "exit code")
    expect_equal(len(seam.calls), 1, "attempts")
    expect_equal(fake_time.waits, [], "waits")
    expect_in("No space left", capsys.readouterr().err, "stderr reason")
    expect_equal(leftovers(dest), [], "files left in dest")


def test_temp_file_close_failure_exits_2_without_retry(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fake_time: FakeTime,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(installer.fetch, "_open_temp", lambda _path: FailingCloseHandle())
    dest = tmp_path / "bin"
    seam = Seam([FakeResponse(PAYLOAD)])
    code = run_main(monkeypatch, seam, write_pin(tmp_path), dest)
    expect_equal(code, installer.EXIT_CONFIG, "exit code")
    expect_equal(len(seam.calls), 1, "attempts")
    expect_equal(fake_time.waits, [], "waits")
    expect_in("Input/output error", capsys.readouterr().err, "stderr reason")
    expect_equal(leftovers(dest), [], "files left in dest")


@pytest.mark.parametrize("fail_flush", [True, False])
def test_failed_close_after_a_failed_write_exits_2_without_retry(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fake_time: FakeTime,
    capsys: pytest.CaptureFixture[str],
    *,
    fail_flush: bool,
) -> None:
    """A close error, with or without a failed flush before it, is a local failure."""
    monkeypatch.setattr(
        installer.fetch, "_open_temp", lambda _path: BrokenHandle(fail_flush=fail_flush)
    )
    dest = tmp_path / "bin"
    seam = Seam([FakeResponse(PAYLOAD)])
    code = run_main(monkeypatch, seam, write_pin(tmp_path), dest)
    expect_equal(code, installer.EXIT_CONFIG, "exit code")
    expect_equal(len(seam.calls), 1, "attempts")
    expect_equal(fake_time.waits, [], "waits")
    expect_in("cannot write", capsys.readouterr().err, "stderr reason")
    expect_equal(leftovers(dest), [], "files left in dest")


def test_failed_flush_error_stays_the_error_the_caller_sees(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fake_time: FakeTime,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The flush error in flight is reported, not the close error that follows it."""
    monkeypatch.setattr(installer.fetch, "_open_temp", lambda _path: BrokenHandle(fail_flush=True))
    run_main(monkeypatch, Seam([FakeResponse(PAYLOAD)]), write_pin(tmp_path), tmp_path / "bin")
    err = capsys.readouterr().err
    expect_in("No space left", err, "flush reason")
    expect_not_in("Input/output error", err, "close reason hidden")
    expect_equal(fake_time.waits, [], "waits")


def test_transient_network_error_with_a_healthy_handle_is_still_retried(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fake_time: FakeTime
) -> None:
    seam = Seam([ConnectionResetError("reset"), FakeResponse(PAYLOAD)])
    code = run_main(monkeypatch, seam, write_pin(tmp_path), tmp_path / "bin")
    expect_equal(code, installer.EXIT_OK, "exit code")
    expect_equal(len(seam.calls), 2, "attempts")
    expect_equal(len(fake_time.waits), 1, "waits")


def test_certificate_failure_exits_3_without_retry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fake_time: FakeTime
) -> None:
    dest = tmp_path / "bin"
    seam = Seam([ssl.SSLCertVerificationError("certificate verify failed")])
    code = run_main(monkeypatch, seam, write_pin(tmp_path), dest)
    expect_equal(code, installer.EXIT_EXTERNAL, "exit code")
    expect_equal(len(seam.calls), 1, "attempts")
    expect_equal(fake_time.waits, [], "waits")
    expect_equal(leftovers(dest), [], "files left in dest")
