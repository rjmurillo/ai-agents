"""Stored record for the one fresh ``/review`` invocation per brief.

The ``/review`` loop bound allows one fresh invocation per brief after a round 5
that ends short of ``PASS``. Before ``claim_fresh_invocation.py``, only the
caller's own context knew whether it used that invocation, so a caller that lost
its context could start another one. These tests run the script as a subprocess
against real temporary git repositories: a second process, a linked worktree,
and parallel claimers all see one record. The contract tests check that the
rendered skill and its round-cap resource state the same exit codes.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

TESTS_SKILLS_DIR = str(Path(__file__).resolve().parents[1])
PROJECT_ROOT = Path(__file__).resolve().parents[3]
if TESTS_SKILLS_DIR not in sys.path:
    sys.path.insert(0, TESTS_SKILLS_DIR)

from claude_skills_import import import_skill_script

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git CLI not installed")

SKILL_DIR = PROJECT_ROOT / ".claude" / "skills" / "review"
SCRIPT = SKILL_DIR / "scripts" / "claim_fresh_invocation.py"

mod = import_skill_script(
    ".claude/skills/review/scripts/claim_fresh_invocation.py",
    module_name="claim_fresh_invocation",
)

_GIT_ENV = {
    "GIT_AUTHOR_NAME": "t",
    "GIT_AUTHOR_EMAIL": "t@example.invalid",
    "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@example.invalid",
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_SYSTEM": os.devnull,
}


def _env() -> dict[str, str]:
    return {**os.environ, **_GIT_ENV}


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=_env(),
    ).stdout.strip()


def _run(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args, "--repo", str(repo)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=_env(),
        check=False,
    )


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    path = tmp_path / "repo"
    path.mkdir()
    _git(path, "init", "-q", "-b", "feat/brief-a")
    (path / "a.txt").write_text("a\n", encoding="utf-8")
    _git(path, "add", "a.txt")
    _git(path, "commit", "-q", "-m", "init")
    return path


class TestClaim:
    def test_first_claim_records_and_exits_zero(self, repo: Path) -> None:
        result = _run(repo, "claim")
        assert result.returncode == 0, result.stderr
        payload = json.loads(result.stdout)
        assert payload["result"] == "claimed"
        assert payload["key"] == "feat/brief-a"
        assert payload["head"] == _git(repo, "rev-parse", "HEAD")
        assert _git(repo, "rev-parse", "--verify", payload["ref"])

    def test_second_process_sees_used_and_exits_one(self, repo: Path) -> None:
        assert _run(repo, "claim").returncode == 0
        second = _run(repo, "claim")
        assert second.returncode == 1, second.stderr
        payload = json.loads(second.stdout)
        assert payload["result"] == "used"
        head = _git(repo, "rev-parse", "HEAD")
        assert payload["record"] == f"key: feat/brief-a\nhead: {head}\n"

    def test_claim_survives_new_commits_on_the_brief(self, repo: Path) -> None:
        assert _run(repo, "claim").returncode == 0
        (repo / "b.txt").write_text("b\n", encoding="utf-8")
        _git(repo, "add", "b.txt")
        _git(repo, "commit", "-q", "-m", "fix findings")
        assert _run(repo, "claim").returncode == 1

    def test_linked_worktree_shares_the_record(self, repo: Path, tmp_path: Path) -> None:
        assert _run(repo, "claim").returncode == 0
        other = tmp_path / "wt"
        _git(repo, "worktree", "add", "-q", "--detach", str(other))
        result = _run(other, "claim", "--key", "feat/brief-a")
        assert result.returncode == 1, result.stderr
        assert json.loads(result.stdout)["result"] == "used"

    def test_other_brief_has_its_own_record(self, repo: Path) -> None:
        assert _run(repo, "claim").returncode == 0
        assert _run(repo, "claim", "--key", "feat/brief-b").returncode == 0

    def test_nested_key_names_do_not_collide(self, repo: Path) -> None:
        assert _run(repo, "claim", "--key", "fix").returncode == 0
        nested = _run(repo, "claim", "--key", "fix/foo")
        assert nested.returncode == 0, nested.stderr
        assert _run(repo, "claim", "--key", "fix").returncode == 1

    def test_parallel_claimers_get_exactly_one_zero(self, repo: Path) -> None:
        procs = [
            subprocess.Popen(
                [sys.executable, str(SCRIPT), "claim", "--repo", str(repo)],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=_env(),
            )
            for _ in range(8)
        ]
        codes = sorted(p.wait(timeout=60) for p in procs)
        for proc in procs:
            proc.communicate()
        assert codes.count(0) == 1, codes
        assert set(codes) <= {0, 1, 3}, codes
        assert _run(repo, "claim").returncode == 1

    def test_unborn_branch_records_head_none(self, tmp_path: Path) -> None:
        empty = tmp_path / "empty"
        empty.mkdir()
        _git(empty, "init", "-q", "-b", "main")
        result = _run(empty, "claim")
        assert result.returncode == 0, result.stderr
        assert json.loads(result.stdout)["head"] == "none"


class TestConfigErrors:
    def test_detached_head_without_key_exits_two(self, repo: Path) -> None:
        _git(repo, "checkout", "-q", "--detach")
        result = _run(repo, "claim")
        assert result.returncode == 2
        assert "no brief key" in result.stderr
        assert result.stdout == ""

    def test_detached_head_with_key_claims(self, repo: Path) -> None:
        _git(repo, "checkout", "-q", "--detach")
        assert _run(repo, "claim", "--key", "brief-42").returncode == 0

    def test_blank_key_exits_two(self, repo: Path) -> None:
        result = _run(repo, "claim", "--key", "   ")
        assert result.returncode == 2
        assert "no brief key" in result.stderr

    def test_not_a_repository_exits_two(self, tmp_path: Path) -> None:
        plain = tmp_path / "plain"
        plain.mkdir()
        result = _run(plain, "claim", "--key", "x")
        assert result.returncode == 2
        assert "not a git repository" in result.stderr

    def test_unknown_action_is_a_usage_error(self, repo: Path) -> None:
        assert _run(repo, "status").returncode == 2


class TestReset:
    def test_reset_removes_record_and_allows_a_new_claim(self, repo: Path) -> None:
        assert _run(repo, "claim").returncode == 0
        result = _run(repo, "reset")
        assert result.returncode == 0, result.stderr
        assert json.loads(result.stdout)["result"] == "removed"
        assert _run(repo, "claim").returncode == 0

    def test_reset_without_record_reports_absent(self, repo: Path) -> None:
        result = _run(repo, "reset", "--key", "never-claimed")
        assert result.returncode == 0
        assert json.loads(result.stdout)["result"] == "absent"

    def test_reset_on_detached_head_without_key_exits_two(self, repo: Path) -> None:
        assert _run(repo, "claim").returncode == 0
        _git(repo, "checkout", "-q", "--detach")
        result = _run(repo, "reset")
        assert result.returncode == 2
        assert "no brief key" in result.stderr
        assert _run(repo, "claim", "--key", "feat/brief-a").returncode == 1

    def test_reset_touches_only_its_key(self, repo: Path) -> None:
        assert _run(repo, "claim", "--key", "a").returncode == 0
        assert _run(repo, "claim", "--key", "b").returncode == 0
        assert _run(repo, "reset", "--key", "a").returncode == 0
        assert _run(repo, "claim", "--key", "b").returncode == 1


class TestExternalErrors:
    def test_missing_git_exits_three(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        def _raise(*_args: object, **_kwargs: object) -> None:
            raise FileNotFoundError("git")

        monkeypatch.setattr(mod.subprocess, "run", _raise)
        assert mod.main(["claim", "--key", "x"]) == 3
        assert "record state unknown" in capsys.readouterr().err

    def test_update_ref_failure_without_record_exits_three(
        self, repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        real = mod._git

        def _fake(path: str, *args: str, stdin: str | None = None):
            if args and args[0] == "update-ref":
                return subprocess.CompletedProcess(args, 128, "", "fatal: cannot lock ref")
            return real(path, *args, stdin=stdin)

        monkeypatch.setattr(mod, "_git", _fake)
        assert mod.main(["claim", "--key", "x", "--repo", str(repo)]) == 3
        err = capsys.readouterr().err
        assert "cannot lock ref" in err
        assert "record state unknown" in err

    def test_reset_delete_failure_exits_three(
        self, repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        assert _run(repo, "claim", "--key", "x").returncode == 0
        real = mod._git

        def _fake(path: str, *args: str, stdin: str | None = None):
            if args[:2] == ("update-ref", "-d"):
                return subprocess.CompletedProcess(args, 128, "", "fatal: locked")
            return real(path, *args, stdin=stdin)

        monkeypatch.setattr(mod, "_git", _fake)
        assert mod.main(["reset", "--key", "x", "--repo", str(repo)]) == 3
        assert "locked" in capsys.readouterr().err


class TestSkillContract:
    def test_ref_name_is_hashed_and_valid(self) -> None:
        ref = mod.ref_for_key("fix/../weird key~^:")
        assert ref.startswith("refs/review-fresh/")
        assert len(ref.removeprefix("refs/review-fresh/")) == 64

    def test_rendered_skill_routes_round_five_through_the_claim(self) -> None:
        text = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
        assert "`claim_fresh_invocation.py claim`: exit 0 starts the one fresh invocation" in text
        assert "or the claim does not exit 0." in text
        assert "that fresh invocation also ends its round 5" not in text

    def test_round_cap_resource_lists_every_exit_code(self) -> None:
        text = (SKILL_DIR / "resources" / "round-cap.md").read_text(encoding="utf-8")
        for code in ("`0`", "`1`", "`2`", "`3`"):
            assert f"| {code} |" in text
        assert "in-invocation tracking, no PR-comment marker" not in text
        assert "Only a human checkpoint runs `reset`" in text
        assert "Never invent a key" in text

    def test_contract_and_docs_page_escalate_on_any_nonzero_claim(self) -> None:
        contract = (SKILL_DIR / "resources" / "frozen-finding-contract.md").read_text(
            encoding="utf-8"
        )
        page = (PROJECT_ROOT / "docs" / "skills" / "review.md").read_text(encoding="utf-8")
        for text in (contract, page):
            assert "or the claim does not exit 0" in text
            assert "that fresh invocation also ends its round 5" not in text
        assert "| `claim_fresh_invocation.py` |" in page
