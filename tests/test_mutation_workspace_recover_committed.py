"""Regression tests for recovering a marker whose target changed after the run died (#7809)."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

from scripts.testing import mutation_workspace, mutation_workspace_git
from scripts.testing.mutation_workspace import EXIT_BLOCKED, EXIT_OK, scratch_directory
from tests.build_scripts._skill_mirror_helpers import make_symlink
from tests.test_mutation_workspace_recover_lock import _create_repository, _write_marker_for


def _commit(repo: Path, *paths: str, message: str = "test: change target") -> None:
    subprocess.run(["git", "add", "--all", "--", *paths], cwd=repo, check=True)
    subprocess.run(
        [
            "git",
            "-c",
            "user.name=Mutation Test",
            "-c",
            "user.email=mutation@example.invalid",
            "commit",
            "--quiet",
            "-m",
            message,
        ],
        cwd=repo,
        check=True,
    )


def _stale_run(repo: Path, target: Path, name: str) -> tuple[Path, Path]:
    scratch = scratch_directory(repo) / name
    mutation_workspace_git.add_worktree(repo, scratch)
    return scratch, _write_marker_for(repo, target, scratch, name)


def test_recover_clears_every_marker_after_a_rebase_changes_a_target(tmp_path: Path) -> None:
    repo, target = _create_repository(tmp_path / "repo")
    other = repo / "other.py"
    other.write_text("OTHER = 1\n", encoding="utf-8")
    _commit(repo, "other.py")
    subprocess.run(["git", "branch", "upstream"], cwd=repo, check=True)
    (repo / "feature.py").write_text("FEATURE = 1\n", encoding="utf-8")
    _commit(repo, "feature.py")
    runs = [_stale_run(repo, path, path.stem) for path in (target, other)]
    subprocess.run(["git", "checkout", "--quiet", "-b", "feature"], cwd=repo, check=True)
    subprocess.run(["git", "checkout", "--quiet", "upstream"], cwd=repo, check=True)
    target.write_text("VALUE = 2\n", encoding="utf-8")
    _commit(repo, "target.py")
    subprocess.run(["git", "checkout", "--quiet", "feature"], cwd=repo, check=True)
    subprocess.run(
        [
            "git",
            "-c",
            "user.name=Mutation Test",
            "-c",
            "user.email=mutation@example.invalid",
            "rebase",
            "--quiet",
            "upstream",
        ],
        cwd=repo,
        check=True,
        capture_output=True,
    )

    assert mutation_workspace.main(["recover", "--repo-root", str(repo)]) == EXIT_OK

    assert target.read_text(encoding="utf-8") == "VALUE = 2\n"
    assert not any(path.exists() for run in runs for path in run)
    assert mutation_workspace.check_markers(repo) == EXIT_OK


def _edit_unstaged(repo: Path, target: Path) -> None:
    target.write_text("VALUE = 3\n", encoding="utf-8")


def _edit_staged(repo: Path, target: Path) -> None:
    target.write_text("VALUE = 3\n", encoding="utf-8")
    subprocess.run(["git", "add", "target.py"], cwd=repo, check=True)


def _edit_hidden_from_status(repo: Path, target: Path) -> None:
    subprocess.run(["git", "update-index", "--assume-unchanged", "target.py"], cwd=repo, check=True)
    target.write_text("VALUE = 3\n", encoding="utf-8")


def _edit_line_endings_only(repo: Path, target: Path) -> None:
    (repo / ".git" / "info" / "attributes").write_text("* text=auto eol=lf\n", encoding="utf-8")
    target.write_bytes(b"VALUE = 2\r\n")
    subprocess.run(["git", "add", "target.py"], cwd=repo, check=True, capture_output=True)
    assert not subprocess.check_output(["git", "status", "--porcelain"], cwd=repo)


def _edit_index_only(repo: Path, target: Path) -> None:
    _edit_staged(repo, target)
    target.write_text("VALUE = 2\n", encoding="utf-8")


def _delete_unstaged(repo: Path, target: Path) -> None:
    target.unlink()


def _delete_hidden_from_status(repo: Path, target: Path) -> None:
    subprocess.run(["git", "update-index", "--skip-worktree", "target.py"], cwd=repo, check=True)
    target.unlink()


@pytest.mark.parametrize(
    ("change", "state"),
    [
        (_edit_unstaged, "MODIFIED"),
        (_edit_staged, "MODIFIED"),
        (_edit_hidden_from_status, "MODIFIED"),
        (_edit_line_endings_only, "MODIFIED"),
        (_edit_index_only, "MODIFIED"),
        (_delete_unstaged, "MISSING"),
        (_delete_hidden_from_status, "MISSING"),
    ],
)
def test_recover_refuses_an_uncommitted_change_and_names_the_next_step(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    change: Callable[[Path, Path], None],
    state: str,
) -> None:
    repo, target = _create_repository(tmp_path / "repo")
    scratch, marker = _stale_run(repo, target, "uncommitted")
    target.write_text("VALUE = 2\n", encoding="utf-8")
    _commit(repo, "target.py")
    change(repo, target)

    assert mutation_workspace.main(["recover", "--repo-root", str(repo)]) == EXIT_BLOCKED

    error = capsys.readouterr().err
    assert f"target.py [{state}]" in error
    assert "git diff HEAD -- <path>" in error
    assert "during isolated run" not in error
    assert marker.exists()
    assert scratch.exists()


def test_recover_refuses_when_only_one_of_two_targets_is_committed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo, target = _create_repository(tmp_path / "repo")
    other = repo / "other.py"
    other.write_text("OTHER = 1\n", encoding="utf-8")
    _commit(repo, "other.py")
    scratch, marker = _stale_run(repo, target, "mixed")
    payload = json.loads(marker.read_text(encoding="utf-8"))
    payload["targets"].append(
        {"path": "other.py", "sha256": hashlib.sha256(other.read_bytes()).hexdigest()}
    )
    marker.write_text(json.dumps(payload), encoding="utf-8")
    target.write_text("VALUE = 2\n", encoding="utf-8")
    _commit(repo, "target.py")
    other.write_text("OTHER = 2\n", encoding="utf-8")

    assert mutation_workspace.main(["recover", "--repo-root", str(repo)]) == EXIT_BLOCKED

    error = capsys.readouterr().err
    assert "other.py [MODIFIED]" in error
    assert "target.py [" not in error
    assert "missing or symlinked path" not in error
    assert marker.exists()
    assert scratch.exists()

    target.unlink()
    assert mutation_workspace.main(["recover", "--repo-root", str(repo)]) == EXIT_BLOCKED
    error = capsys.readouterr().err
    assert "target.py [MISSING], other.py [MODIFIED]" in error
    assert "missing or symlinked path" in error


def test_recover_refuses_a_committed_target_while_the_process_runs(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo, target = _create_repository(tmp_path / "repo")
    scratch, marker = _stale_run(repo, target, "live")
    payload = json.loads(marker.read_text(encoding="utf-8"))
    payload["pid"] = os.getpid()
    marker.write_text(json.dumps(payload), encoding="utf-8")
    target.write_text("VALUE = 2\n", encoding="utf-8")
    _commit(repo, "target.py")

    assert mutation_workspace.main(["recover", "--repo-root", str(repo)]) == EXIT_BLOCKED

    assert "still running" in capsys.readouterr().err
    assert marker.exists()
    assert scratch.exists()


def _delete(package: Path) -> None:
    (package / "target.py").rename(package / "renamed.py")


def _replace_file_with_symlink(package: Path) -> None:
    _delete(package)
    make_symlink(package / "target.py", Path("renamed.py"))


def _replace_parent_with_symlink(package: Path) -> None:
    package.rename(package.with_name("moved"))
    make_symlink(package, Path("moved"), directory=True)


@pytest.mark.parametrize(
    "move", [_delete, _replace_file_with_symlink, _replace_parent_with_symlink]
)
def test_recover_refuses_a_target_that_a_commit_removed_or_symlinked(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], move: Callable[[Path], None]
) -> None:
    repo, root_target = _create_repository(tmp_path / "repo")
    package = repo / "package"
    package.mkdir()
    root_target.rename(package / "target.py")
    _commit(repo, ".")
    scratch, marker = _stale_run(repo, package / "target.py", "moved")
    payload = json.loads(marker.read_text(encoding="utf-8"))
    payload["targets"] = [{"path": "package/target.py", "sha256": "0" * 64}]
    marker.write_text(json.dumps(payload), encoding="utf-8")
    move(package)
    _commit(repo, ".")

    assert mutation_workspace.main(["recover", "--repo-root", str(repo)]) == EXIT_BLOCKED

    assert "missing or symlinked path" in capsys.readouterr().err
    assert marker.exists()
    assert scratch.exists()


def test_recover_accepts_the_old_version_put_back_at_a_removed_path(tmp_path: Path) -> None:
    repo, target = _create_repository(tmp_path / "repo")
    scratch, marker = _stale_run(repo, target, "removed")
    original = target.read_bytes()
    target.unlink()
    _commit(repo, "target.py")
    assert mutation_workspace.main(["recover", "--repo-root", str(repo)]) == EXIT_BLOCKED

    target.write_bytes(original)

    assert mutation_workspace.main(["recover", "--repo-root", str(repo)]) == EXIT_OK
    assert not marker.exists()
    assert not scratch.exists()


@pytest.mark.skipif(os.name == "nt", reason="Windows forbids a colon in a file name")
@pytest.mark.parametrize(("name", "lookalike"), [("t[1].py", "t1.py"), (":/t.py", "t.py")])
def test_recover_reads_a_target_name_as_a_literal_path(
    tmp_path: Path, name: str, lookalike: str
) -> None:
    repo, _target = _create_repository(tmp_path / "repo")
    named, other = repo / name, repo / lookalike
    named.parent.mkdir(exist_ok=True)
    for path in (named, other):
        path.write_text("VALUE = 1\n", encoding="utf-8")
    _commit(repo, ".")
    scratch, marker = _stale_run(repo, named, "literal")
    payload = json.loads(marker.read_text(encoding="utf-8"))
    payload["targets"][0]["path"] = name
    marker.write_text(json.dumps(payload), encoding="utf-8")
    named.write_text("VALUE = 2\n", encoding="utf-8")
    _commit(repo, ".")
    other.write_text("VALUE = 9\n", encoding="utf-8")

    assert mutation_workspace.main(["recover", "--repo-root", str(repo)]) == EXIT_OK

    assert not marker.exists()
    assert not scratch.exists()


def test_recover_keeps_the_marker_when_git_cannot_read_head(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    repo, target = _create_repository(tmp_path / "repo")
    scratch, marker = _stale_run(repo, target, "unreadable")
    target.write_text("VALUE = 2\n", encoding="utf-8")
    _commit(repo, "target.py")
    run_git = mutation_workspace_git.run_git

    def fail_ls_tree(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
        if "ls-tree" in args:
            return subprocess.CompletedProcess(args, 128, "", "injected ls-tree failure")
        return run_git(root, *args)

    monkeypatch.setattr(mutation_workspace, "_run_git", fail_ls_tree)

    assert mutation_workspace.main(["recover", "--repo-root", str(repo)]) == EXIT_BLOCKED

    assert "injected ls-tree failure" in capsys.readouterr().err
    assert marker.exists()
    assert scratch.exists()
