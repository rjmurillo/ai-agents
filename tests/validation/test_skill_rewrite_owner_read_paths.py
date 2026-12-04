"""`read_hash` reads tracked paths with `git ls-tree -z`, so a non-ASCII path counts."""

from __future__ import annotations

import importlib
import sys
from typing import TYPE_CHECKING

import pytest

from tests.validation.skill_rewrite_helpers import _VALIDATION, commit, git, write

if TYPE_CHECKING:
    from pathlib import Path

sys.path.insert(0, str(_VALIDATION))
guard = importlib.import_module("skill_rewrite_owner_read")


def test_a_non_ascii_trust_path_changes_the_trust_hash(tmp_path: Path) -> None:
    git(tmp_path, "init", "-q", "-b", "main")
    git(tmp_path, "config", "user.email", "test@example.com")
    git(tmp_path, "config", "user.name", "Test")
    write(tmp_path, "evals/agents/_trust/cases/oracle/prompt.md", "oracle")
    commit(tmp_path, "base")
    before = guard.read_hash(tmp_path, trust=True)
    write(tmp_path, "evals/agents/_trust/cases/oracle/caf\u00e9.md", "extra")
    commit(tmp_path, "non-ascii trust file")
    after = guard.read_hash(tmp_path, trust=True)
    if after[1] != before[1] + 1 or after[0] == before[0]:
        pytest.fail(f"a non-ASCII trust path left the read at {before}, now {after}")
