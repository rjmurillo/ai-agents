"""Root bases whose meaning differs between Windows and POSIX (issue #8548)."""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.github_core.validation import is_safe_file_path

pytestmark = pytest.mark.windows_path


def test_a_written_root_contains_a_file_on_it(tmp_path: Path):
    child = tmp_path / "file.txt"
    child.touch()

    assert is_safe_file_path(str(child), child.resolve().anchor) is True


def test_a_drive_without_a_root_is_refused_at_the_drive_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """``C:`` means the current directory of drive C, so it is not a written root.

    On POSIX the drive is empty, which is the blank base.
    """
    child = tmp_path / "file.txt"
    child.touch()
    root = Path(child.resolve().anchor)
    monkeypatch.chdir(root)

    assert Path(root.drive).resolve() == root
    assert is_safe_file_path(str(child), root.drive) is False


@pytest.mark.parametrize("path", ["\\\\server_evil\\share\\x", "\\\\server\\share\\x"])
def test_a_bare_unc_host_contains_nothing(path: str):
    assert is_safe_file_path(path, "\\\\server") is False
