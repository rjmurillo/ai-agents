"""Tests for evals/workflow_value/forge/archive.py: the checked tar extraction."""

from __future__ import annotations

import io
import sys
import tarfile
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value.forge import archive
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from pathlib import Path


def _tar(path: Path, files: dict[str, str], links: dict[str, str] | None = None) -> Path:
    with tarfile.open(path, "w") as tar:
        for name, text in files.items():
            data = text.encode()
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
        for name, target in (links or {}).items():
            info = tarfile.TarInfo(name)
            info.type = tarfile.SYMTYPE
            info.linkname = target
            tar.addfile(info)
    return path


def test_extract_writes_files_and_folders_inside_the_destination(tmp_path: Path) -> None:
    source = _tar(tmp_path / "a.tar", {"pkg/mod.py": "x = 1\n", "README.md": "hi\n"})
    dest = tmp_path / "out"
    archive.extract(source, dest)
    verify_equal((dest / "pkg" / "mod.py").read_text(encoding="utf-8"), "x = 1\n")
    verify_equal(sorted(p.name for p in dest.iterdir()), ["README.md", "pkg"])


@pytest.mark.parametrize("name", ["../evil.txt", "pkg/../../evil.txt", "/abs/evil.txt"])
def test_extract_refuses_a_member_name_outside_the_destination(tmp_path: Path, name: str) -> None:
    source = _tar(tmp_path / "a.tar", {"ok.txt": "ok\n", name: "bad\n"})
    dest = tmp_path / "box" / "out"
    with pytest.raises(tarfile.TarError, match="outside the destination"):
        archive.extract(source, dest)
    verify(not dest.exists(), "nothing is written when one member fails the check")
    verify(not (tmp_path / "box" / "evil.txt").exists(), "a file left the destination")
    verify(not (tmp_path / "evil.txt").exists(), "a file left the destination")


@pytest.mark.skipif(sys.platform == "win32", reason="the archive holds a symlink")
def test_extract_refuses_a_link_that_leaves_the_destination(tmp_path: Path) -> None:
    source = _tar(tmp_path / "a.tar", {}, {"escape": "../../outside"})
    with pytest.raises(tarfile.TarError):
        archive.extract(source, tmp_path / "box" / "out")
    verify(not (tmp_path / "box" / "out" / "escape").is_symlink(), "the link was written")


def test_extract_refuses_a_file_that_is_not_a_tar(tmp_path: Path) -> None:
    bad = tmp_path / "bad.tar"
    bad.write_text("not a tar", encoding="utf-8")
    with pytest.raises(tarfile.TarError):
        archive.extract(bad, tmp_path / "out")


def test_checked_members_returns_every_member_of_a_safe_archive(tmp_path: Path) -> None:
    source = _tar(tmp_path / "a.tar", {"a.txt": "a", "d/b.txt": "b"})
    with tarfile.open(source) as tar:
        names = [member.name for member in archive.checked_members(tar, tmp_path / "out")]
    verify_equal(names, ["a.txt", "d/b.txt"])
