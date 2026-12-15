"""Tests for the bounded download retry in the pinned Grok CLI installer.

The ``sleep`` and ``monotonic`` seams are fakes, so no test waits for real.
"""

from __future__ import annotations

from http import HTTPStatus
from typing import TYPE_CHECKING

import pytest

from scripts.ci import install_pinned_grok as installer
from tests.install_pinned_grok_fakes import (
    GOOD_URL,
    PAYLOAD,
    FakeResponse,
    FakeTime,
    Seam,
    expect_at_least,
    expect_at_most,
    expect_equal,
    expect_in,
    install_fake_time,
    leftovers,
    run_main,
    write_pin,
)
from tests.install_pinned_grok_http_fakes import (
    FakeHttpResponse,
    script_connections,
)

if TYPE_CHECKING:
    from pathlib import Path

RETRY_AFTER_SECONDS = 7
HUGE_RETRY_AFTER = "9999"
PARTIAL_BYTES = b"partial"
JITTER_CEILING = 1.0


@pytest.fixture
def fake_time(monkeypatch: pytest.MonkeyPatch) -> FakeTime:
    return install_fake_time(monkeypatch)


class _DropsAfterPartialRead(FakeResponse):
    """Returns some bytes, then resets the connection."""

    def __init__(self) -> None:
        super().__init__(b"")
        self._dropped = False

    def read(self, _size: int = -1, /) -> bytes:
        if self._dropped:
            message = "reset"
            raise ConnectionResetError(message)
        self._dropped = True
        return PARTIAL_BYTES


def _main_with_connections(tmp_path: Path, dest: Path) -> int:
    return installer.main(["--pin", str(write_pin(tmp_path)), "--dest", str(dest)])


def test_one_transient_failure_then_success_installs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fake_time: FakeTime
) -> None:
    seam = Seam([TimeoutError("timed out"), FakeResponse(PAYLOAD)])
    dest = tmp_path / "bin"
    code = run_main(monkeypatch, seam, write_pin(tmp_path), dest)
    expect_equal(code, installer.EXIT_OK, "exit code")
    expect_equal((dest / "grok").read_bytes(), PAYLOAD, "installed bytes")
    expect_equal(len(seam.calls), 2, "attempts")
    expect_equal(len(fake_time.waits), 1, "waits")


def test_retry_prints_one_stderr_line_per_retry(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fake_time: FakeTime,
    capsys: pytest.CaptureFixture[str],
) -> None:
    seam = Seam([ConnectionResetError("reset"), FakeResponse(PAYLOAD)])
    run_main(monkeypatch, seam, write_pin(tmp_path), tmp_path / "bin")
    lines = [line for line in capsys.readouterr().err.splitlines() if line.startswith("retry")]
    expect_equal(len(lines), len(fake_time.waits), "retry lines")
    expect_in(f"retry 1/{installer.net.MAX_ATTEMPTS}", lines[0], "retry line")
    expect_in("reset", lines[0], "retry reason")


def test_transient_failure_on_every_attempt_exits_3_after_max_attempts(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fake_time: FakeTime,
    capsys: pytest.CaptureFixture[str],
) -> None:
    seam = Seam([TimeoutError("timed out")])
    dest = tmp_path / "bin"
    code = run_main(monkeypatch, seam, write_pin(tmp_path), dest)
    expect_equal(code, installer.EXIT_EXTERNAL, "exit code")
    expect_equal(len(seam.calls), installer.net.MAX_ATTEMPTS, "attempts")
    expect_equal(len(fake_time.waits), installer.net.MAX_ATTEMPTS - 1, "waits")
    expect_equal(leftovers(dest), [], "files left in dest")
    expect_in("timed out", capsys.readouterr().err, "last reason")


def test_backoff_doubles_and_jitter_stays_below_one_second(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fake_time: FakeTime
) -> None:
    run_main(monkeypatch, Seam([TimeoutError("t")]), write_pin(tmp_path), tmp_path / "bin")
    for index, wait in enumerate(fake_time.waits):
        base = installer.net.BACKOFF_BASE_SECONDS * 2**index
        expect_at_least(wait, base, f"wait {index} lower bound")
        expect_at_most(wait, base + JITTER_CEILING, f"wait {index} upper bound")


def test_http_404_exits_3_after_one_attempt_without_waiting(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fake_time: FakeTime,
    capsys: pytest.CaptureFixture[str],
) -> None:
    script = script_connections(monkeypatch, FakeHttpResponse(HTTPStatus.NOT_FOUND))
    code = _main_with_connections(tmp_path, tmp_path / "bin")
    expect_equal(code, installer.EXIT_EXTERNAL, "exit code")
    expect_equal(len(script.connections), 1, "attempts")
    expect_equal(fake_time.waits, [], "waits")
    expect_in("HTTP 404", capsys.readouterr().err, "stderr")


def test_http_503_retry_after_sets_a_floor_on_the_wait(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fake_time: FakeTime
) -> None:
    script_connections(
        monkeypatch,
        FakeHttpResponse(HTTPStatus.SERVICE_UNAVAILABLE, retry_after=str(RETRY_AFTER_SECONDS)),
        FakeHttpResponse(HTTPStatus.OK, body=PAYLOAD),
    )
    dest = tmp_path / "bin"
    code = _main_with_connections(tmp_path, dest)
    expect_equal(code, installer.EXIT_OK, "exit code")
    expect_equal(len(fake_time.waits), 1, "waits")
    expect_at_least(fake_time.waits[0], RETRY_AFTER_SECONDS, "wait")


def test_http_503_huge_retry_after_is_capped(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fake_time: FakeTime
) -> None:
    script_connections(
        monkeypatch,
        FakeHttpResponse(HTTPStatus.SERVICE_UNAVAILABLE, retry_after=HUGE_RETRY_AFTER),
        FakeHttpResponse(HTTPStatus.OK, body=PAYLOAD),
    )
    code = _main_with_connections(tmp_path, tmp_path / "bin")
    expect_equal(code, installer.EXIT_OK, "exit code")
    ceiling = (
        installer.net.RETRY_AFTER_CAP_SECONDS + installer.net.BACKOFF_BASE_SECONDS + JITTER_CEILING
    )
    expect_at_most(fake_time.waits[0], ceiling, "wait")
    expect_at_least(fake_time.waits[0], installer.net.RETRY_AFTER_CAP_SECONDS, "wait")


def test_hash_mismatch_exits_1_after_one_attempt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fake_time: FakeTime
) -> None:
    seam = Seam([FakeResponse(b"tampered")])
    code = run_main(monkeypatch, seam, write_pin(tmp_path), tmp_path / "bin")
    expect_equal(code, installer.EXIT_LOGIC, "exit code")
    expect_equal(len(seam.calls), 1, "attempts")
    expect_equal(fake_time.waits, [], "waits")


def test_deadline_passed_before_attempt_two_stops_the_retry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    install_fake_time(monkeypatch, extra_per_sleep=installer.net.DEADLINE_SECONDS + 1)
    seam = Seam([TimeoutError("timed out")])
    dest = tmp_path / "bin"
    code = run_main(monkeypatch, seam, write_pin(tmp_path), dest)
    expect_equal(code, installer.EXIT_EXTERNAL, "exit code")
    expect_equal(len(seam.calls), 1, "attempts")
    expect_equal(leftovers(dest), [], "files left in dest")


def test_wait_is_capped_at_the_time_left(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fake_time: FakeTime
) -> None:
    monkeypatch.setattr(installer.net, "DEADLINE_SECONDS", 1)
    seam = Seam([TimeoutError("timed out")])
    run_main(monkeypatch, seam, write_pin(tmp_path), tmp_path / "bin")
    expect_at_most(fake_time.waits[0], 1, "first wait")


def test_each_attempt_starts_from_byte_zero(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fake_time: FakeTime
) -> None:
    seam = Seam([_DropsAfterPartialRead(), FakeResponse(PAYLOAD)])
    dest = tmp_path / "bin"
    code = run_main(monkeypatch, seam, write_pin(tmp_path), dest)
    expect_equal(code, installer.EXIT_OK, "exit code")
    expect_equal((dest / "grok").read_bytes(), PAYLOAD, "installed bytes")
    expect_equal(len(fake_time.waits), 1, "waits")


def _short_body() -> FakeResponse:
    return FakeResponse(PAYLOAD[:-10], content_length=str(len(PAYLOAD)))


def test_body_shorter_than_content_length_is_retried_then_installs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fake_time: FakeTime
) -> None:
    seam = Seam([_short_body(), FakeResponse(PAYLOAD, content_length=str(len(PAYLOAD)))])
    dest = tmp_path / "bin"
    code = run_main(monkeypatch, seam, write_pin(tmp_path), dest)
    expect_equal(code, installer.EXIT_OK, "exit code")
    expect_equal((dest / "grok").read_bytes(), PAYLOAD, "installed bytes")
    expect_equal(len(seam.calls), 2, "attempts")
    expect_equal(len(fake_time.waits), 1, "waits")


def test_short_body_on_every_attempt_exits_3_not_the_hash_code(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fake_time: FakeTime,
    capsys: pytest.CaptureFixture[str],
) -> None:
    seam = Seam([_short_body(), _short_body(), _short_body()])
    dest = tmp_path / "bin"
    code = run_main(monkeypatch, seam, write_pin(tmp_path), dest)
    expect_equal(code, installer.EXIT_EXTERNAL, "exit code")
    expect_equal(len(seam.calls), installer.net.MAX_ATTEMPTS, "attempts")
    expect_equal(len(fake_time.waits), installer.net.MAX_ATTEMPTS - 1, "waits")
    expect_equal(leftovers(dest), [], "files left in dest")
    expect_in(f"of {len(PAYLOAD)} bytes (Content-Length)", capsys.readouterr().err, "reason")


@pytest.mark.parametrize("header", [None, "", "abc", "-5", "1.5"])
def test_missing_or_non_numeric_content_length_skips_the_check(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fake_time: FakeTime, header: str | None
) -> None:
    seam = Seam([FakeResponse(PAYLOAD, content_length=header)])
    code = run_main(monkeypatch, seam, write_pin(tmp_path), tmp_path / "bin")
    expect_equal(code, installer.EXIT_OK, "exit code")
    expect_equal(len(seam.calls), 1, "attempts")
    expect_equal(fake_time.waits, [], "waits")


def test_exact_content_length_installs_on_the_first_attempt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fake_time: FakeTime
) -> None:
    seam = Seam([FakeResponse(PAYLOAD, content_length=f" {len(PAYLOAD)} ")])
    code = run_main(monkeypatch, seam, write_pin(tmp_path), tmp_path / "bin")
    expect_equal(code, installer.EXIT_OK, "exit code")
    expect_equal(fake_time.waits, [], "waits")


def test_download_prints_one_start_line_without_the_query(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(installer.net, "open_url", Seam([FakeResponse(PAYLOAD)]))
    installer.fetch.download_file(f"{GOOD_URL}?sig=secret", tmp_path / "temp")
    lines = [line for line in capsys.readouterr().err.splitlines() if "downloading" in line]
    expect_equal(lines, [f"downloading {GOOD_URL}"], "start lines")
