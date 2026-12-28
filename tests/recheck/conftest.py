"""The repository that the recheck tests start from."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from tests.recheck.small_repo import (
    COUNTER,
    RESTART,
    SCHEDULED,
    Repo,
    suite,
)

if TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture
def repo(tmp_path: Path) -> Repo:
    made = Repo(tmp_path / "repo")
    made.commit(suite(RESTART, SCHEDULED) | {"app/job.py": COUNTER, "README.md": "x"})
    return made
