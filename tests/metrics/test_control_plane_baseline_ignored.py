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
500-line taste-lint ratchet.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.metrics import control_plane_baseline as cpb
from tests.gc_real_git import git

_IGNORED_DEPENDENCY = (
    "scripts/ci/anti_slop_rules/.venv/lib/python3.14/site-packages/"
    "pydantic/validate_call_decorator.py"
)


def _write(root: Path, relative: str, content: str = "") -> None:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _init_repo(root: Path) -> Path:
    root.mkdir()
    git(root, "init", "-q")
    git(root, "config", "user.email", "test@example.com")
    git(root, "config", "user.name", "Test")
    return root


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A git repo with four tracked validators and a committed ``.venv/`` ignore."""
    root = _init_repo(tmp_path / "ignored-repo")
    _write(root, ".gitignore", ".venv/\n")
    _write(root, "scripts/validation/check_a.py")
    _write(root, "scripts/validation/checks_b.py")
    _write(root, "scripts/validate_c.py")
    _write(root, "scripts/validation/nested/deep/validate_d.py")
    _write(root, "scripts/validation/tests/check_excluded.py")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "fixture repo")
    return root


def test_ignored_virtual_environment_does_not_change_validator_count(repo: Path) -> None:
    before = cpb._validator_count(repo)
    _write(repo, _IGNORED_DEPENDENCY)
    _write(repo, "scripts/ci/anti_slop_rules/.venv/lib/check_dep.py")
    assert git(repo, "status", "--porcelain").stdout == ""
    assert before == 4
    assert cpb._validator_count(repo) == 4


def test_setup_leaves_clean_commit_report_unchanged(repo: Path) -> None:
    """Acceptance: the same clean commit reports the same dimensions after setup."""
    before = cpb.build_baseline(repo, "cmd").dimensions
    _write(repo, _IGNORED_DEPENDENCY)
    assert git(repo, "status", "--porcelain").stdout == ""
    after = cpb.build_baseline(repo, "cmd").dimensions
    assert after["canonical"]["validators"] == 4
    assert after == before


def test_any_ignore_rule_excludes_a_file_not_only_venv(repo: Path) -> None:
    """The count asks git, so an ignore rule other than ``.venv/`` also applies."""
    _write(repo, "scripts/node_modules/pkg/validate_pkg.py")
    _write(repo, ".git/info/exclude", "node_modules/\n")
    assert git(repo, "status", "--porcelain").stdout == ""
    assert cpb._validator_count(repo) == 4


def test_untracked_unignored_validator_still_counts(repo: Path) -> None:
    """An ``--allow-dirty`` run keeps counting a new validator before its commit."""
    _write(repo, "scripts/validation/check_new.py")
    assert cpb._validator_count(repo) == 5


def test_tracked_validator_deleted_from_worktree_does_not_count(repo: Path) -> None:
    (repo / "scripts" / "validate_c.py").unlink()
    assert cpb._validator_count(repo) == 3


def test_linked_worktree_excludes_ignored_virtual_environment(repo: Path, tmp_path: Path) -> None:
    """A linked worktree holds a ``.git`` file, not a directory."""
    linked = tmp_path / "linked"
    git(repo, "worktree", "add", "-q", str(linked))
    assert (linked / ".git").is_file()
    _write(linked, _IGNORED_DEPENDENCY)
    assert cpb._validator_count(linked) == 4


def test_subdirectory_of_checkout_uses_checkout_ignore_rules(repo: Path) -> None:
    """A ``--repo`` inside a checkout has no ``.git`` entry but is still in git."""
    _write(repo, "pkg/scripts/validate_pkg.py")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "nested package")
    _write(repo, "pkg/" + _IGNORED_DEPENDENCY)
    assert not (repo / "pkg" / ".git").exists()
    assert git(repo, "status", "--porcelain").stdout == ""
    assert cpb._validator_count(repo / "pkg") == 1


def test_matching_follows_platform_case_rule_like_path_glob(repo: Path) -> None:
    """``Path.glob`` is case-sensitive on POSIX and case-insensitive on Windows."""
    upper = repo / "scripts" / "Validate_upper.py"
    _write(repo, "scripts/Validate_upper.py")
    glob_matches_upper = upper in set((repo / "scripts").glob("validate_*.py"))
    assert cpb._validator_count(repo) == 4 + int(glob_matches_upper)


def test_git_failure_inside_checkout_raises_runtime_error(tmp_path: Path) -> None:
    """A broken ``.git`` is a measurement error, not a silent fallback to a glob."""
    _write(tmp_path, ".git", "gitdir: /nonexistent/path\n")
    _write(tmp_path, "scripts/validate_c.py")
    with pytest.raises(RuntimeError):
        cpb._validator_count(tmp_path)


def test_directory_outside_git_counts_every_matching_file(tmp_path: Path) -> None:
    """No checkout means no ignore rules: the count falls back to every file."""
    _write(tmp_path, "scripts/validate_c.py")
    _write(tmp_path, _IGNORED_DEPENDENCY)
    assert cpb._validator_count(tmp_path) == 2
