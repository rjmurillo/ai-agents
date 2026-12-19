"""Tests for the shared atomic write of the harness and the forge."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from evals.workflow_value.forge.atomic import atomic_write
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from pathlib import Path


def test_the_write_creates_a_file_and_leaves_no_temp_file(tmp_path: Path) -> None:
    target = tmp_path / "a.json"
    atomic_write(target, "one")
    verify_equal(target.read_text(encoding="utf-8"), "one")
    verify_equal([p.name for p in tmp_path.iterdir()], ["a.json"])


def test_the_write_replaces_an_old_file_whole(tmp_path: Path) -> None:
    target = tmp_path / "a.json"
    target.write_text("old old old", encoding="utf-8")
    atomic_write(target, "new")
    verify_equal(target.read_text(encoding="utf-8"), "new")


def test_a_missing_folder_raises_and_creates_nothing(tmp_path: Path) -> None:
    with pytest.raises(OSError, match="missing"):
        atomic_write(tmp_path / "missing" / "a.json", "x")
    verify_equal(list(tmp_path.iterdir()), [])
