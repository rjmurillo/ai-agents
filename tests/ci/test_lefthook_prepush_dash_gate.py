"""The branch-wide em/en-dash scan, from the `branch-dashes` command down to git.

Issue #5086. The em/en-dash prohibition (`.claude/rules/universal.md` MUST NOT
4) is the repository's most-flagged defect class. CI runs the scan as the pre_pr
gate `Em/en-dash Prohibition`, and the pre-commit hook checks staged files. The
pre-push job that ran the same scan left the hook on 2027-01-01, so these tests
drive the on-demand command. Git is the boundary being exercised and is not
mocked; only `_resolve_branch_base_ref` is, because base-ref resolution has its
own coverage and reaches the network through `gh pr view`.

Coverage:

- positive: an authored markdown file carrying U+2014 fails the job.
- negative: a clean branch passes, and the `tests/hooks/fixtures/` carve-out
  keeps passing even when those fixtures carry the prohibited bytes.
- edge: a violation in a vendored path does not fail the job.
- negative control: with the validator stubbed out, the file that fails above
  passes, so the exit code comes from the check rather than from anything else
  the job does.
- wiring: a CI job owns the gate that runs the same scan.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from tests.ci.count_ratchet_git_harness import commit_all, git_stdout, init_repo

REPO_ROOT = Path(__file__).resolve().parents[2]
_VALIDATION_DIR = REPO_ROOT / "scripts" / "validation"
if str(_VALIDATION_DIR) not in sys.path:
    sys.path.insert(0, str(_VALIDATION_DIR))

import checks_dash  # noqa: E402
import git_hook_policy  # noqa: E402
import pre_pr_sequence  # noqa: E402

GATE_NAME = "Em/en-dash Prohibition"

# Written as escapes so this file does not itself carry the prohibited bytes;
# `checks_dash.py` spells its own regex the same way (issue #1923, REQ-006).
EM_DASH = "\u2014"
EN_DASH = "\u2013"


def _repo_with(tmp_path: Path, files: dict[str, str]) -> tuple[Path, str]:
    """A repo whose base commit is clean and whose branch adds ``files``."""
    repo = tmp_path / "repo"
    repo.mkdir()
    init_repo(repo)
    (repo / "README.md").write_text("base\n", encoding="utf-8")
    commit_all(repo, "base")
    base = git_stdout(repo, "rev-parse", "HEAD")
    for relpath, text in files.items():
        target = repo / relpath
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    commit_all(repo, "branch work")
    return repo, base


def _run_job(repo: Path) -> int:
    return git_hook_policy.main(["--repo-root", str(repo), "branch-dashes"])


@pytest.fixture
def pinned_base(monkeypatch: pytest.MonkeyPatch) -> None:
    """Route the scan's base-ref resolution at the fixture repo's base commit.

    The real resolver consults `gh pr view` and the checkout's remotes, neither
    of which exists in a `tmp_path` repository.
    """

    def _resolve(repo_root: Path) -> str:
        return git_stdout(repo_root, "rev-parse", "HEAD~1")

    monkeypatch.setattr(checks_dash, "_resolve_branch_base_ref", _resolve)


class TestTheJobCatchesWhatItIsFor:
    def test_an_authored_markdown_dash_fails_the_job(
        self, tmp_path: Path, pinned_base: None, capsys: pytest.CaptureFixture[str]
    ) -> None:
        repo, _ = _repo_with(tmp_path, {"docs/guide.md": f"one{EM_DASH}two\n"})
        assert _run_job(repo) == 1
        # docs/guide.md is written under tmp_path by this test, not tracked.
        out = capsys.readouterr().out
        assert "docs/guide.md:1" in out  # citation-freshness: ignore -- fixture path

    def test_an_en_dash_fails_too(self, tmp_path: Path, pinned_base: None) -> None:
        repo, _ = _repo_with(tmp_path, {"docs/guide.md": f"pages 1{EN_DASH}9\n"})
        assert _run_job(repo) == 1

    def test_a_clean_branch_passes(self, tmp_path: Path, pinned_base: None) -> None:
        repo, _ = _repo_with(tmp_path, {"docs/guide.md": "no prohibited bytes\n"})
        assert _run_job(repo) == 0


class TestTheCarveOutsSurvive:
    """`tests/hooks/fixtures/` carries the prohibited bytes on purpose."""

    def test_the_fixture_prefix_stays_exempt(self, tmp_path: Path, pinned_base: None) -> None:
        repo, _ = _repo_with(
            tmp_path,
            {"tests/hooks/fixtures/dashy.md": f"fixture{EM_DASH}content\n"},
        )
        assert _run_job(repo) == 0, (
            "tests/hooks/fixtures/ must stay exempt: those files carry U+2014 "
            "and U+2013 to exercise the detection logic, and flagging them "
            "would fail every push that touches the dash-guard test suite "
            "(.claude/rules/universal.md MUST NOT 4 carve-out)."
        )

    def test_a_vendored_path_stays_exempt(self, tmp_path: Path, pinned_base: None) -> None:
        repo, _ = _repo_with(tmp_path, {"node_modules/pkg/README.md": f"vendor{EM_DASH}text\n"})
        assert _run_job(repo) == 0

    def test_the_carve_out_does_not_swallow_a_sibling_path(
        self, tmp_path: Path, pinned_base: None
    ) -> None:
        """Control for the two above: the prefix match must not be a substring.

        A file whose path merely contains the fixture directory's name is
        authored content and must still fail, or the exemptions above would be
        passing for the wrong reason.
        """
        repo, _ = _repo_with(tmp_path, {"docs/tests/hooks/fixtures/note.md": f"a{EM_DASH}b\n"})
        assert _run_job(repo) == 1


class TestTheFailureComesFromTheCheck:
    def test_stubbing_the_validator_out_makes_the_failing_case_pass(
        self, tmp_path: Path, pinned_base: None, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Negative control: remove the check and the job stops failing.

        Without this, every assertion above would hold just as well if the job
        exited non-zero for some unrelated reason.
        """
        repo, _ = _repo_with(tmp_path, {"docs/guide.md": f"one{EM_DASH}two\n"})
        assert _run_job(repo) == 1
        monkeypatch.setattr(checks_dash, "validate_dash_prohibition", lambda _root: True)
        assert _run_job(repo) == 0


def test_a_ci_job_owns_the_gate() -> None:
    (gate,) = [gate for gate in pre_pr_sequence._SEQUENCE if gate.name == GATE_NAME]
    assert gate.ci_owned_by
