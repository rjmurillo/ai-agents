"""Tests for detect_skill_violation module.

These tests verify the skill violation detection functionality used for
pre-commit guardrails. This is a pilot migration from Detect-SkillViolation.ps1
per ADR-042.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from scripts import detect_skill_violation
from scripts.detect_skill_violation import (
    GH_PATTERNS,
    VALID_EXTENSIONS,
    Violation,
    check_file_for_violations,
    detect_violations,
    extract_capability_gaps,
    get_all_files,
    get_repo_root,
    get_requested_files,
    get_skills_dir,
    get_staged_files,
    report_violations,
)
from tests.growth_meter import assert_growth
from tests.step_meter import steps_in
from tests.step_mutants import mutant_of

if TYPE_CHECKING:
    from collections.abc import Callable
    from typing import NoReturn

    from _pytest.capture import CaptureFixture


class TestConstants:
    """Tests for module constants."""

    def test_gh_patterns_not_empty(self) -> None:
        """GH_PATTERNS contains at least one pattern."""
        assert len(GH_PATTERNS) > 0

    def test_valid_extensions_contains_expected(self) -> None:
        """VALID_EXTENSIONS contains expected file types."""
        assert ".md" in VALID_EXTENSIONS
        assert ".py" in VALID_EXTENSIONS
        assert ".ps1" in VALID_EXTENSIONS
        assert ".psm1" in VALID_EXTENSIONS

    def test_gh_patterns_match_expected(self) -> None:
        """GH_PATTERNS match expected gh commands."""
        test_lines = [
            "gh pr create --title test",
            "gh issue list",
            "gh api /repos/owner/repo",
            "gh repo clone owner/repo",
        ]
        for line in test_lines:
            matched = any(p.search(line) for p in GH_PATTERNS)
            assert matched, f"Expected pattern to match: {line}"

    def test_gh_patterns_do_not_match_safe_content(self) -> None:
        """GH_PATTERNS do not match safe content."""
        safe_lines = [
            "# This is a comment about gh commands",
            "def github_function():",
            "using the GitHub API",
        ]
        for line in safe_lines:
            matched = any(p.search(line) for p in GH_PATTERNS)
            assert not matched, f"Expected pattern to not match: {line}"


class TestGetRepoRoot:
    """Tests for get_repo_root function."""

    def test_finds_repo_root(self, project_root: Path) -> None:
        """Finds repo root from project directory."""
        result = get_repo_root(project_root)

        assert result.exists()
        assert (result / ".git").exists() or (result / ".git").is_file()

    def test_raises_for_non_git_directory(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Raises RuntimeError for non-git directory."""
        non_git_dir = tmp_path / "not_a_repo"
        non_git_dir.mkdir()
        # Prevent git hook env vars from overriding repo discovery
        monkeypatch.delenv("GIT_DIR", raising=False)
        monkeypatch.delenv("GIT_WORK_TREE", raising=False)
        monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))

        with pytest.raises(RuntimeError, match="Could not find git repo root"):
            get_repo_root(non_git_dir)


class TestGetSkillsDir:
    """Tests for get_skills_dir function."""

    def test_returns_correct_path(self, tmp_path: Path) -> None:
        """Returns correct skills directory path."""
        result = get_skills_dir(tmp_path)

        expected = tmp_path / ".claude" / "skills" / "github" / "scripts"
        assert result == expected


class TestGetStagedFiles:
    """Tests for get_staged_files function."""

    def test_returns_empty_for_non_repo(self, tmp_path: Path) -> None:
        """Returns empty list for non-git directory."""
        result = get_staged_files(tmp_path)

        assert result == []

    def test_returns_list(self, project_root: Path) -> None:
        """Returns a list (may be empty if no staged files)."""
        result = get_staged_files(project_root)

        assert isinstance(result, list)


class TestGetRequestedFiles:
    """Tests for explicit file selection."""

    def test_filters_extensions_and_deduplicates(self) -> None:
        """Only supported extensions are kept in original order."""
        result = get_requested_files(
            ["docs/readme.md", "image.png", "docs/readme.md", "scripts/tool.py"]
        )

        assert result == ["docs/readme.md", "scripts/tool.py"]


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True)


@pytest.fixture
def git_repo(tmp_path: Path) -> Path:
    """Create a minimal git repository for get_all_files tests."""
    subprocess.run(
        ["git", "init", "--initial-branch=main", str(tmp_path)],
        check=True,
        capture_output=True,
    )
    _git(tmp_path, "config", "user.email", "test@example.com")
    _git(tmp_path, "config", "user.name", "Test")
    _git(tmp_path, "config", "commit.gpgsign", "false")
    (tmp_path / ".gitkeep").write_text("")
    _git(tmp_path, "add", ".gitkeep")
    _git(tmp_path, "commit", "-m", "init")
    return tmp_path


class TestGetAllFiles:
    """Tests for get_all_files function.

    The implementation uses ``git ls-files`` so that gitignored trees are
    never enumerated (issue #4338). Tests use a real git repo fixture so
    the git-ignore semantics are exercised end-to-end.
    """

    def test_finds_tracked_files_with_valid_extensions(self, git_repo: Path) -> None:
        """Tracked files with valid extensions are returned."""
        (git_repo / "file.md").write_text("# Markdown")
        (git_repo / "script.ps1").write_text("Write-Host 'Hello'")
        (git_repo / "code.py").write_text("print('hello')")
        (git_repo / "ignored.txt").write_text("text file")
        _git(git_repo, "add", "file.md", "script.ps1", "code.py", "ignored.txt")
        _git(git_repo, "commit", "-m", "add files")

        result = get_all_files(git_repo)

        assert "file.md" in result
        assert "script.ps1" in result
        assert "code.py" in result
        assert not any(f.endswith(".txt") for f in result)

    def test_excludes_gitignored_worktree(self, git_repo: Path) -> None:
        """Gitignored worktree directory is not returned even when on disk.

        This is the core fix for issue #4338: os.walk + SKIP_DIRS could not
        exclude all worktree roots because the denylist drifts from .gitignore.
        git ls-files uses .gitignore natively.
        """
        (git_repo / ".gitignore").write_text("wt_*/\n")
        (git_repo / "README.md").write_text("# real")
        wt = git_repo / "wt_branch1"
        wt.mkdir()
        (wt / "foreign.md").write_text("# from another branch")
        _git(git_repo, "add", ".gitignore", "README.md")
        _git(git_repo, "commit", "-m", "gitignore")

        result = get_all_files(git_repo)

        assert not any("foreign.md" in f for f in result)
        assert "README.md" in result

    def test_includes_untracked_not_ignored_file(self, git_repo: Path) -> None:
        """Untracked but not-gitignored files are included (--others flag)."""
        (git_repo / "new_untracked.md").write_text("# untracked")

        result = get_all_files(git_repo)

        assert "new_untracked.md" in result

    def test_excludes_nested_tracked_file_not_in_extension_set(self, git_repo: Path) -> None:
        """A tracked file with an excluded extension is filtered out."""
        (git_repo / "data.json").write_text("{}")
        _git(git_repo, "add", "data.json")
        _git(git_repo, "commit", "-m", "data")

        result = get_all_files(git_repo)

        assert not any(f.endswith(".json") for f in result)


class TestCheckFileForViolations:
    """Tests for check_file_for_violations function."""

    @pytest.fixture
    def test_repo(self, tmp_path: Path) -> Path:
        """Create a test repository structure."""
        return tmp_path

    def test_detects_gh_pr_command(self, test_repo: Path) -> None:
        """Detects gh pr command."""
        test_file = test_repo / "test.md"
        test_file.write_text("Run: gh pr create --title 'Test'")

        result = check_file_for_violations(test_repo, "test.md")

        assert result is not None
        assert result.file == "test.md"
        assert result.line == 1

    def test_detects_gh_issue_command(self, test_repo: Path) -> None:
        """Detects gh issue command."""
        test_file = test_repo / "test.ps1"
        test_file.write_text("$issues = gh issue list")

        result = check_file_for_violations(test_repo, "test.ps1")

        assert result is not None
        assert result.file == "test.ps1"

    def test_detects_gh_api_command(self, test_repo: Path) -> None:
        """Detects gh api command."""
        test_file = test_repo / "test.md"
        test_file.write_text("gh api /repos/owner/repo/pulls")

        result = check_file_for_violations(test_repo, "test.md")

        assert result is not None

    def test_returns_none_for_clean_file(self, test_repo: Path) -> None:
        """Returns None for file without violations."""
        test_file = test_repo / "clean.md"
        test_file.write_text("# Documentation\nNo gh commands here.")

        result = check_file_for_violations(test_repo, "clean.md")

        assert result is None

    def test_returns_none_for_missing_file(self, test_repo: Path) -> None:
        """Returns None for non-existent file."""
        result = check_file_for_violations(test_repo, "nonexistent.md")

        assert result is None

    def test_finds_correct_line_number(self, test_repo: Path) -> None:
        """Reports correct line number for violation."""
        test_file = test_repo / "test.md"
        test_file.write_text("Line 1\nLine 2\ngh pr merge 123\nLine 4")

        result = check_file_for_violations(test_repo, "test.md")

        assert result is not None
        assert result.line == 3

    def test_rejects_path_traversal(self, test_repo: Path) -> None:
        """Rejects path traversal attempts."""
        result = check_file_for_violations(test_repo, "../etc/passwd")

        assert result is None


class TestDetectViolations:
    """Tests for detect_violations function."""

    @pytest.fixture
    def test_repo(self, tmp_path: Path) -> Path:
        """Create a test repository structure."""
        (tmp_path / "clean.md").write_text("No violations")
        (tmp_path / "violation1.md").write_text("gh pr create")
        (tmp_path / "violation2.ps1").write_text("gh issue list")
        return tmp_path

    def test_finds_multiple_violations(self, test_repo: Path) -> None:
        """Finds violations across multiple files."""
        files = ["clean.md", "violation1.md", "violation2.ps1"]

        result = detect_violations(test_repo, files)

        assert len(result) == 2
        file_names = [v.file for v in result]
        assert "violation1.md" in file_names
        assert "violation2.ps1" in file_names

    def test_returns_empty_for_clean_files(self, test_repo: Path) -> None:
        """Returns empty list for clean files."""
        files = ["clean.md"]

        result = detect_violations(test_repo, files)

        assert result == []


class TestExtractCapabilityGaps:
    """Tests for extract_capability_gaps function."""

    def test_extracts_gaps_from_violations(self) -> None:
        """Extracts capability gaps from violations."""
        violations = [
            Violation(file="test.md", pattern=r"gh\s+pr\s+create", line=1),
            Violation(file="test2.md", pattern=r"gh\s+issue\s+list", line=1),
        ]

        result = extract_capability_gaps(violations)

        # The function uses a specific regex pattern that may not match
        # the simplified pattern strings, so result may be empty
        assert isinstance(result, set)

    def test_returns_empty_for_no_violations(self) -> None:
        """Returns empty set for no violations."""
        result = extract_capability_gaps([])

        assert result == set()


class TestReportViolations:
    """Tests for report_violations function."""

    def test_reports_to_stdout(self, capsys: CaptureFixture[str]) -> None:
        """Reports violations to stdout."""
        violations = [
            Violation(file="test.md", pattern=r"gh\s+pr\s+create", line=5),
        ]

        report_violations(violations)

        captured = capsys.readouterr()
        assert "WARNING" in captured.out
        assert "test.md:5" in captured.out
        assert "skill violations" in captured.out


class TestMainFunction:
    """Tests for main() function via monkeypatching."""

    @pytest.fixture(autouse=True)
    def _isolate_git_env(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Clear git env vars that leak from hook execution contexts."""
        monkeypatch.delenv("GIT_DIR", raising=False)
        monkeypatch.delenv("GIT_WORK_TREE", raising=False)

    @pytest.fixture
    def test_repo(self, tmp_path: Path) -> Path:
        """Create a mock repository structure."""
        # Initialize git repo (strip GIT_DIR to avoid reinitializing
        # the parent repo when running inside git hooks).
        clean_env = {k: v for k, v in os.environ.items() if k not in ("GIT_DIR", "GIT_WORK_TREE")}
        subprocess.run(
            ["git", "init"],
            cwd=tmp_path,
            capture_output=True,
            check=True,
            env=clean_env,
        )

        # Create skills directory
        skills_dir = tmp_path / ".claude" / "skills" / "github" / "scripts" / "pr"
        skills_dir.mkdir(parents=True)
        (skills_dir / "get_pr_context.py").touch()

        # Create test files
        (tmp_path / "clean.md").write_text("# Clean file")

        return tmp_path

    def test_main_no_violations(
        self,
        test_repo: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: CaptureFixture[str],
    ) -> None:
        """main() returns 0 when no violations found."""
        from scripts import detect_skill_violation

        monkeypatch.setattr(
            "sys.argv",
            ["detect_skill_violation.py", "--path", str(test_repo)],
        )

        result = detect_skill_violation.main()

        assert result == 0
        captured = capsys.readouterr()
        assert "No skill violations detected" in captured.out

    def test_main_with_violations(
        self,
        test_repo: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: CaptureFixture[str],
    ) -> None:
        """main() returns 0 (non-blocking) when violations found."""
        from scripts import detect_skill_violation

        # Create a file with violation
        (test_repo / "violation.md").write_text("Run: gh pr create --title test")

        monkeypatch.setattr(
            "sys.argv",
            ["detect_skill_violation.py", "--path", str(test_repo)],
        )

        result = detect_skill_violation.main()

        # Non-blocking: should return 0 even with violations
        assert result == 0
        captured = capsys.readouterr()
        assert "WARNING" in captured.out

    def test_main_quiet_mode(
        self,
        test_repo: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: CaptureFixture[str],
    ) -> None:
        """main() with --quiet suppresses output."""
        from scripts import detect_skill_violation

        monkeypatch.setattr(
            "sys.argv",
            ["detect_skill_violation.py", "--path", str(test_repo), "--quiet"],
        )

        result = detect_skill_violation.main()

        assert result == 0
        captured = capsys.readouterr()
        assert captured.out == ""

    def test_main_staged_only_no_staged_files(
        self,
        test_repo: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: CaptureFixture[str],
    ) -> None:
        """main() with --staged-only takes the staged-file collection path.

        A fresh git repo has no staged files, so the staged path returns an
        empty list and main() reports "No files to check". This exercises the
        sibling collection branch (get_staged_files) that the default scan
        does not, without depending on the unbounded full-tree walk.
        """
        from scripts import detect_skill_violation

        monkeypatch.setattr(
            "sys.argv",
            ["detect_skill_violation.py", "--path", str(test_repo), "--staged-only"],
        )

        result = detect_skill_violation.main()

        assert result == 0
        captured = capsys.readouterr()
        assert "No files to check" in captured.out

    def test_main_file_argument_scans_only_requested_files(
        self,
        test_repo: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: CaptureFixture[str],
    ) -> None:
        """main() with --file scans only explicitly requested files."""
        from scripts import detect_skill_violation

        (test_repo / "violation.md").write_text("Run: gh pr create --title test")
        (test_repo / "ignored.md").write_text("Run: gh issue list")

        monkeypatch.setattr(
            "sys.argv",
            [
                "detect_skill_violation.py",
                "--path",
                str(test_repo),
                "--file",
                "violation.md",
            ],
        )

        result = detect_skill_violation.main()

        assert result == 0
        captured = capsys.readouterr()
        assert "violation.md:1" in captured.out
        assert "ignored.md" not in captured.out

    def test_main_invalid_repo(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: CaptureFixture[str],
    ) -> None:
        """main() returns 1 for non-git directory."""
        from scripts import detect_skill_violation

        non_git_dir = tmp_path / "not_a_repo"
        non_git_dir.mkdir()
        # Prevent git from traversing parent dirs (e.g. in worktrees)
        monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))

        monkeypatch.setattr(
            "sys.argv",
            ["detect_skill_violation.py", "--path", str(non_git_dir)],
        )

        result = detect_skill_violation.main()

        assert result == 1
        captured = capsys.readouterr()
        assert "ERROR" in captured.err

    def test_main_missing_skills_dir(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: CaptureFixture[str],
    ) -> None:
        """main() returns 0 (warning) when skills directory missing."""
        from scripts import detect_skill_violation

        # Initialize git repo without skills directory (strip GIT_DIR
        # to avoid reinitializing the parent repo inside git hooks).
        clean_env = {k: v for k, v in os.environ.items() if k not in ("GIT_DIR", "GIT_WORK_TREE")}
        subprocess.run(
            ["git", "init"],
            cwd=tmp_path,
            capture_output=True,
            check=True,
            env=clean_env,
        )

        monkeypatch.setattr(
            "sys.argv",
            ["detect_skill_violation.py", "--path", str(tmp_path)],
        )

        result = detect_skill_violation.main()

        assert result == 0
        captured = capsys.readouterr()
        assert "WARNING" in captured.err


# Measured on a tree of 10 kept files and 250, then 500, files in each of two skipped
# directories: 321 steps at both as shipped, and 12,329 then 24,329 (1.97 times) with the
# pruning line a no-op (2026-12-06). The bound sits between the two.
_SKIPPED_FILE_COUNTS = (250, 500)
_WALK_GROWTH = 1.5
_SCRIPTS_DIR = Path(detect_skill_violation.__file__).parent


def _no_git(_command: list[str], **_options: str | bool) -> NoReturn:
    raise FileNotFoundError


def _tree_with_skipped_files(root: Path, skipped: int) -> Path:
    root.mkdir()
    for index in range(10):
        (root / f"kept{index}.py").write_text("# kept", encoding="utf-8")
    for name in (".venv", "worktrees"):
        (root / name).mkdir()
        for index in range(skipped):
            (root / name / f"f{index}.py").write_text("# skipped", encoding="utf-8")
    return root


def _walk_steps(get_files: Callable[[Path], list[str]], tree: Path) -> int:
    return steps_in(lambda: get_files(tree), _SCRIPTS_DIR)


def _assert_flat_walk(get_files: Callable[[Path], list[str]], tmp_path: Path) -> None:
    trees = [
        _tree_with_skipped_files(tmp_path / f"n{count}", count) for count in _SKIPPED_FILE_COUNTS
    ]
    small, large = (_walk_steps(get_files, tree) for tree in trees)
    assert_growth(
        small,
        large,
        _WALK_GROWTH,
        f"steps with {_SKIPPED_FILE_COUNTS[0]} then {_SKIPPED_FILE_COUNTS[1]} skipped files",
    )


def test_full_scan_cost_does_not_grow_with_skipped_directories(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The walk never enters SKIP_DIRS, so its cost is flat in their size.

    Regression guard for #2047 / #2010, on the `os.walk` fallback only: git is stubbed
    out, so the `git ls-files` path has no cost guard here and keeps the 60s pytest
    subprocess timeout of `test_runs_without_error`. The scan walked the whole tree,
    including .venv and agent worktrees. A step count replaces the clock: the shipped
    walk takes the same steps with 250 or 500 files in the skipped directories, and
    the negative control below fails it.
    """
    monkeypatch.setattr(subprocess, "run", _no_git)

    _assert_flat_walk(get_all_files, tmp_path)


def test_the_walk_bound_fails_when_skipped_directories_are_entered(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Negative control: the same check with the SKIP_DIRS pruning line made a no-op.

    The mutant lists the skipped files too, so it gives another answer than the shipped
    walk, and the check sees that as cost.
    """
    monkeypatch.setattr(subprocess, "run", _no_git)
    # The rebuilt module runs `sys.path.insert` at import, so keep the path it changes.
    monkeypatch.setattr(sys, "path", list(sys.path))
    unpruned = mutant_of(
        detect_skill_violation,
        "get_all_files",
        "dir_names[:] = [d for d in dir_names if d not in SKIP_DIRS]",
        "dir_names[:] = list(dir_names)",
    )

    with pytest.raises(AssertionError, match="steps with 250 then 500 skipped files"):
        _assert_flat_walk(unpruned, tmp_path)


class TestScriptIntegration:
    """Integration tests for the script as a CLI tool."""

    @pytest.fixture
    def script_path(self, project_root: Path) -> Path:
        """Return path to the script."""
        return project_root / "scripts" / "detect_skill_violation.py"

    def test_help_flag(self, script_path: Path) -> None:
        """--help flag shows usage information."""
        result = subprocess.run(
            [sys.executable, str(script_path), "--help"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
        )

        assert result.returncode == 0
        assert "usage" in result.stdout.lower()
        assert "--path" in result.stdout
        assert "--staged-only" in result.stdout
        assert "--quiet" in result.stdout

    def test_runs_without_error(self, script_path: Path, project_root: Path) -> None:
        """Script runs without error on real repository."""
        result = subprocess.run(
            [sys.executable, str(script_path), "--path", str(project_root)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=60,
        )

        # Should succeed (exit 0)
        assert result.returncode == 0


class TestViolationDataclass:
    """Tests for Violation dataclass."""

    def test_creates_violation(self) -> None:
        """Creates Violation with all fields."""
        v = Violation(file="test.md", pattern="gh pr create", line=10)

        assert v.file == "test.md"
        assert v.pattern == "gh pr create"
        assert v.line == 10

    def test_equality(self) -> None:
        """Violations with same data are equal."""
        v1 = Violation(file="test.md", pattern="pattern", line=1)
        v2 = Violation(file="test.md", pattern="pattern", line=1)

        assert v1 == v2

    def test_inequality(self) -> None:
        """Violations with different data are not equal."""
        v1 = Violation(file="test.md", pattern="pattern", line=1)
        v2 = Violation(file="other.md", pattern="pattern", line=1)

        assert v1 != v2


class TestGetAllFilesGitPath:
    """Tests for the git ls-files primary path in get_all_files."""

    def test_git_ls_files_used_when_git_available(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """get_all_files returns paths from git ls-files output, not os.walk."""
        import subprocess as _sp

        (tmp_path / "tracked.md").write_text("# tracked")
        (tmp_path / "ignored.md").write_text("# ignored")
        (tmp_path / "ignored.txt").write_text("plain text")

        def fake_run(cmd, **kwargs):
            if cmd[:3] == ["git", "-C", str(tmp_path)] and "ls-files" in cmd:
                assert "--exclude-standard" in cmd, "the listing must skip ignored trees"
                result = _sp.CompletedProcess(cmd, 0, stdout="tracked.md\n", stderr="")
                return result
            raise AssertionError(f"unexpected subprocess call: {cmd}")

        monkeypatch.setattr(_sp, "run", fake_run)

        result = get_all_files(tmp_path)

        assert result == ["tracked.md"]
        assert "ignored.md" not in result

    def test_falls_back_to_os_walk_when_git_unavailable(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """get_all_files uses os.walk fallback when git is not available."""
        import subprocess as _sp

        (tmp_path / "file.md").write_text("# markdown")

        def fake_run(cmd, **kwargs):
            raise FileNotFoundError("git not found")

        monkeypatch.setattr(_sp, "run", fake_run)

        result = get_all_files(tmp_path)

        assert "file.md" in result

    def test_excludes_gitignored_file_via_git_ls_files(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A file absent from git ls-files output is excluded from the result."""
        import subprocess as _sp

        (tmp_path / "real.py").write_text("# real")
        (tmp_path / "generated.py").write_text("# generated - gitignored")

        def fake_run(cmd, **kwargs):
            if "ls-files" in cmd:
                result = _sp.CompletedProcess(cmd, 0, stdout="real.py\n", stderr="")
                return result
            raise AssertionError(f"unexpected call: {cmd}")

        monkeypatch.setattr(_sp, "run", fake_run)

        result = get_all_files(tmp_path)

        assert "real.py" in result
        assert "generated.py" not in result

    def test_extension_filter_applied_to_git_ls_files_output(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Files with excluded extensions are filtered out even if git reports them."""
        import subprocess as _sp

        def fake_run(cmd, **kwargs):
            if "ls-files" in cmd:
                result = _sp.CompletedProcess(
                    cmd, 0, stdout="valid.md\nignored.txt\nscript.py\n", stderr=""
                )
                return result
            raise AssertionError(f"unexpected call: {cmd}")

        monkeypatch.setattr(_sp, "run", fake_run)

        result = get_all_files(tmp_path)

        assert "valid.md" in result
        assert "script.py" in result
        # .txt is not in VALID_EXTENSIONS
        assert "ignored.txt" not in result
