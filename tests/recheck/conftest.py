"""The repository that the recheck tests start from."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.recheck.small_repo import (
    COUNTER,
    RESTART,
    SCHEDULED,
    Repo,
    suite,
)


@pytest.fixture
def repo(tmp_path: Path) -> Repo:
    made = Repo(tmp_path / "repo")
    made.commit(suite(RESTART, SCHEDULED) | {"app/job.py": COUNTER, "README.md": "x"})
    return made
