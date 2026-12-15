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
    FailingCloseHandle,
    FakeResponse,
    FakeTime,
    FullDiskHandle,
    Seam,
    expect_equal,
    expect_in,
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
