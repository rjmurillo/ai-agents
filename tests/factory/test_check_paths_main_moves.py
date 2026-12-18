"""check-paths when the trusted ref changed files after the eval commit."""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

from scripts.factory.loop_core import EXIT_LOGIC, EXIT_OK, JsonObject
from tests.factory.factory_helpers import check_contains, check_equal, git
from tests.factory.paths_helpers import commit, feature, init_repo, run_check_paths, write

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

WORKFLOW = ".github/workflows/main.yml"


def _offending(out: JsonObject) -> list[JsonObject]:
    return cast("list[JsonObject]", out["offending"])


def _branch_off(repo: Path) -> str:
    """Create ``feature`` at the eval commit.

    Returns:
        The eval commit id.
    """
    init_repo(repo)
    feature(repo)
    return git(repo, "rev-parse", "HEAD")


def _main_commit(repo: Path, name: str, text: str = "main") -> None:
    git(repo, "checkout", "-q", "main")
    write(repo, name, text)
    commit(repo, f"main changes {name}")
    git(repo, "checkout", "-q", "feature")


def test_a_protected_file_main_changed_after_base_is_not_blamed_on_the_candidate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    base = _branch_off(tmp_path)
    write(tmp_path, "src/ok.py")
    commit(tmp_path, "fix touches only an allowed file")
    _main_commit(tmp_path, WORKFLOW)
    code, out = run_check_paths(capsys, monkeypatch, tmp_path, base)
    check_equal(code, EXIT_OK, "exit code")
    check_equal(_offending(out), [], "offending")
    check_equal(out["checked"], {"branch": 1, "eval-commits": 0}, "checked")


def test_a_protected_edit_by_the_candidate_is_still_caught_when_main_moved(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    base = _branch_off(tmp_path)
    write(tmp_path, "evals/old.yaml", "tampered")
    commit(tmp_path, "fix edits an eval")
    _main_commit(tmp_path, WORKFLOW)
    code, out = run_check_paths(capsys, monkeypatch, tmp_path, base)
    check_equal(code, EXIT_LOGIC, "exit code")
    check_equal(
        _offending(out),
        [{"path": "evals/old.yaml", "pattern": "evals/**", "diff": "branch"}],
        "offending",
    )


def test_a_candidate_that_conflicts_with_main_exits_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    base = _branch_off(tmp_path)
    write(tmp_path, "keep.txt", "candidate")
    commit(tmp_path, "fix edits keep.txt")
    _main_commit(tmp_path, "keep.txt")
    code, out = run_check_paths(capsys, monkeypatch, tmp_path, base)
    check_equal(code, EXIT_LOGIC, "exit code")
    check_contains(str(out["error"]), "must be rebuilt")
    check_contains(str(out["error"]), "HEAD")


def test_the_payload_names_both_trees(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    base = _branch_off(tmp_path)
    write(tmp_path, "src/ok.py")
    commit(tmp_path, "fix")
    _, out = run_check_paths(capsys, monkeypatch, tmp_path, base)
    expected = git(tmp_path, "merge-tree", "--write-tree", base, "refs/heads/main")
    candidate = git(tmp_path, "merge-tree", "--write-tree", "HEAD", "refs/heads/main")
    check_equal([out["expected_tree"], out["candidate_tree"]], [expected, candidate], "trees")
