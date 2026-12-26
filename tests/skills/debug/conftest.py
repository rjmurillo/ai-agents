"""A small git repository with a check that fails."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from tests.skills.debug.support import BROKEN, git

if TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    (root / "check.py").write_text(BROKEN, encoding="utf-8")
    (root / ".gitignore").write_text(".project-toolkit/\n", encoding="utf-8")
    git(root, "init", "-q", "-b", "main")
    git(root, "config", "user.name", "Test")
    git(root, "config", "user.email", "test@example.invalid")
    git(root, "add", ".")
    git(root, "commit", "-q", "-m", "seed")
    return root
