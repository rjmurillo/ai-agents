"""Gitignore-aware behavior of the path normalization scanner.

Split from test_validate_path_normalization.py: these classes cover the
git file listing, and the combined file crossed the 500-line taste ceiling.
What happens when git gives no list is in
test_validate_path_normalization_git_failure.py.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

# Add build/scripts to path for imports
_BUILD_SCRIPTS = Path(__file__).resolve().parent.parent / "build" / "scripts"
sys.path.insert(0, str(_BUILD_SCRIPTS))

from validate_path_normalization import collect_files, main  # noqa: E402


class TestGitIgnoredFilesAreSkipped:
    """Ignored trees hold transient artifacts, not authored documentation.

    A `.pytest_cache/basetemp/` fixture containing a deliberate `/home/runner`
    string failed the push gate for every contributor. Naming each cache
    directory in the exclude list is a blocklist that loses to the next tool,
    so the scanner asks Git instead. Refs #3686.
    """

    @staticmethod
    def _init_repo(root: Path) -> None:
        subprocess.run(
            ["git", "init", "-q", str(root)],
            check=True,
            capture_output=True,
        )

    def test_an_ignored_file_is_not_collected(self, tmp_path: Path) -> None:
        self._init_repo(tmp_path)
        (tmp_path / ".gitignore").write_text(".pytest_cache/\n", encoding="utf-8")
        cache = tmp_path / ".pytest_cache"
        cache.mkdir()
        (cache / "artifact.md").write_text("leaked /home/runner/cache\n", encoding="utf-8")

        collected = collect_files(tmp_path, [".md"], [])

        assert cache / "artifact.md" not in collected

    def test_a_tracked_file_is_still_collected(self, tmp_path: Path) -> None:
        self._init_repo(tmp_path)
        (tmp_path / ".gitignore").write_text(".pytest_cache/\n", encoding="utf-8")
        kept = tmp_path / "doc.md"
        kept.write_text("relative/path.md\n", encoding="utf-8")

        assert kept in collect_files(tmp_path, [".md"], [])

    def test_an_ignored_violation_does_not_fail_the_gate(self, tmp_path: Path) -> None:
        self._init_repo(tmp_path)
        (tmp_path / ".gitignore").write_text("cache/\n", encoding="utf-8")
        cache = tmp_path / "cache"
        cache.mkdir()
        (cache / "artifact.md").write_text("leaked /home/runner/x\n", encoding="utf-8")

        assert main(["--path", str(tmp_path), "--fail-on-violation"]) == 0

    def test_a_tracked_violation_still_fails_the_gate(self, tmp_path: Path) -> None:
        self._init_repo(tmp_path)
        (tmp_path / "doc.md").write_text("leaked /home/runner/x\n", encoding="utf-8")

        assert main(["--path", str(tmp_path), "--fail-on-violation"]) == 1

    def test_a_directory_outside_any_repository_scans_everything(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """`git ls-files` exits 128 outside a repo. Scan rather than skip."""
        monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))
        (tmp_path / "doc.md").write_text("leaked /home/runner/x\n", encoding="utf-8")

        assert tmp_path / "doc.md" in collect_files(tmp_path, [".md"], [])

    def test_an_unavailable_git_binary_scans_everything(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        import validate_path_normalization as module

        def _raise(*_args: object, **_kwargs: object) -> None:
            raise FileNotFoundError("git missing")

        monkeypatch.setattr(module.subprocess, "run", _raise)
        (tmp_path / "doc.md").write_text("leaked /home/runner/x\n", encoding="utf-8")

        assert tmp_path / "doc.md" in collect_files(tmp_path, [".md"], [])
        assert "WARNING: git is not installed" in capsys.readouterr().out

    def test_an_empty_listing_does_not_start_a_walk(self, tmp_path: Path) -> None:
        """An empty answer from git is an answer. A walk would find the leak."""
        self._init_repo(tmp_path)
        (tmp_path / ".git" / "info").mkdir(exist_ok=True)
        (tmp_path / ".git" / "info" / "exclude").write_text("cache/\n", encoding="utf-8")
        (tmp_path / "cache").mkdir()
        (tmp_path / "cache" / "bad.md").write_text("leaked /home/runner/x\n", encoding="utf-8")

        assert collect_files(tmp_path, [".md"], []) == []


_LEAK = "leaked /home/runner/x\n"


def _git(root: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)


def _gate(root: Path) -> int:
    return main(["--path", str(root), "--fail-on-violation"])


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A repository that ignores ``cache/``, which holds a leaking report."""
    root = tmp_path / "repo"
    (root / "cache").mkdir(parents=True)
    _git(root, "init", "-q", "-b", "main")
    _git(root, "config", "user.email", "t@example.com")
    _git(root, "config", "user.name", "t")
    (root / ".gitignore").write_text("cache/\n", encoding="utf-8")
    (root / "cache" / "GENERATION-AUDIT.md").write_text(_LEAK, encoding="utf-8")
    return root


class TestEveryFileAPushCanCarryIsScanned:
    """Skipping ignored files must not open a hole for real violations."""

    def test_a_committed_violation_fails(self, repo: Path) -> None:
        (repo / "doc.md").write_text(_LEAK, encoding="utf-8")
        _git(repo, "add", "doc.md")
        _git(repo, "commit", "-q", "-m", "doc")

        assert _gate(repo) == 1

    def test_a_staged_violation_fails(self, repo: Path) -> None:
        (repo / "doc.md").write_text(_LEAK, encoding="utf-8")
        _git(repo, "add", "doc.md")

        assert _gate(repo) == 1

    def test_a_force_added_file_in_an_ignored_directory_fails(self, repo: Path) -> None:
        _git(repo, "add", "-f", "cache/GENERATION-AUDIT.md")

        assert _gate(repo) == 1

    def test_a_committed_file_removed_from_the_index_only_fails(self, repo: Path) -> None:
        """HEAD still carries the file, so a push still carries the violation."""
        (repo / "doc.md").write_text(_LEAK, encoding="utf-8")
        _git(repo, "add", "doc.md")
        _git(repo, "commit", "-q", "-m", "doc")
        _git(repo, "rm", "-q", "--cached", "doc.md")

        assert _gate(repo) == 1

    def test_a_tracked_file_deleted_from_disk_is_dropped(self, repo: Path) -> None:
        gone = repo / "gone.md"
        gone.write_text("ok\n", encoding="utf-8")
        _git(repo, "add", "gone.md")
        gone.unlink()

        assert collect_files(repo, [".md"], []) == []

    @pytest.mark.parametrize("git_dir_set", [False, True])
    def test_a_subdirectory_root_finds_its_own_violation(
        self, repo: Path, monkeypatch: pytest.MonkeyPatch, git_dir_set: bool
    ) -> None:
        """A hook exports GIT_DIR. Git then takes the subdirectory as the work
        tree and lists index paths that do not exist below it. The file is
        ignored, so only the index can name it."""
        (repo / "docs").mkdir()
        (repo / "docs" / ".gitignore").write_text("bad.md\n", encoding="utf-8")
        (repo / "docs" / "bad.md").write_text(_LEAK, encoding="utf-8")
        _git(repo, "add", "-f", "docs/bad.md")
        if git_dir_set:
            monkeypatch.setenv("GIT_DIR", str(repo / ".git"))

        assert collect_files(repo / "docs", [".md"], []) == [repo / "docs" / "bad.md"]

    def test_an_unmerged_file_is_listed_once(self, repo: Path) -> None:
        doc = repo / "doc.md"
        doc.write_text("base\n", encoding="utf-8")
        _git(repo, "add", "-A")
        _git(repo, "commit", "-q", "-m", "base")
        _git(repo, "checkout", "-q", "-b", "other")
        doc.write_text("other\n", encoding="utf-8")
        _git(repo, "commit", "-q", "-am", "other")
        _git(repo, "checkout", "-q", "main")
        doc.write_text("mine\n", encoding="utf-8")
        _git(repo, "commit", "-q", "-am", "mine")
        merge = subprocess.run(
            ["git", "-C", str(repo), "merge", "other"], check=False, capture_output=True
        )
        assert merge.returncode == 1, merge.stdout

        assert collect_files(repo, [".md"], []) == [doc]
