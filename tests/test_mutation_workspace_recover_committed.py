"""Regression tests for recovering a marker whose target changed after the run died (#7809)."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from scripts.testing import mutation_workspace, mutation_workspace_git
from scripts.testing.mutation_workspace import EXIT_BLOCKED, EXIT_OK, scratch_directory
from tests.build_scripts._skill_mirror_helpers import make_symlink
from tests.gc_real_git import git
from tests.lib.expectations import expect, expect_equal
from tests.test_mutation_workspace_recover_lock import _create_repository, _write_marker_for

if TYPE_CHECKING:
    from collections.abc import Callable

IDENTITY = ("-c", "user.name=Mutation Test", "-c", "user.email=mutation@example.invalid")
SYMLINK_HINT = "missing or symlinked path"
BROKEN_LS_TREE = ("ls-tree", "no-such-commit")


def _commit(repo: Path) -> None:
    git(repo, "add", "--all")
    git(repo, *IDENTITY, "commit", "--quiet", "-m", "test: change target")


def _stale_run(repo: Path, target: Path, *others: Path) -> tuple[Path, Path]:
    scratch = scratch_directory(repo) / target.stem
    mutation_workspace_git.add_worktree(repo, scratch)
    marker = _write_marker_for(repo, target, scratch, target.stem)
    payload = json.loads(marker.read_text(encoding="utf-8"))
    payload["targets"] = [
        {
            "path": path.relative_to(repo).as_posix(),
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        }
        for path in (target, *others)
    ]
    marker.write_text(json.dumps(payload), encoding="utf-8")
    return scratch, marker


def _expect_cleared(repo: Path, *runs: tuple[Path, Path]) -> None:
    expect_equal(mutation_workspace.main(["recover", "--repo-root", str(repo)]), EXIT_OK)
    expect_equal([path for run in runs for path in run if path.exists()], [])


def _expect_refused(
    repo: Path, run: tuple[Path, Path], capsys: pytest.CaptureFixture[str], *phrases: str
) -> str:
    expect_equal(mutation_workspace.main(["recover", "--repo-root", str(repo)]), EXIT_BLOCKED)
    expect_equal([path for path in run if not path.exists()], [])
    error = capsys.readouterr().err
    expect_equal([phrase for phrase in phrases if phrase not in error], [])
    return error


def test_recover_clears_every_marker_after_a_rebase_changes_a_target(tmp_path: Path) -> None:
    repo, target = _create_repository(tmp_path / "repo")
    other = repo / "other.py"
    other.write_text("OTHER = 1\n", encoding="utf-8")
    _commit(repo)
    git(repo, "branch", "upstream")
    git(repo, "checkout", "--quiet", "-b", "feature")
    (repo / "feature.py").write_text("FEATURE = 1\n", encoding="utf-8")
    _commit(repo)
    runs = [_stale_run(repo, target), _stale_run(repo, other)]
    git(repo, "checkout", "--quiet", "upstream")
    target.write_text("VALUE = 2\n", encoding="utf-8")
    _commit(repo)
    git(repo, "checkout", "--quiet", "feature")
    git(repo, *IDENTITY, "rebase", "--quiet", "upstream")

    _expect_cleared(repo, *runs)

    expect_equal(target.read_text(encoding="utf-8"), "VALUE = 2\n")
    expect_equal(mutation_workspace.check_markers(repo), EXIT_OK)


def _edit_unstaged(target: Path) -> None:
    target.write_text("VALUE = 3\n", encoding="utf-8")


def _edit_staged(target: Path) -> None:
    _edit_unstaged(target)
    git(target.parent, "add", target.name)


def _edit_index_only(target: Path) -> None:
    _edit_staged(target)
    target.write_text("VALUE = 2\n", encoding="utf-8")


def _edit_hidden_from_status(target: Path) -> None:
    git(target.parent, "update-index", "--assume-unchanged", target.name)
    _edit_unstaged(target)


def _edit_line_endings_only(target: Path) -> None:
    attributes = target.parent / ".git" / "info" / "attributes"
    attributes.write_text("* text=auto eol=lf\n", encoding="utf-8")
    target.write_bytes(b"VALUE = 2\r\n")
    git(target.parent, "add", target.name)
    expect_equal(git(target.parent, "status", "--porcelain").stdout, "")


def _delete_unstaged(target: Path) -> None:
    target.unlink()


def _delete_hidden_from_status(target: Path) -> None:
    git(target.parent, "update-index", "--skip-worktree", target.name)
    target.unlink()


@pytest.mark.parametrize(
    ("change", "state"),
    [
        (_edit_unstaged, "MODIFIED"),
        (_edit_staged, "MODIFIED"),
        (_edit_index_only, "MODIFIED"),
        (_edit_hidden_from_status, "MODIFIED"),
        (_edit_line_endings_only, "MODIFIED"),
        (_delete_unstaged, "MISSING"),
        (_delete_hidden_from_status, "MISSING"),
    ],
)
def test_recover_refuses_an_uncommitted_change_and_names_the_next_step(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    change: Callable[[Path], None],
    state: str,
) -> None:
    repo, target = _create_repository(tmp_path / "repo")
    run = _stale_run(repo, target)
    target.write_text("VALUE = 2\n", encoding="utf-8")
    _commit(repo)
    change(target)

    error = _expect_refused(
        repo, run, capsys, f"target.py [{state}]", "git diff HEAD -- <path>", "rerun recover"
    )

    expect("during isolated run" not in error, error)


def test_recover_names_only_the_targets_it_refuses(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo, target = _create_repository(tmp_path / "repo")
    other = repo / "other.py"
    other.write_text("OTHER = 1\n", encoding="utf-8")
    _commit(repo)
    run = _stale_run(repo, target, other)
    target.write_text("VALUE = 2\n", encoding="utf-8")
    _commit(repo)
    other.write_text("OTHER = 2\n", encoding="utf-8")

    error = _expect_refused(repo, run, capsys, "other.py [MODIFIED]")
    expect("target.py [" not in error and SYMLINK_HINT not in error, error)

    target.unlink()
    _expect_refused(repo, run, capsys, "target.py [MISSING], other.py [MODIFIED]", SYMLINK_HINT)


def test_recover_refuses_a_committed_target_while_the_process_runs(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo, target = _create_repository(tmp_path / "repo")
    run = _stale_run(repo, target)
    marker = run[1]
    payload = json.loads(marker.read_text(encoding="utf-8"))
    payload["pid"] = os.getpid()
    marker.write_text(json.dumps(payload), encoding="utf-8")
    target.write_text("VALUE = 2\n", encoding="utf-8")
    _commit(repo)

    _expect_refused(repo, run, capsys, "still running")


def _remove(package: Path) -> None:
    (package / "target.py").rename(package / "renamed.py")


def _replace_file_with_symlink(package: Path) -> None:
    _remove(package)
    make_symlink(package / "target.py", Path("renamed.py"))


def _replace_parent_with_symlink(package: Path) -> None:
    package.rename(package.with_name("moved"))
    (package.with_name("moved") / "target.py").write_text("VALUE = 2\n", encoding="utf-8")
    make_symlink(package, Path("moved"), directory=True)


@pytest.mark.parametrize(
    "replace", [_remove, _replace_file_with_symlink, _replace_parent_with_symlink]
)
def test_recover_clears_a_removed_target_from_the_commit_before_the_removal(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], replace: Callable[[Path], None]
) -> None:
    repo, root_target = _create_repository(tmp_path / "repo")
    target = repo / "package" / "target.py"
    target.parent.mkdir()
    root_target.rename(target)
    _commit(repo)
    run = _stale_run(repo, target)
    target.write_text("VALUE = 2\n", encoding="utf-8")
    _commit(repo)
    replace(target.parent)
    _commit(repo)

    _expect_refused(repo, run, capsys, SYMLINK_HINT)

    # The steps in docs/runbooks/local-hook-failure.md.
    removal = git(repo, "log", "-1", "--format=%H", "--", "package/target.py").stdout.strip()
    git(repo, "switch", "--quiet", "--detach", f"{removal}^")
    _expect_cleared(repo, run)


def test_recover_refuses_an_untracked_file_at_a_removed_path(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo, target = _create_repository(tmp_path / "repo")
    run = _stale_run(repo, target)
    target.unlink()
    _commit(repo)
    target.write_text("VALUE = 3\n", encoding="utf-8")

    _expect_refused(repo, run, capsys, "target.py [MODIFIED]")


@pytest.mark.skipif(os.name == "nt", reason="Windows forbids a colon in a file name")
@pytest.mark.parametrize(("name", "lookalike"), [("t[1].py", "t1.py"), (":/t.py", "t.py")])
def test_recover_reads_a_target_name_as_a_literal_path(
    tmp_path: Path, name: str, lookalike: str
) -> None:
    repo, _target = _create_repository(tmp_path / "repo")
    named, other = repo / name, repo / lookalike
    named.parent.mkdir(exist_ok=True)
    named.write_text("VALUE = 1\n", encoding="utf-8")
    other.write_text("VALUE = 1\n", encoding="utf-8")
    _commit(repo)
    run = _stale_run(repo, named)
    named.write_text("VALUE = 2\n", encoding="utf-8")
    _commit(repo)
    other.write_text("VALUE = 9\n", encoding="utf-8")

    _expect_cleared(repo, run)


def test_recover_keeps_the_marker_when_git_cannot_read_head(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    repo, target = _create_repository(tmp_path / "repo")
    run = _stale_run(repo, target)
    target.write_text("VALUE = 2\n", encoding="utf-8")
    _commit(repo)
    run_git = mutation_workspace_git.run_git

    monkeypatch.setattr(
        mutation_workspace,
        "_run_git",
        lambda root, *args: run_git(root, *(BROKEN_LS_TREE if "ls-tree" in args else args)),
    )

    _expect_refused(repo, run, capsys, "cannot read mutation target from HEAD", "no-such-commit")
