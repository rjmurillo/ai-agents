"""Ignored-file tests for the control-plane validator count (issue #8171).

The setup steps in CONTRIBUTING.md run ``uv sync --frozen --project
scripts/ci/anti_slop_rules``. That command makes an ignored virtual
environment under ``scripts/``. A dependency file in it,
``pydantic/validate_call_decorator.py``, matched ``validate_*.py`` and
raised the validator count by one while ``git status --porcelain`` stayed
empty. These tests pin the fix: nested tracked validators still count,
ignored files never count, and a clean commit gives the same report before
and after the environment exists.

Split from test_control_plane_baseline.py to keep that file under the
500-line taste-lint ratchet. The checks use ``tests/lib/expectations.py``
because the whole-tree count ratchets block a new ``assert``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from scripts.metrics import control_plane_baseline as cpb
from tests.gc_real_git import git
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from pathlib import Path

_IGNORED_DEPENDENCY = (
    "scripts/ci/anti_slop_rules/.venv/lib/python3.14/site-packages/"
    "pydantic/validate_call_decorator.py"
)
_TRACKED_VALIDATORS = 4


def _write(root: Path, relative: str) -> None:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("", encoding="utf-8")


def _validators(root: Path) -> int:
    return cpb.canonical(root, [])["validators"]


def _expect_clean(root: Path) -> None:
    expect_equal(git(root, "status", "--porcelain").stdout, "")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """Build a git repo with four tracked validators and a committed ``.venv/`` ignore.

    Returns:
        The repository root.
    """
    root = tmp_path / "ignored-repo"
    root.mkdir()
    git(root, "init", "-q")
    git(root, "config", "user.email", "test@example.com")
    git(root, "config", "user.name", "Test")
    (root / ".gitignore").write_text(".venv/\n", encoding="utf-8")
    _write(root, "scripts/validation/check_a.py")
    _write(root, "scripts/validation/checks_b.py")
    _write(root, "scripts/validate_c.py")
    _write(root, "scripts/validation/nested/deep/validate_d.py")
    _write(root, "scripts/validation/tests/check_excluded.py")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "fixture repo")
    return root


def test_ignored_virtual_environment_does_not_change_validator_count(repo: Path) -> None:
    expect_equal(_validators(repo), _TRACKED_VALIDATORS)
    _write(repo, _IGNORED_DEPENDENCY)
    _write(repo, "scripts/ci/anti_slop_rules/.venv/lib/check_dep.py")
    _expect_clean(repo)
    expect_equal(_validators(repo), _TRACKED_VALIDATORS)


def test_setup_leaves_clean_commit_report_unchanged(repo: Path) -> None:
    """Acceptance: the same clean commit reports the same dimensions after setup."""
    before = cpb.build_baseline(repo, "cmd").dimensions
    _write(repo, _IGNORED_DEPENDENCY)
    _expect_clean(repo)
    after = cpb.build_baseline(repo, "cmd").dimensions
    expect_equal(after["canonical"]["validators"], _TRACKED_VALIDATORS)
    expect_equal(after, before)


def test_any_ignore_rule_excludes_a_file_not_only_venv(repo: Path) -> None:
    """The count asks git, so an ignore rule other than ``.venv/`` also applies."""
    _write(repo, "scripts/node_modules/pkg/validate_pkg.py")
    (repo / ".git" / "info" / "exclude").write_text("node_modules/\n", encoding="utf-8")
    _expect_clean(repo)
    expect_equal(_validators(repo), _TRACKED_VALIDATORS)


def test_untracked_unignored_validator_still_counts(repo: Path) -> None:
    """An ``--allow-dirty`` run keeps counting a new validator before its commit."""
    _write(repo, "scripts/validation/check_new.py")
    expect_equal(_validators(repo), _TRACKED_VALIDATORS + 1)


def test_tracked_validator_deleted_from_worktree_does_not_count(repo: Path) -> None:
    (repo / "scripts" / "validate_c.py").unlink()
    expect_equal(_validators(repo), _TRACKED_VALIDATORS - 1)


def test_linked_worktree_excludes_ignored_virtual_environment(repo: Path, tmp_path: Path) -> None:
    """A linked worktree holds a ``.git`` file, not a directory."""
    linked = tmp_path / "linked"
    git(repo, "worktree", "add", "-q", str(linked))
    expect((linked / ".git").is_file(), "a linked worktree has a .git file")
    _write(linked, _IGNORED_DEPENDENCY)
    expect_equal(_validators(linked), _TRACKED_VALIDATORS)


def test_subdirectory_of_checkout_uses_checkout_ignore_rules(repo: Path) -> None:
    """A ``--repo`` inside a checkout has no ``.git`` entry but is still in git."""
    _write(repo, "pkg/scripts/validate_pkg.py")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "nested package")
    _write(repo, "pkg/" + _IGNORED_DEPENDENCY)
    expect(not (repo / "pkg" / ".git").exists(), "pkg/ has no .git entry")
    _expect_clean(repo)
    expect_equal(_validators(repo / "pkg"), 1)


def test_matching_follows_platform_case_rule_like_path_glob(repo: Path) -> None:
    """``Path.glob`` is case-sensitive on POSIX and case-insensitive on Windows."""
    upper = repo / "scripts" / "Validate_upper.py"
    _write(repo, "scripts/Validate_upper.py")
    glob_matches_upper = upper in set((repo / "scripts").glob("validate_*.py"))
    expect_equal(_validators(repo), _TRACKED_VALIDATORS + int(glob_matches_upper))


def test_git_failure_inside_checkout_raises_runtime_error(tmp_path: Path) -> None:
    """A broken ``.git`` is a measurement error, not a silent fallback to a glob."""
    (tmp_path / ".git").write_text("gitdir: /nonexistent/path\n", encoding="utf-8")
    _write(tmp_path, "scripts/validate_c.py")
    with pytest.raises(RuntimeError):
        _validators(tmp_path)


def test_directory_outside_git_counts_every_matching_file(tmp_path: Path) -> None:
    """No checkout means no ignore rules: the count falls back to every file."""
    _write(tmp_path, "scripts/validate_c.py")
    _write(tmp_path, _IGNORED_DEPENDENCY)
    expect_equal(_validators(tmp_path), 2)
