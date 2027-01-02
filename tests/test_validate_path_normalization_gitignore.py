"""Gitignore-aware behavior of the path normalization scanner.

Split from test_validate_path_normalization.py: these tests cover the
git file listing, and the combined file crossed the 500-line taste ceiling.
What happens when git gives no list is in
test_validate_path_normalization_git_failure.py.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from tests.lib.expectations import expect_equal, expect_in
from tests.path_normalization_test_helpers import IGNORED_REPORT, LEAK, git, init_leaking_repo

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
        git(root, "init", "-q")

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
        expect_in("WARNING: git is not installed", capsys.readouterr().out)


def _gate(root: Path) -> int:
    return main(["--path", str(root), "--fail-on-violation"])


def test_an_empty_listing_does_not_start_a_walk(tmp_path: Path) -> None:
    """An empty answer from git is an answer. A walk would find the leak."""
    init_leaking_repo(tmp_path)

    expect_equal(collect_files(tmp_path, [".md"], []), [])


def test_a_committed_violation_fails(tmp_path: Path) -> None:
    init_leaking_repo(tmp_path)
    (tmp_path / "doc.md").write_text(LEAK, encoding="utf-8")
    git(tmp_path, "add", "doc.md")
    git(tmp_path, "commit", "-q", "-m", "doc")

    expect_equal(_gate(tmp_path), 1)


def test_a_staged_violation_fails(tmp_path: Path) -> None:
    init_leaking_repo(tmp_path)
    (tmp_path / "doc.md").write_text(LEAK, encoding="utf-8")
    git(tmp_path, "add", "doc.md")

    expect_equal(_gate(tmp_path), 1)


def test_a_force_added_file_in_an_ignored_directory_fails(tmp_path: Path) -> None:
    init_leaking_repo(tmp_path)
    git(tmp_path, "add", "-f", IGNORED_REPORT)

    expect_equal(_gate(tmp_path), 1)


def test_an_exported_index_path_does_not_hide_a_staged_violation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A partial commit exports GIT_INDEX_FILE. A wrong index lists no file."""
    init_leaking_repo(tmp_path)
    git(tmp_path, "add", "-f", IGNORED_REPORT)
    monkeypatch.setenv("GIT_INDEX_FILE", str(tmp_path / "missing-index"))

    expect_equal(_gate(tmp_path), 1)


def test_an_exported_work_tree_does_not_hide_a_staged_violation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Git lists no file when the scan root is not the top of the work tree."""
    root = tmp_path / "repo"
    root.mkdir()
    init_leaking_repo(root)
    git(root, "add", "-f", IGNORED_REPORT)
    monkeypatch.setenv("GIT_WORK_TREE", str(tmp_path))

    expect_equal(_gate(root), 1)


def test_an_exported_common_directory_does_not_replace_the_ignore_rules(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Git reads info/exclude from the common directory."""
    root = tmp_path / "repo"
    other = tmp_path / "other"
    root.mkdir()
    other.mkdir()
    init_leaking_repo(root)
    git(other, "init", "-q")
    monkeypatch.setenv("GIT_COMMON_DIR", str(other / ".git"))

    expect_equal(_gate(root), 0)


def test_a_staged_violation_in_a_file_with_a_non_ascii_name_fails(tmp_path: Path) -> None:
    init_leaking_repo(tmp_path)
    (tmp_path / "\u00fcber.md").write_text(LEAK, encoding="utf-8")
    git(tmp_path, "add", "-A")

    expect_equal(_gate(tmp_path), 1)


def test_a_committed_file_removed_from_the_index_only_fails(tmp_path: Path) -> None:
    """HEAD still carries the file, so a push still carries the violation."""
    init_leaking_repo(tmp_path)
    (tmp_path / "doc.md").write_text(LEAK, encoding="utf-8")
    git(tmp_path, "add", "doc.md")
    git(tmp_path, "commit", "-q", "-m", "doc")
    git(tmp_path, "rm", "-q", "--cached", "doc.md")

    expect_equal(_gate(tmp_path), 1)


def test_a_tracked_file_deleted_from_disk_is_dropped(tmp_path: Path) -> None:
    init_leaking_repo(tmp_path)
    gone = tmp_path / "gone.md"
    gone.write_text("ok\n", encoding="utf-8")
    git(tmp_path, "add", "gone.md")
    gone.unlink()

    expect_equal(collect_files(tmp_path, [".md"], []), [])


@pytest.mark.parametrize("exported", ["GIT_DIR", "UNRELATED_VARIABLE"])
def test_a_subdirectory_root_finds_its_own_violation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, exported: str
) -> None:
    """A hook exports GIT_DIR. Git then takes the subdirectory as the work
    tree and lists index paths that do not exist below it. The file is
    ignored, so only the index can name it."""
    init_leaking_repo(tmp_path)
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / ".gitignore").write_text("bad.md\n", encoding="utf-8")
    (docs / "bad.md").write_text(LEAK, encoding="utf-8")
    git(tmp_path, "add", "-f", "docs/bad.md")
    monkeypatch.setenv(exported, str(tmp_path / ".git"))

    expect_equal(collect_files(docs, [".md"], []), [docs / "bad.md"])


def test_an_unmerged_file_is_listed_once(tmp_path: Path) -> None:
    init_leaking_repo(tmp_path)
    doc = tmp_path / "doc.md"
    doc.write_text("base\n", encoding="utf-8")
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-q", "-m", "base")
    git(tmp_path, "checkout", "-q", "-b", "other")
    doc.write_text("other\n", encoding="utf-8")
    git(tmp_path, "commit", "-q", "-am", "other")
    git(tmp_path, "checkout", "-q", "main")
    doc.write_text("mine\n", encoding="utf-8")
    git(tmp_path, "commit", "-q", "-am", "mine")
    git(tmp_path, "merge", "other", exit_code=1)

    expect_equal(collect_files(tmp_path, [".md"], []), [doc])
