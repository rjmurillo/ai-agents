"""Regression tests for recovering a stale marker and its scratch worktree."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import time
from collections.abc import Callable
from pathlib import Path

import pytest

from scripts.testing import mutation_workspace, mutation_workspace_git, mutation_workspace_recovery
from scripts.testing.mutation_workspace import (
    EXIT_BLOCKED,
    EXIT_OK,
    MutationWorkspaceError,
    marker_directory,
    scratch_directory,
)


def _create_repository(path: Path) -> tuple[Path, Path]:
    path.mkdir()
    target = path / "target.py"
    target.write_text("VALUE = 1\n", encoding="utf-8")
    commands = (
        ("init", "--quiet"),
        ("add", "target.py"),
        (
            "-c",
            "user.name=Mutation Test",
            "-c",
            "user.email=mutation@example.invalid",
            "commit",
            "--quiet",
            "-m",
            "test: initialize repository",
        ),
    )
    for command in commands:
        subprocess.run(["git", *command], cwd=path, check=True)
    return path, target


def _write_marker_for(
    repo: Path, target: Path, scratch: Path, name: str, *, age_seconds: float = 3600
) -> Path:
    marker_root = marker_directory(repo)
    marker_root.mkdir(parents=True, exist_ok=True)
    marker = marker_root / f"{name}.json"
    marker.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "pid": 999_999_999,
                "repo_root": str(repo),
                "scratch_worktree": str(scratch),
                "targets": [
                    {
                        "path": target.name,
                        "sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    aged = time.time() - age_seconds
    os.utime(marker, (aged, aged))
    return marker


def _add_locked_worktree(repo: Path, name: str, reason: str) -> Path:
    scratch = scratch_directory(repo) / name
    mutation_workspace_git.add_worktree(repo, scratch)
    subprocess.run(
        ["git", "worktree", "lock", "--reason", reason, str(scratch)],
        cwd=repo,
        check=True,
        capture_output=True,
    )
    return scratch


def test_recover_clears_a_worktree_locked_as_initializing(tmp_path: Path) -> None:
    repo, target = _create_repository(tmp_path / "repo")
    scratch = _add_locked_worktree(repo, "stale-init", "initializing")
    marker = _write_marker_for(repo, target, scratch, "stale-init")

    assert mutation_workspace.main(["recover", "--repo-root", str(repo)]) == EXIT_OK

    assert not marker.exists()
    assert not scratch.exists()
    assert mutation_workspace.check_markers(repo) == EXIT_OK


def test_recover_keeps_a_worktree_with_a_different_lock_and_exits_nonzero(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo, target = _create_repository(tmp_path / "repo")
    scratch = _add_locked_worktree(repo, "held", "held by another tool")
    marker = _write_marker_for(repo, target, scratch, "held")

    assert mutation_workspace.main(["recover", "--repo-root", str(repo)]) == EXIT_BLOCKED

    error = capsys.readouterr().err
    assert "git worktree unlock" in error
    assert marker.exists()
    assert scratch.exists()
    subprocess.run(["git", "worktree", "unlock", str(scratch)], cwd=repo, check=True)


def test_recover_refuses_a_modified_target_even_when_locked_as_initializing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo, target = _create_repository(tmp_path / "repo")
    scratch = _add_locked_worktree(repo, "leaked", "initializing")
    marker = _write_marker_for(repo, target, scratch, "leaked")
    target.write_text("VALUE = 2\n", encoding="utf-8")

    assert mutation_workspace.main(["recover", "--repo-root", str(repo)]) == EXIT_BLOCKED

    assert "MODIFIED" in capsys.readouterr().err
    assert marker.exists()
    assert scratch.exists()
    subprocess.run(["git", "worktree", "unlock", str(scratch)], cwd=repo, check=True)


def test_unlock_stale_worktree_never_touches_a_worktree_outside_scratch(
    tmp_path: Path,
) -> None:
    repo, _target = _create_repository(tmp_path / "repo")
    outside = tmp_path / "outside-worktree"
    subprocess.run(
        ["git", "worktree", "add", "--detach", str(outside), "HEAD"],
        cwd=repo,
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "worktree", "lock", "--reason", "initializing", str(outside)],
        cwd=repo,
        check=True,
    )

    with pytest.raises(MutationWorkspaceError, match="outside"):
        mutation_workspace_git.unlock_stale_worktree(repo, outside, 0.0)

    listing = subprocess.run(
        ["git", "worktree", "list", "--porcelain"],
        cwd=repo,
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    assert "locked initializing" in listing


def test_unlock_stale_worktree_reports_false_for_an_unlocked_worktree(
    tmp_path: Path,
) -> None:
    repo, _target = _create_repository(tmp_path / "repo")
    scratch = scratch_directory(repo) / "plain"
    mutation_workspace_git.add_worktree(repo, scratch)

    assert mutation_workspace_git.unlock_stale_worktree(repo, scratch, 0.0) is False

    mutation_workspace_git.remove_worktree(repo, scratch)


def test_recover_waits_while_the_initializing_marker_is_young(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo, target = _create_repository(tmp_path / "repo")
    scratch = _add_locked_worktree(repo, "young", "initializing")
    marker = _write_marker_for(repo, target, scratch, "young", age_seconds=1)

    assert mutation_workspace.main(["recover", "--repo-root", str(repo)]) == EXIT_BLOCKED

    assert "still initializing" in capsys.readouterr().err
    assert marker.exists()
    assert scratch.exists()
    subprocess.run(["git", "worktree", "unlock", str(scratch)], cwd=repo, check=True)


def test_recover_keeps_a_lock_reason_that_only_contains_initializing(
    tmp_path: Path,
) -> None:
    repo, target = _create_repository(tmp_path / "repo")
    scratch = _add_locked_worktree(repo, "padded", " initializing ")
    marker = _write_marker_for(repo, target, scratch, "padded")

    assert mutation_workspace.main(["recover", "--repo-root", str(repo)]) == EXIT_BLOCKED

    assert marker.exists()
    assert scratch.exists()
    subprocess.run(["git", "worktree", "unlock", str(scratch)], cwd=repo, check=True)


def _add_half_created_worktree(repo: Path, name: str) -> tuple[Path, Path]:
    """Add a worktree, then strip the admin files git writes last (issue #6717)."""
    scratch = scratch_directory(repo) / name
    mutation_workspace_git.add_worktree(repo, scratch)
    pointer = (scratch / ".git").read_text(encoding="utf-8").strip()
    admin = Path(pointer.removeprefix("gitdir:").strip())
    for leftover in ("commondir", "index", "ORIG_HEAD"):
        (admin / leftover).unlink(missing_ok=True)
    return scratch, admin


def _registered(repo: Path) -> str:
    return subprocess.run(
        ["git", "worktree", "list", "--porcelain"],
        cwd=repo,
        check=True,
        capture_output=True,
        text=True,
    ).stdout


def test_recover_clears_a_half_created_worktree_and_names_what_it_removed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo, target = _create_repository(tmp_path / "repo")
    scratch, admin = _add_half_created_worktree(repo, "half")
    marker = _write_marker_for(repo, target, scratch, "half")

    assert mutation_workspace.main(["recover", "--repo-root", str(repo)]) == EXIT_OK

    error = capsys.readouterr().err
    assert str(scratch) in error
    assert str(admin) in error
    assert not marker.exists()
    assert not scratch.exists()
    assert not admin.exists()
    assert str(scratch) not in _registered(repo)
    assert mutation_workspace.check_markers(repo) == EXIT_OK


def test_recover_clears_a_half_created_worktree_whose_directory_is_gone(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo, target = _create_repository(tmp_path / "repo")
    scratch, admin = _add_half_created_worktree(repo, "gone")
    marker = _write_marker_for(repo, target, scratch, "gone")
    shutil.rmtree(scratch)

    assert mutation_workspace.main(["recover", "--repo-root", str(repo)]) == EXIT_OK

    error = capsys.readouterr().err
    assert str(admin) in error
    assert not marker.exists()
    assert not admin.exists()


def test_recover_refuses_a_modified_target_for_a_half_created_worktree(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo, target = _create_repository(tmp_path / "repo")
    scratch, admin = _add_half_created_worktree(repo, "modified")
    marker = _write_marker_for(repo, target, scratch, "modified")
    target.write_text("VALUE = 2\n", encoding="utf-8")

    assert mutation_workspace.main(["recover", "--repo-root", str(repo)]) == EXIT_BLOCKED

    assert "MODIFIED" in capsys.readouterr().err
    assert marker.exists()
    assert scratch.exists()
    assert admin.exists()


def test_recover_waits_while_a_half_created_worktree_marker_is_young(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo, target = _create_repository(tmp_path / "repo")
    scratch, admin = _add_half_created_worktree(repo, "young-half")
    marker = _write_marker_for(repo, target, scratch, "young-half", age_seconds=1)

    assert mutation_workspace.main(["recover", "--repo-root", str(repo)]) == EXIT_BLOCKED

    assert "half created" in capsys.readouterr().err
    assert marker.exists()
    assert scratch.exists()
    assert admin.exists()


def test_discard_half_created_worktree_leaves_a_healthy_worktree_alone(
    tmp_path: Path,
) -> None:
    repo, _target = _create_repository(tmp_path / "repo")
    scratch = scratch_directory(repo) / "healthy"
    mutation_workspace_git.add_worktree(repo, scratch)

    assert mutation_workspace_recovery.discard_half_created_worktree(repo, scratch, 0.0) == ()

    assert scratch.exists()
    assert str(scratch) in _registered(repo)
    mutation_workspace_git.remove_worktree(repo, scratch)


def test_discard_half_created_worktree_leaves_a_locked_entry_alone(
    tmp_path: Path,
) -> None:
    repo, _target = _create_repository(tmp_path / "repo")
    scratch, admin = _add_half_created_worktree(repo, "locked-half")
    subprocess.run(
        ["git", "worktree", "lock", "--reason", "held by another tool", str(scratch)],
        cwd=repo,
        check=True,
        capture_output=True,
    )

    assert mutation_workspace_recovery.discard_half_created_worktree(repo, scratch, 0.0) == ()

    assert scratch.exists()
    assert admin.exists()


def test_discard_half_created_worktree_never_touches_a_path_outside_scratch(
    tmp_path: Path,
) -> None:
    repo, _target = _create_repository(tmp_path / "repo")
    outside = tmp_path / "outside-worktree"
    subprocess.run(
        ["git", "worktree", "add", "--detach", str(outside), "HEAD"],
        cwd=repo,
        check=True,
        capture_output=True,
    )
    pointer = (outside / ".git").read_text(encoding="utf-8").strip()
    admin = Path(pointer.removeprefix("gitdir:").strip())
    (admin / "commondir").unlink()

    with pytest.raises(MutationWorkspaceError, match="outside"):
        mutation_workspace_recovery.discard_half_created_worktree(repo, outside, 0.0)

    assert outside.exists()
    assert admin.exists()


def test_recover_leaves_an_unrelated_prunable_worktree_entry_alone(
    tmp_path: Path,
) -> None:
    repo, target = _create_repository(tmp_path / "repo")
    scratch, admin = _add_half_created_worktree(repo, "half-with-neighbor")
    other = scratch_directory(repo) / "other"
    mutation_workspace_git.add_worktree(repo, other)
    other_admin = Path(
        (other / ".git").read_text(encoding="utf-8").strip().removeprefix("gitdir:").strip()
    )
    shutil.rmtree(other)
    marker = _write_marker_for(repo, target, scratch, "half-with-neighbor")

    assert mutation_workspace.main(["recover", "--repo-root", str(repo)]) == EXIT_OK

    assert not marker.exists()
    assert not admin.exists()
    assert other_admin.exists()


def test_recover_refuses_a_replacement_directory_at_the_scratch_path(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo, target = _create_repository(tmp_path / "repo")
    scratch, admin = _add_half_created_worktree(repo, "replaced")
    marker = _write_marker_for(repo, target, scratch, "replaced")
    shutil.rmtree(scratch)
    scratch.mkdir()
    (scratch / "notes.txt").write_text("unrelated work\n", encoding="utf-8")

    assert mutation_workspace.main(["recover", "--repo-root", str(repo)]) == EXIT_BLOCKED

    assert "not the interrupted checkout" in capsys.readouterr().err
    assert (scratch / "notes.txt").exists()
    assert admin.exists()
    assert marker.exists()


def test_recover_refuses_a_replacement_repository_at_the_scratch_path(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo, target = _create_repository(tmp_path / "repo")
    scratch, admin = _add_half_created_worktree(repo, "replaced-repo")
    marker = _write_marker_for(repo, target, scratch, "replaced-repo")
    shutil.rmtree(scratch)
    (scratch / ".git").mkdir(parents=True)

    assert mutation_workspace.main(["recover", "--repo-root", str(repo)]) == EXIT_BLOCKED

    assert "not the interrupted checkout" in capsys.readouterr().err
    assert (scratch / ".git").is_dir()
    assert admin.exists()
    assert marker.exists()


def test_recover_clears_an_empty_directory_left_at_the_scratch_path(
    tmp_path: Path,
) -> None:
    repo, target = _create_repository(tmp_path / "repo")
    scratch, admin = _add_half_created_worktree(repo, "empty")
    marker = _write_marker_for(repo, target, scratch, "empty")
    shutil.rmtree(scratch)
    scratch.mkdir()

    assert mutation_workspace.main(["recover", "--repo-root", str(repo)]) == EXIT_OK

    assert not marker.exists()
    assert not scratch.exists()
    assert not admin.exists()


def test_recover_clears_a_half_created_worktree_with_a_relative_backlink(
    tmp_path: Path,
) -> None:
    repo, target = _create_repository(tmp_path / "repo")
    scratch, admin = _add_half_created_worktree(repo, "relative")
    marker = _write_marker_for(repo, target, scratch, "relative")
    relative = os.path.relpath(scratch / ".git", admin)
    (admin / "gitdir").write_text(f"{relative}\n", encoding="utf-8")

    assert mutation_workspace.main(["recover", "--repo-root", str(repo)]) == EXIT_OK

    assert not marker.exists()
    assert not scratch.exists()
    assert not admin.exists()


def test_recover_clears_a_half_created_worktree_with_a_relative_git_pointer(
    tmp_path: Path,
) -> None:
    repo, target = _create_repository(tmp_path / "repo")
    scratch, admin = _add_half_created_worktree(repo, "relative-pointer")
    marker = _write_marker_for(repo, target, scratch, "relative-pointer")
    relative = os.path.relpath(admin, scratch)
    (scratch / ".git").write_text(f"gitdir: {relative}\n", encoding="utf-8")

    assert mutation_workspace.main(["recover", "--repo-root", str(repo)]) == EXIT_OK

    assert not scratch.exists()
    assert not admin.exists()
    assert not marker.exists()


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


def test_recover_clears_a_marker_whose_target_was_deleted_by_a_commit(tmp_path: Path) -> None:
    repo, target = _create_repository(tmp_path / "repo")
    (repo / "kept.py").write_text("KEPT = 1\n", encoding="utf-8")
    scratch, marker = _stale_run(repo, target, "deleted")
    target.unlink()
    _commit(repo, "target.py", "kept.py")

    assert mutation_workspace.main(["recover", "--repo-root", str(repo)]) == EXIT_OK

    assert not marker.exists()
    assert not scratch.exists()


def _edit_unstaged(repo: Path, target: Path) -> None:
    target.write_text("VALUE = 3\n", encoding="utf-8")


def _edit_staged(repo: Path, target: Path) -> None:
    target.write_text("VALUE = 3\n", encoding="utf-8")
    subprocess.run(["git", "add", "target.py"], cwd=repo, check=True)


def _edit_hidden_from_status(repo: Path, target: Path) -> None:
    subprocess.run(["git", "update-index", "--assume-unchanged", "target.py"], cwd=repo, check=True)
    target.write_text("VALUE = 3\n", encoding="utf-8")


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
    assert marker.exists()
    assert scratch.exists()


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
