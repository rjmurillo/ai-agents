#!/usr/bin/env python3
"""Tests for the --diff-scope flag in scan_principles."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

from tests.require_support import require, require_equal

TESTS_SKILLS_DIR = str(Path(__file__).resolve().parents[1])
if TESTS_SKILLS_DIR not in sys.path:
    sys.path.insert(0, TESTS_SKILLS_DIR)

from claude_skills_import import import_skill_script

from tests.skills.diff_scope_repo import DiffFileSelectionContract, make_repo_with_diff, run_git

core = import_skill_script(
    ".claude/skills/review/scripts/scan_principles_core.py",
    module_name="scan_principles_core",
)
mod = import_skill_script(".claude/skills/review/scripts/scan_principles.py")
get_diff_files = mod.get_diff_files
main = mod.main
EXIT_SUCCESS = mod.EXIT_SUCCESS
EXIT_ERROR = mod.EXIT_ERROR
EXIT_VIOLATIONS = mod.EXIT_VIOLATIONS


class TestGetDiffFiles(DiffFileSelectionContract):
    """Tests for diff-scoped file selection (--diff-scope)."""

    get_diff_files = staticmethod(get_diff_files)
    governance_doc = core.GOVERNANCE_DOC

    def test_raises_when_git_missing(self) -> None:
        with patch.object(core.subprocess, "run", side_effect=FileNotFoundError):
            with pytest.raises(RuntimeError):
                get_diff_files("main")

    def test_raises_on_unknown_base(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        # An unknown base makes git exit non-zero. That is a failure, not an
        # empty diff: returning [] would let a standards pre-flight pass without
        # scanning. The function must surface the failure.
        make_repo_with_diff(tmp_path, core.GOVERNANCE_DOC)
        monkeypatch.chdir(tmp_path)
        with pytest.raises(RuntimeError):
            get_diff_files("does-not-exist")

    def test_rejects_dash_base(self) -> None:
        # CWE-88: a base starting with "-" would be parsed by git as an option.
        with pytest.raises(ValueError):
            get_diff_files("--output=/tmp/pwn")

    def test_rejects_empty_base(self) -> None:
        with pytest.raises(ValueError):
            get_diff_files("")

    def test_drops_traversal_paths(self) -> None:
        completed = subprocess.CompletedProcess(
            args=[],
            returncode=0,
            stdout="changed.py\n../escape.py\nfoo/../bar.py\n",
        )
        with (
            patch.object(core, "_git_root", return_value="/repo"),
            patch.object(core.subprocess, "run", return_value=completed),
        ):
            result = get_diff_files("main")
        assert result == ["/repo/changed.py"]


class TestMainDiffScope:
    """Tests for the --diff-scope main entry path."""

    def test_diff_scope_scans_only_changed_files(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        make_repo_with_diff(tmp_path, core.GOVERNANCE_DOC)
        # A pre-existing shell script on the base would trip GP-001 on a
        # whole-tree scan, but it is not in the diff so --diff-scope ignores it.
        (tmp_path / "legacy.sh").write_text("echo hi\n", encoding="utf-8")
        run_git(tmp_path, "checkout", "main")
        run_git(tmp_path, "add", "legacy.sh")
        run_git(tmp_path, "commit", "-m", "legacy shell on main")
        run_git(tmp_path, "checkout", "feature")
        run_git(tmp_path, "rebase", "main")
        monkeypatch.chdir(tmp_path)
        with patch("sys.argv", ["scan_principles.py", "--diff-scope", "main"]):
            result = main()
        assert result == EXIT_SUCCESS

    def test_diff_scope_flags_violation_in_changed_file(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        make_repo_with_diff(tmp_path, core.GOVERNANCE_DOC)
        # Add a new shell script in the diff: GP-001 (script-language) is an error.
        (tmp_path / "added.sh").write_text("echo added\n", encoding="utf-8")
        run_git(tmp_path, "add", "added.sh")
        run_git(tmp_path, "commit", "-m", "add shell script")
        monkeypatch.chdir(tmp_path)
        with patch("sys.argv", ["scan_principles.py", "--diff-scope", "main"]):
            result = main()
        assert result == EXIT_VIOLATIONS

    def test_diff_scope_unknown_base_returns_error(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # A git failure must surface as EXIT_ERROR, never a false EXIT_SUCCESS.
        make_repo_with_diff(tmp_path, core.GOVERNANCE_DOC)
        monkeypatch.chdir(tmp_path)
        with patch("sys.argv", ["scan_principles.py", "--diff-scope", "does-not-exist"]):
            result = main()
        assert result == EXIT_ERROR

    def test_diff_scope_dash_base_returns_error(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        make_repo_with_diff(tmp_path, core.GOVERNANCE_DOC)
        monkeypatch.chdir(tmp_path)
        with patch("sys.argv", ["scan_principles.py", "--diff-scope=--bad"]):
            result = main()
        assert result == EXIT_ERROR

    def test_diff_scope_empty_base_returns_error(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # An empty base (e.g. ship/review passing "$BASE_BRANCH" while unset) must
        # error, not silently fall through to a full-repository scan.
        make_repo_with_diff(tmp_path, core.GOVERNANCE_DOC)
        monkeypatch.chdir(tmp_path)
        with patch("sys.argv", ["scan_principles.py", "--diff-scope", ""]):
            result = main()
        assert result == EXIT_ERROR

    def test_diff_scope_catches_violation_from_subdirectory(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # Diff paths are repo-root-relative; anchoring them to the git root means
        # the scan still finds them when cwd is a subdirectory. Without the
        # anchor the file would be skipped and the gate would pass falsely.
        make_repo_with_diff(tmp_path, core.GOVERNANCE_DOC)
        (tmp_path / "added.sh").write_text("echo added\n", encoding="utf-8")
        run_git(tmp_path, "add", "added.sh")
        run_git(tmp_path, "commit", "-m", "add shell script")
        subdir = tmp_path / "nested"
        subdir.mkdir()
        monkeypatch.chdir(subdir)
        with patch("sys.argv", ["scan_principles.py", "--diff-scope", "main"]):
            result = main()
        assert result == EXIT_VIOLATIONS


def test_output_option_writes_the_report_text_without_an_added_newline(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """``--output`` writes the text of standard output, less the last newline."""
    make_repo_with_diff(tmp_path, core.GOVERNANCE_DOC)
    monkeypatch.chdir(tmp_path)
    argv = ["scan_principles.py", "--diff-scope", "main", "--format", "json"]
    with patch("sys.argv", argv):
        main()
    printed = capsys.readouterr().out
    target = tmp_path / "reports" / "new" / "scan.json"
    with patch("sys.argv", [*argv, "--output", str(target)]):
        result = main()
    require_equal(result, EXIT_SUCCESS)
    expected = printed.removesuffix("\n").replace("\n", os.linesep)
    require_equal(target.read_bytes(), expected.encode("utf-8"))
    written_line = f"golden-principles: results written to {target}\n"
    require_equal(capsys.readouterr().out, written_line)


def test_output_option_refuses_a_path_that_ends_with_a_separator(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """``--output out/`` fails, and no file named ``out`` appears in its place."""
    make_repo_with_diff(tmp_path, core.GOVERNANCE_DOC)
    monkeypatch.chdir(tmp_path)
    target = tmp_path / "reports" / "out"
    output = f"{target}{os.sep}"
    argv = ["scan_principles.py", "--diff-scope", "main", "--output", output]
    with patch("sys.argv", argv), pytest.raises(OSError, match="reports"):
        main()
    require(not target.exists(), f"{target} exists after the refused write")
