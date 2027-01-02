"""Tests for scripts/ci/install_pinned_tools.py. No test opens a network connection."""

from __future__ import annotations

import hashlib
import http.client
import io
import platform
import re
import tarfile
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts.ci import install_pinned_tools as installer
from tests.lib.expectations import expect, expect_equal, expect_in

REPO_ROOT = Path(__file__).resolve().parents[2]
BODY = b"#!/bin/sh\necho 1.2.3\n"


def _archive(members: dict[str, bytes], *, link: str | None = None) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as bundle:
        for name, content in members.items():
            info = tarfile.TarInfo(name)
            info.size = len(content)
            bundle.addfile(info, io.BytesIO(content))
        if link is not None:
            info = tarfile.TarInfo(link)
            info.type = tarfile.DIRTYPE
            bundle.addfile(info)
    return buffer.getvalue()


def _use(monkeypatch, archive: bytes, *, digest: str | None = None) -> list[str]:
    """Serve ``archive`` as the only pinned tool.

    Returns:
        The URLs that the installer reads, in order.
    """
    pin = installer.Pin(
        version="1.2.3",
        url="https://example.test/{version}/{arch}.tar.gz",
        version_argument="version",
        archives={"x86_64": ("amd64", digest or hashlib.sha256(archive).hexdigest())},
    )
    fetched: list[str] = []

    def serve(url: str) -> bytes:
        fetched.append(url)
        return archive

    monkeypatch.setattr(installer, "PINS", {"hooktool": pin})
    monkeypatch.setattr(platform, "machine", lambda: "x86_64")
    monkeypatch.setattr(installer, "fetch", serve)
    monkeypatch.delenv("GITHUB_PATH", raising=False)
    return fetched


def test_a_matching_archive_installs_an_executable_and_exports_the_path(
    tmp_path, monkeypatch
) -> None:
    fetched = _use(monkeypatch, _archive({"README.md": b"no", "hooktool": BODY}))
    path_file = tmp_path / "github_path"
    monkeypatch.setenv("GITHUB_PATH", str(path_file))
    bin_dir = tmp_path / "bin"

    expect_equal(installer.main(["--bin-dir", str(bin_dir)]), 0)

    expect_equal(fetched, ["https://example.test/1.2.3/amd64.tar.gz"])
    expect_equal([entry.name for entry in bin_dir.iterdir()], ["hooktool"])
    expect_equal((bin_dir / "hooktool").read_bytes(), BODY)
    expect_equal((bin_dir / "hooktool").stat().st_mode & 0o777, 0o755)
    expect_equal(path_file.read_text(encoding="utf-8"), f"{bin_dir}\n")


def test_a_tool_at_the_pinned_version_is_not_downloaded_again(tmp_path, monkeypatch) -> None:
    fetched = _use(monkeypatch, _archive({"hooktool": BODY}))
    monkeypatch.setenv("PATH", f"{tmp_path}:/usr/bin:/bin")

    expect_equal(installer.main(["--bin-dir", str(tmp_path)]), 0)
    expect_equal(installer.main(["--bin-dir", str(tmp_path)]), 0)

    expect_equal(len(fetched), 1)


def test_a_tool_at_another_version_is_replaced(tmp_path, monkeypatch) -> None:
    fetched = _use(monkeypatch, _archive({"hooktool": BODY}))
    monkeypatch.setenv("PATH", f"{tmp_path}:/usr/bin:/bin")
    old = tmp_path / "hooktool"
    old.write_text("#!/bin/sh\necho 1.2.30\n", encoding="utf-8")
    old.chmod(0o755)

    expect_equal(installer.main(["--bin-dir", str(tmp_path)]), 0)

    expect_equal(len(fetched), 1)
    expect_equal(old.read_bytes(), BODY)


@pytest.mark.parametrize(
    ("served", "message"),
    [
        pytest.param((_archive({"hooktool": BODY}), "0" * 64), "the pin is", id="wrong-digest"),
        pytest.param((_archive({"other": BODY}), None), "no file named", id="no-such-member"),
        pytest.param((_archive({}, link="hooktool"), None), "no file named", id="a-directory"),
        pytest.param((b"not an archive", None), "ERROR:", id="not-an-archive"),
    ],
)
def test_a_bad_archive_installs_nothing(tmp_path, monkeypatch, capsys, served, message) -> None:
    archive, digest = served
    _use(monkeypatch, archive, digest=digest)
    bin_dir = tmp_path / "bin"

    status = installer.main(["--bin-dir", str(bin_dir)])

    expect(status == 2, f"exit {status}")

    expect_in(message, capsys.readouterr().err)
    expect(not bin_dir.exists(), "the installer made the directory")


def test_an_oversized_download_is_refused(tmp_path, monkeypatch, capsys) -> None:
    _use(monkeypatch, _archive({"hooktool": BODY}))
    monkeypatch.setattr(installer, "MAX_ARCHIVE_BYTES", 8)

    expect_equal(installer.main(["--bin-dir", str(tmp_path / "bin")]), 2)

    expect_in("larger than 8 bytes", capsys.readouterr().err)


def test_an_unpinned_machine_and_an_unknown_tool_are_config_errors(
    tmp_path, monkeypatch, capsys
) -> None:
    fetched = _use(monkeypatch, _archive({"hooktool": BODY}))
    monkeypatch.setattr(platform, "machine", lambda: "riscv64")

    expect_equal(installer.main(["--bin-dir", str(tmp_path)]), 2)
    expect_in("riscv64", capsys.readouterr().err)
    expect_equal(installer.main(["nope", "--bin-dir", str(tmp_path)]), 2)
    expect_in("no pin for nope", capsys.readouterr().err)
    expect_equal(fetched, [])


def _serve(monkeypatch, body: io.BytesIO, headers: dict[str, str]) -> None:
    """Answer each request with ``body`` and ``headers``."""
    response = SimpleNamespace(headers=headers, read=body.read)
    opener = SimpleNamespace(open=lambda _url, **_options: nullcontext(response))
    monkeypatch.setattr(installer, "_https_opener", lambda: opener)


@pytest.mark.parametrize(("failures", "status"), [(2, 0), (3, 3)])
def test_a_failed_download_is_retried_a_fixed_number_of_times(
    tmp_path, monkeypatch, failures, status
) -> None:
    archive = _archive({"hooktool": BODY})
    _use(monkeypatch, archive)
    attempts: list[str] = []

    def flaky(url: str) -> bytes:
        attempts.append(url)
        if len(attempts) <= failures:
            raise ConnectionResetError
        return archive

    monkeypatch.setattr(installer, "fetch", flaky)
    monkeypatch.setattr(installer, "RETRY_DELAY_SECONDS", 0)

    expect_equal(installer.main(["--bin-dir", str(tmp_path / "bin")]), status)

    expect_equal(len(attempts), 3)


def test_the_reader_stops_one_byte_past_the_limit_and_refuses_other_schemes(
    tmp_path, monkeypatch
) -> None:
    """The size limit holds for the real reader, and a ``file:`` or ``http:`` URL fails."""
    source = tmp_path / "archive"
    source.write_bytes(b"0123456789")
    for url in (source.as_uri(), "http://example.test/archive"):
        with pytest.raises(OSError, match="unknown url type"):
            installer.fetch(url)

    _serve(monkeypatch, io.BytesIO(source.read_bytes()), {"Content-Length": "10"})
    monkeypatch.setattr(installer, "MAX_ARCHIVE_BYTES", 4)
    expect_equal(installer.fetch("https://example.test/archive"), b"01234")


class _CutChunk(io.BytesIO):
    """A chunked body whose connection closes inside a chunk."""

    def read(self, _size: int | None = -1, /) -> bytes:
        received = b"01"
        raise http.client.IncompleteRead(received)


@pytest.mark.parametrize(
    ("body", "headers", "message"),
    [
        pytest.param(
            io.BytesIO(b"0123"),
            {"Content-Length": "10"},
            "after 4 of 10 bytes",
            id="short-body",
        ),
        pytest.param(_CutChunk(), {}, "IncompleteRead", id="cut-chunk"),
    ],
)
def test_a_body_that_ends_early_is_a_failed_download(monkeypatch, body, headers, message) -> None:
    """A cut download must be retried, and must not reach the digest check."""
    _serve(monkeypatch, body, headers)

    with pytest.raises(OSError, match=message):
        installer.fetch("https://example.test/archive")


def test_every_real_pin_names_both_runner_machines_over_https() -> None:
    for tool, pin in installer.PINS.items():
        expect_equal(sorted(pin.archives), ["aarch64", "x86_64"])
        expect(pin.url.startswith("https://github.com/"), f"{tool}: {pin.url}")
        for _, digest in pin.archives.values():
            expect(re.fullmatch(r"[0-9a-f]{64}", digest) is not None, f"{tool}: {digest}")


def test_the_bootstrap_uses_this_installer_and_holds_no_second_pin() -> None:
    script = (REPO_ROOT / "scripts" / "bootstrap-vm.sh").read_text(encoding="utf-8")

    expect_in("scripts/ci/install_pinned_tools.py", script)
    for pin in installer.PINS.values():
        for _, digest in pin.archives.values():
            expect(digest not in script, f"{digest} is pinned in two files")
