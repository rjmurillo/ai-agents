"""Bounded output of the Serena memory worktree-scope advisory (issue #7810).

One mutation scratch worktree once printed 1083 finding lines and hid the two
blocking pre-PR failures. These tests pin the bound: the report grows with
neither the findings in one worktree nor the number of worktrees, the exact
counts survive, and a harness-owned scratch worktree is never a finding.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
_VALIDATION_DIR = REPO_ROOT / "scripts" / "validation"
if str(_VALIDATION_DIR) not in sys.path:
    sys.path.insert(0, str(_VALIDATION_DIR))
import check_serena_memory_worktree_scope as checker

from scripts.testing import mutation_workspace_git
from scripts.validation.evidence import EvidenceState
from scripts.validation.serena_scope_report import (
    MAX_NAMED_PATHS,
    MAX_NAMED_WORKTREES,
    is_mutation_scratch,
)
from tests.gc_real_git import git
from tests.lib.expectations import expect, expect_equal

# Header, named worktrees, the hidden-worktree line, cause, and summary.
_MAX_FINDING_REPORT_LINES = MAX_NAMED_WORKTREES + 4


def _report(worktree_count: int, paths_each: int) -> checker.ScopeReport:
    return checker.ScopeReport(
        current_worktree="/repo/current",
        other_worktrees_examined=worktree_count,
        findings=[
            checker.StrayMemoryFinding(f"/repo/w{w:02}", f".serena/memories/git/m{i:04}.md")
            for w in range(worktree_count)
            for i in range(paths_each)
        ],
    )


def _repo_with_worktree(tmp_path: Path, worktree: Path) -> Path:
    """Create a real repo with one linked worktree that holds a stray memory.

    Returns:
        The main checkout of the new repo.
    """
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "-q")
    git(repo, "config", "user.email", "test@example.com")
    git(repo, "config", "user.name", "Test")
    git(repo, "commit", "-q", "--allow-empty", "-m", "init")
    worktree.parent.mkdir(parents=True, exist_ok=True)
    git(repo, "worktree", "add", "-q", "--detach", str(worktree))
    stray = worktree / ".serena" / "memories" / "git" / "stray.md"
    stray.parent.mkdir(parents=True)
    stray.write_text("stray\n", encoding="utf-8")
    return repo


def test_many_findings_in_one_worktree_print_one_line_with_the_exact_remainder() -> None:
    text = checker.format_report(_report(1, 1083))

    named = [line for line in text.splitlines() if line.startswith("  /repo/w00: ")]
    expect_equal(len(named), 1)
    expect_equal(named[0].count(".serena/memories/"), MAX_NAMED_PATHS)
    expect(named[0].endswith(f"... and {1083 - MAX_NAMED_PATHS} more"), named[0])
    expect("1083 finding(s)" in text, text)
    expect("--json" in text, text)


def test_many_worktrees_print_a_capped_list_with_the_exact_remainder() -> None:
    lines = checker.format_report(_report(40, 2)).splitlines()

    hidden = 40 - MAX_NAMED_WORKTREES
    expect_equal(len(lines), _MAX_FINDING_REPORT_LINES)
    expect_equal(lines[-3], f"  ... and {hidden} more worktree(s) with {hidden * 2} file(s)")


def test_findings_at_both_caps_are_all_named() -> None:
    report = _report(MAX_NAMED_WORKTREES, MAX_NAMED_PATHS)

    text = checker.format_report(report)

    for finding in report.findings:
        expect(f"  {finding.worktree}: " in text, finding.worktree)
        expect(finding.relpath in text, finding.relpath)
    expect(" more" not in text, text)


def test_json_lists_every_finding_above_both_caps(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The text sends readers to ``--json`` for the full list, so it is never capped."""
    report = _report(MAX_NAMED_WORKTREES + 2, MAX_NAMED_PATHS + 2)
    monkeypatch.setattr(checker, "build_scope_report", lambda _root: report)

    expect_equal(checker.main(["--repo-root", str(tmp_path), "--json"]), 1)

    payload = json.loads(capsys.readouterr().out)
    expect_equal(len(payload["findings"]), len(report.findings))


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
    expect_equal((outcome.state, outcome.examined), (EvidenceState.PASS, 0))
    expect("stray.md" not in out, out)
    expect("1 mutation scratch worktree(s) skipped" in out, out)


def test_a_contributor_worktree_with_a_similar_name_is_still_reported(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Negative control: only a child of the scratch root is harness-owned."""
    repo = _repo_with_worktree(tmp_path, tmp_path / "fix" / "repo.mutation-worktrees")

    expect_equal(checker.main(["--repo-root", str(repo), "--json"]), 1)

    payload = json.loads(capsys.readouterr().out)
    expect_equal([f["relpath"] for f in payload["findings"]], [".serena/memories/git/stray.md"])
    expect_equal(payload["mutation_scratch_worktrees"], 0)


@pytest.mark.parametrize(
    "path",
    [
        "/src/repo.mutation-worktrees/" + "a" * 32,
        "/home/u/worktrees/repo-1234abcd.mutation-worktrees/" + "b" * 32,
        "/src/repo/.pytest_cache/mutation-worktrees/legacy-run",
    ],
)
def test_a_child_of_a_scratch_root_is_mutation_scratch(path: str) -> None:
    expect(is_mutation_scratch(path), path)


@pytest.mark.parametrize(
    "path",
    [
        "/src/mutation-worktrees/feature",
        "/src/repo.mutation-worktrees",
        "/src/repo.mutation-worktrees/id/nested",
        "/src/repo",
    ],
)
def test_other_paths_are_not_mutation_scratch(path: str) -> None:
    expect(not is_mutation_scratch(path), path)


def test_a_clean_report_without_scratch_worktrees_says_nothing_about_them() -> None:
    text = checker.format_report(_report(0, 0))

    expect("mutation scratch" not in text, text)
