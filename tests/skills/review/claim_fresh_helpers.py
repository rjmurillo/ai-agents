"""Shared helpers for the ``claim_fresh_invocation.py`` tests.

pytest-zero-collection: helper module, not a suite.

The tests check values with ``pytest.fail`` helpers instead of bare ``assert``,
and build real git repositories with the ``codeql_repo_fixture`` git helper.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING, TypeVar

import pytest

TESTS_SKILLS_DIR = str(Path(__file__).resolve().parents[1])
PROJECT_ROOT = Path(__file__).resolve().parents[3]
if TESTS_SKILLS_DIR not in sys.path:
    sys.path.insert(0, TESTS_SKILLS_DIR)

from claude_skills_import import import_skill_script
from codeql_repo_fixture import git

if TYPE_CHECKING:
    from types import ModuleType

SKILL_DIR = PROJECT_ROOT / ".claude" / "skills" / "review"
BRANCH = "feat/brief-a"
_T = TypeVar("_T")


def load_script() -> ModuleType:
    """Import the script under test.

    Returns:
        The ``claim_fresh_invocation`` module.
    """
    return import_skill_script(
        ".claude/skills/review/scripts/claim_fresh_invocation.py",
        module_name="claim_fresh_invocation",
    )


def expect(actual: _T, expected: _T) -> None:
    if actual != expected:
        pytest.fail(f"expected {expected!r}, got {actual!r}")


def expect_in(needle: str, haystack: str) -> None:
    if needle not in haystack:
        pytest.fail(f"expected {needle!r} in {haystack!r}")


def expect_not_in(needle: str, haystack: str) -> None:
    if needle in haystack:
        pytest.fail(f"did not expect {needle!r} in {haystack!r}")


def run_cli(
    script: ModuleType, capsys: pytest.CaptureFixture[str], *args: str
) -> tuple[int, dict[str, str], str]:
    """Run the CLI in process.

    Returns:
        The exit code, the parsed stdout JSON (empty when none), and stderr.
    """
    code = script.main(list(args))
    out = capsys.readouterr()
    payload = json.loads(out.out) if out.out.strip() else {}
    return code, payload, out.err


def make_repo(tmp_path: Path) -> Path:
    """Create a repository on ``BRANCH`` with one commit.

    Returns:
        The worktree path.
    """
    path = tmp_path / "repo"
    path.mkdir()
    git(path, "init", "-q", "-b", BRANCH)
    (path / "a.txt").write_text("a\n", encoding="utf-8")
    git(path, "add", "a.txt")
    git(path, "commit", "-q", "-m", "init")
    return path


def isolate(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Stop discovery at ``tmp_path`` so no test can reach this checkout's ``.git``."""
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    monkeypatch.delenv("GIT_DIR", raising=False)
    monkeypatch.delenv("GIT_COMMON_DIR", raising=False)
