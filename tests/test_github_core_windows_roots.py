"""Root bases whose meaning differs between Windows and POSIX (issue #8548)."""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.github_core.validation import is_safe_file_path
from tests.lib.expectations import expect, expect_equal

pytestmark = pytest.mark.windows_path


@pytest.fixture
def child(tmp_path: Path) -> Path:
    path = tmp_path / "file.txt"
    path.touch()
    return path


def test_a_written_root_contains_a_file_on_it(child: Path):
    expect(is_safe_file_path(str(child), child.resolve().anchor), "the root was refused")


def test_a_drive_without_a_root_is_refused_at_the_drive_root(
    child: Path, monkeypatch: pytest.MonkeyPatch
):
    # "C:" means the current directory of drive C, so it is not a written root.
    # On POSIX the drive is empty, which is the blank base.
    root = Path(child.resolve().anchor)
    monkeypatch.chdir(root)

    expect_equal(Path(root.drive).resolve(), root)
    expect(not is_safe_file_path(str(child), root.drive), "a bare drive was accepted")


@pytest.mark.parametrize("path", ["\\\\server_evil\\share\\x", "\\\\server\\share\\x"])
def test_a_bare_unc_host_contains_nothing(path: str):
    expect(not is_safe_file_path(path, "\\\\server"), "a bare UNC host was accepted")
