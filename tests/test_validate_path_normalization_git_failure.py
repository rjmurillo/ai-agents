"""What the path normalization scanner does when git gives no file list.

PR #8727: under load the old `git check-ignore` pass hit its time limit. The
scanner then scanned all 18,577 Markdown files, not the 10,281 that git does not
ignore, and blocked the push on an ignored build report. A git that gives no list
now stops the check; it never widens the scan.
"""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import Mock

import pytest

from tests.lib.expectations import expect, expect_equal, expect_in, expect_not_in
from tests.path_normalization_test_helpers import IGNORED_REPORT, LEAK, init_leaking_repo

# Add build/scripts to path for imports
_BUILD_SCRIPTS = Path(__file__).resolve().parent.parent / "build" / "scripts"
sys.path.insert(0, str(_BUILD_SCRIPTS))

import validate_path_normalization as vpn  # noqa: E402


def _gate(root: Path) -> int:
    return vpn.main(["--path", str(root), "--fail-on-violation"])


def test_an_expired_limit_reports_no_violation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    init_leaking_repo(tmp_path)
    hang = Mock(side_effect=vpn.subprocess.TimeoutExpired(cmd="git", timeout=1))
    monkeypatch.setattr(vpn.subprocess, "run", hang)

    expect_equal(_gate(tmp_path), 3)
    out = capsys.readouterr().out
    expect_not_in(IGNORED_REPORT, out)
    expect_in("No file was checked", out)
    expect_in("not an absolute path violation", out)
    expect_in(f"validate_path_normalization.py --path {tmp_path} --fail-on-violation", out)


def test_a_corrupt_index_reports_git_own_words(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    init_leaking_repo(tmp_path)
    (tmp_path / ".git" / "index").write_bytes(b"not an index at all, just bytes")

    expect_equal(_gate(tmp_path), 3)
    out = capsys.readouterr().out
    expect_not_in(IGNORED_REPORT, out)
    expect_in("index file", out)


def test_a_corrupt_index_stops_the_check_of_a_subdirectory(tmp_path: Path) -> None:
    """Only git's words tell this from no repository: cache/ has no .git entry."""
    init_leaking_repo(tmp_path)
    (tmp_path / ".git" / "index").write_bytes(b"not an index at all, just bytes")

    expect_equal(_gate(tmp_path / "cache"), 3)


@pytest.mark.parametrize(
    "error",
    [
        vpn.subprocess.SubprocessError("git died"),
        BlockingIOError("fork: Resource temporarily unavailable"),
        PermissionError("git is not executable"),
    ],
)
def test_a_git_that_cannot_run_stops_the_check(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, error: Exception
) -> None:
    """A busy host can fail to start git. That is not a missing git."""
    init_leaking_repo(tmp_path)
    monkeypatch.setattr(vpn.subprocess, "run", Mock(side_effect=error))

    expect_equal(_gate(tmp_path), 3)


def test_a_damaged_repository_stops_the_check(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Git calls it "not a git repository", the same words as for no repository."""
    init_leaking_repo(tmp_path)
    (tmp_path / ".git" / "HEAD").unlink()

    expect_equal(_gate(tmp_path), 3)
    out = capsys.readouterr().out
    expect_not_in(IGNORED_REPORT, out)
    expect_in("not a git repository", out)


def test_a_repository_without_objects_stops_the_check(tmp_path: Path) -> None:
    init_leaking_repo(tmp_path)
    (tmp_path / ".git" / "objects").rename(tmp_path / "moved-objects")

    expect_equal(_gate(tmp_path), 3)


def _write_dangling_worktree(root: Path) -> None:
    (root / ".git").write_text("gitdir: /nonexistent/worktree\n", encoding="utf-8")
    (root / "doc.md").write_text(LEAK, encoding="utf-8")


def test_a_worktree_with_a_dangling_link_stops_the_check(tmp_path: Path) -> None:
    _write_dangling_worktree(tmp_path)

    expect_equal(_gate(tmp_path), 3)


def test_a_dangling_link_in_the_words_of_other_git_versions_stops_the_check(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Some git versions word this as "not a git repository: <path>"."""
    _write_dangling_worktree(tmp_path)
    failed = Mock(returncode=128, stdout=b"", stderr=b"fatal: not a git repository: /x")
    monkeypatch.setattr(vpn.subprocess, "run", Mock(return_value=failed))

    expect_equal(_gate(tmp_path), 3)


def test_a_warning_from_a_working_git_is_shown(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Git exits 0 when it cannot open a directory, and only stderr says so."""
    warning = "warning: could not open directory 'sub/'"
    done = Mock(returncode=0, stdout=b"", stderr=warning.encode())
    monkeypatch.setattr(vpn.subprocess, "run", Mock(return_value=done))

    expect_equal(_gate(tmp_path), 0)
    expect_in(warning, capsys.readouterr().out)


def test_git_gets_a_time_limit_and_answers_in_english(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Without a limit, a blocked git hangs the push with no output.

    The scanner matches git's English words, so a translated git must not run.
    """
    monkeypatch.setenv("LC_ALL", "de_DE.UTF-8")
    run = Mock(return_value=Mock(returncode=0, stdout=b"", stderr=b""))
    monkeypatch.setattr(vpn.subprocess, "run", run)

    vpn.collect_files(tmp_path, [".md"], [])

    expect_equal(run.call_args.kwargs["timeout"], vpn.GIT_LIST_TIMEOUT_SECONDS)
    expect_equal(run.call_args.kwargs["env"]["LC_ALL"], "C")


def test_no_repository_scans_everything_and_says_so(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))
    (tmp_path / "doc.md").write_text(LEAK, encoding="utf-8")

    expect_equal(_gate(tmp_path), 1)
    out = capsys.readouterr().out
    expect(out.index("WARNING") < out.index("FAILURE"), "the warning must come first")
    expect_in("not a git repository", out)
