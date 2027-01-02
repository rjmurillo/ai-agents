"""What the path normalization scanner does when git gives no file list."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

# Add build/scripts to path for imports
_BUILD_SCRIPTS = Path(__file__).resolve().parent.parent / "build" / "scripts"
sys.path.insert(0, str(_BUILD_SCRIPTS))

import validate_path_normalization as vpn  # noqa: E402

_LEAK = "leaked /home/runner/x\n"


def _gate(root: Path) -> int:
    return vpn.main(["--path", str(root), "--fail-on-violation"])


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A repository whose only Markdown file is ignored and holds a violation."""
    root = tmp_path / "repo"
    (root / "cache").mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(root)], check=True, capture_output=True)
    (root / ".gitignore").write_text("cache/\n", encoding="utf-8")
    (root / "cache" / "GENERATION-AUDIT.md").write_text(_LEAK, encoding="utf-8")
    return root


class TestASlowGitNeverScansIgnoredFiles:
    """PR #8727: under load the old `git check-ignore` pass hit its time limit.

    The scanner then scanned all 18,577 Markdown files, not the 10,281 that git
    does not ignore, and blocked the push on an ignored build report. A git
    that gives no list now stops the check; it never widens the scan.
    """

    def test_an_expired_limit_reports_no_violation(
        self, repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        def hang(*_args: object, **_kwargs: object) -> None:
            raise subprocess.TimeoutExpired(cmd="git", timeout=1)

        monkeypatch.setattr(vpn.subprocess, "run", hang)

        assert _gate(repo) == 3
        out = capsys.readouterr().out
        assert "GENERATION-AUDIT.md" not in out
        assert "No file was checked" in out
        assert "not an absolute path violation" in out
        assert f"validate_path_normalization.py --path {repo} --fail-on-violation" in out

    def test_a_corrupt_index_reports_git_own_words(
        self, repo: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        (repo / ".git" / "index").write_bytes(b"not an index at all, just bytes")

        assert _gate(repo) == 3
        out = capsys.readouterr().out
        assert "GENERATION-AUDIT.md" not in out
        assert "index" in out

    @pytest.mark.parametrize(
        "error",
        [
            subprocess.SubprocessError("git died"),
            BlockingIOError("fork: Resource temporarily unavailable"),
            PermissionError("git is not executable"),
        ],
    )
    def test_a_git_that_cannot_run_stops_the_check(
        self, repo: Path, monkeypatch: pytest.MonkeyPatch, error: Exception
    ) -> None:
        """A busy host can fail to start git. That is not a missing git."""

        def explode(*_args: object, **_kwargs: object) -> None:
            raise error

        monkeypatch.setattr(vpn.subprocess, "run", explode)

        assert _gate(repo) == 3

    def test_a_damaged_repository_stops_the_check(
        self, repo: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Git calls it "not a git repository", the same words as for no repository."""
        (repo / ".git" / "HEAD").write_text("", encoding="utf-8")

        assert _gate(repo) == 3
        out = capsys.readouterr().out
        assert "GENERATION-AUDIT.md" not in out
        assert "not a git repository" in out

    @pytest.mark.parametrize("older_git", [False, True])
    def test_a_worktree_with_a_dangling_link_stops_the_check(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, older_git: bool
    ) -> None:
        """Some git versions word this as "not a git repository: <path>"."""
        (tmp_path / ".git").write_text("gitdir: /nonexistent/worktree\n", encoding="utf-8")
        (tmp_path / "doc.md").write_text(_LEAK, encoding="utf-8")
        if older_git:
            failed = subprocess.CompletedProcess(
                args=[], returncode=128, stdout=b"", stderr=b"fatal: not a git repository: /x"
            )
            monkeypatch.setattr(vpn.subprocess, "run", lambda *_a, **_k: failed)

        assert _gate(tmp_path) == 3

    def test_a_warning_from_a_working_git_is_shown(
        self, repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Git exits 0 when it cannot open a directory, and only stderr says so."""
        done = subprocess.CompletedProcess(
            args=[], returncode=0, stdout=b"", stderr=b"warning: could not open directory 'sub/'"
        )
        monkeypatch.setattr(vpn.subprocess, "run", lambda *_a, **_k: done)

        assert _gate(repo) == 0
        assert "could not open directory 'sub/'" in capsys.readouterr().out

    def test_git_gets_a_time_limit(self, repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """Without a limit, a blocked git hangs the push with no output."""
        seen: dict[str, object] = {}
        real_run = subprocess.run

        def capture(*args, **kwargs):
            seen.update(kwargs)
            return real_run(*args, **kwargs)  # subprocess-encoding: strict-ok

        monkeypatch.setattr(vpn.subprocess, "run", capture)
        vpn.collect_files(repo, [".md"], [])

        assert seen.get("timeout") == vpn.GIT_LIST_TIMEOUT_SECONDS

    def test_no_repository_scans_everything_and_says_so(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))
        (tmp_path / "doc.md").write_text(_LEAK, encoding="utf-8")

        assert _gate(tmp_path) == 1
        out = capsys.readouterr().out
        assert out.index("WARNING") < out.index("FAILURE")
        assert "not a git repository" in out
