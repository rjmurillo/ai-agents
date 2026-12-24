"""Bounded output of the Serena memory worktree-scope advisory (issue #7810).

One mutation scratch worktree once printed 1083 finding lines and hid the two
blocking pre-PR failures. These tests pin the bound: the report grows with
neither the findings in one worktree nor the number of worktrees, the exact
counts survive, and a harness-owned scratch worktree is never a finding.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
_VALIDATION_DIR = REPO_ROOT / "scripts" / "validation"
if str(_VALIDATION_DIR) not in sys.path:
    sys.path.insert(0, str(_VALIDATION_DIR))
import check_serena_memory_worktree_scope as checker

from scripts.testing import mutation_workspace_git
from scripts.validation import serena_scope_report
from scripts.validation.evidence import EvidenceState

_GIT_TEST_TIMEOUT = 30
# Header, named worktrees, the hidden-worktree line, cause, and summary.
_MAX_FINDING_REPORT_LINES = serena_scope_report._MAX_NAMED_WORKTREES + 4


def _report(per_worktree: dict[str, int]) -> checker.ScopeReport:
    return checker.ScopeReport(
        current_worktree="/repo/current",
        other_worktrees_examined=len(per_worktree),
        findings=[
            checker.StrayMemoryFinding(worktree=name, relpath=f".serena/memories/git/m{i:04}.md")
            for name, count in per_worktree.items()
            for i in range(count)
        ],
    )


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=cwd, check=True, timeout=_GIT_TEST_TIMEOUT)


def _repo_with_worktree(tmp_path: Path, worktree: Path) -> Path:
    """Create a real repo with one linked worktree that holds a stray memory."""
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "Test")
    _git(repo, "commit", "-q", "--allow-empty", "-m", "init")
    worktree.parent.mkdir(parents=True, exist_ok=True)
    _git(repo, "worktree", "add", "-q", "--detach", str(worktree))
    stray = worktree / ".serena" / "memories" / "git" / "stray.md"
    stray.parent.mkdir(parents=True)
    stray.write_text("stray\n", encoding="utf-8")
    return repo


# --- format_report: the bound ------------------------------------------------


def test_many_findings_in_one_worktree_print_one_line_with_the_exact_remainder() -> None:
    text = checker.format_report(_report({"/repo/sibling": 1083}))

    named = [line for line in text.splitlines() if line.startswith("  /repo/sibling: ")]
    assert len(named) == 1
    assert named[0].count(".serena/memories/") == serena_scope_report._MAX_NAMED_PATHS
    assert named[0].endswith(f"... and {1083 - serena_scope_report._MAX_NAMED_PATHS} more")
    assert "1083 finding(s)" in text
    assert "--json" in text


def test_many_worktrees_print_a_capped_list_with_the_exact_remainder() -> None:
    text = checker.format_report(_report({f"/repo/w{i:02}": 2 for i in range(40)}))

    hidden = 40 - serena_scope_report._MAX_NAMED_WORKTREES
    assert len(text.splitlines()) == _MAX_FINDING_REPORT_LINES
    assert f"  ... and {hidden} more worktree(s) with {hidden * 2} file(s)" in text.splitlines()


@pytest.mark.parametrize("count", [1, serena_scope_report._MAX_NAMED_PATHS])
def test_findings_at_or_under_the_path_cap_are_all_named(count: int) -> None:
    text = checker.format_report(_report({"/repo/sibling": count}))

    for i in range(count):
        assert f"m{i:04}.md" in text
    assert "more" not in text


def test_worktrees_at_the_cap_are_all_named() -> None:
    names = [f"/repo/w{i}" for i in range(serena_scope_report._MAX_NAMED_WORKTREES)]

    text = checker.format_report(_report(dict.fromkeys(names, 1)))

    assert all(f"  {name}: " in text for name in names)
    assert "more worktree(s)" not in text


def test_json_lists_every_finding_above_both_caps(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The text sends readers to ``--json`` for the full list, so it is never capped."""
    worktrees = serena_scope_report._MAX_NAMED_WORKTREES + 2
    paths = serena_scope_report._MAX_NAMED_PATHS + 2
    report = _report({f"/repo/w{i}": paths for i in range(worktrees)})
    monkeypatch.setattr(checker, "build_scope_report", lambda _root: report)

    assert checker.main(["--repo-root", str(tmp_path), "--json"]) == 1

    assert len(json.loads(capsys.readouterr().out)["findings"]) == worktrees * paths


# --- mutation scratch worktrees ----------------------------------------------


def test_a_real_mutation_scratch_worktree_is_counted_and_not_a_finding(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The path comes from the harness's own ``scratch_directory``, so this
    fails if the harness renames its scratch root and the gate does not follow."""
    scratch = mutation_workspace_git.scratch_directory(tmp_path / "repo") / ("a" * 32)
    if not scratch.is_relative_to(tmp_path):
        pytest.skip("scratch root falls back to the home directory on this machine")
    repo = _repo_with_worktree(tmp_path, scratch)

    outcome = checker.validate_serena_memory_worktree_scope(repo)

    out = capsys.readouterr().out
    assert outcome.state is EvidenceState.PASS
    assert outcome.examined == 0
    assert "stray.md" not in out
    assert "1 mutation scratch worktree(s) skipped" in out


def test_a_contributor_worktree_with_a_similar_name_is_still_reported(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Negative control: only a child of the scratch root is harness-owned."""
    repo = _repo_with_worktree(tmp_path, tmp_path / "fix" / "repo.mutation-worktrees")

    assert checker.main(["--repo-root", str(repo), "--json"]) == 1

    payload = json.loads(capsys.readouterr().out)
    assert [f["relpath"] for f in payload["findings"]] == [".serena/memories/git/stray.md"]
    assert payload["mutation_scratch_worktrees"] == 0


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("/src/repo.mutation-worktrees/" + "a" * 32, True),
        ("/home/u/worktrees/repo-1234abcd.mutation-worktrees/" + "b" * 32, True),
        ("/src/repo/.pytest_cache/mutation-worktrees/legacy-run", True),
        ("/src/mutation-worktrees/feature", False),
        ("/src/repo.mutation-worktrees", False),
        ("/src/repo.mutation-worktrees/id/nested", False),
        ("/src/repo", False),
    ],
)
def test_scratch_worktrees_are_recognized_by_their_parent_directory(
    path: str, expected: bool
) -> None:
    assert checker._is_mutation_scratch(path) is expected


def test_a_clean_report_without_scratch_worktrees_says_nothing_about_them() -> None:
    text = checker.format_report(
        checker.ScopeReport(current_worktree="/repo/current", other_worktrees_examined=3)
    )

    assert "mutation scratch" not in text
