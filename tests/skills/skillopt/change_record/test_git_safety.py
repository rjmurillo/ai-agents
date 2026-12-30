"""The check reads the named repository and starts no program of its own config."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Any

import pytest

from tests.skills.skillopt.change_record.conftest import (
    Check,
    change_sweep,
    commit,
    git,
    make_record,
)


def test_a_folder_below_the_root_exits_two(repo: Path, check: Check) -> None:
    (repo / "docs").mkdir()
    (repo / "docs" / "rule.md").write_text("Local workers go first.", encoding="utf-8")
    code, _, err = check(make_record(), repo / "docs")
    assert code == 2
    assert "--repo must be the repository root" in err


def test_a_folder_with_no_repository_exits_two(tmp_path: Path, check: Check) -> None:
    plain = tmp_path / "plain"
    plain.mkdir()
    code, _, err = check(make_record(), plain)
    assert code == 2
    assert "git rev-parse failed" in err


def test_each_git_call_turns_off_the_program_a_repository_can_name(
    check: Check, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[list[str]] = []
    real = subprocess.run

    def spy(command: list[str], **kwargs: Any) -> Any:
        calls.append(command)
        return real(command, **kwargs)

    monkeypatch.setattr(change_sweep.subprocess, "run", spy)
    assert check(make_record())[0] == 0
    assert calls
    assert all("core.fsmonitor=false" in command for command in calls)


@pytest.mark.skipif(os.name == "nt", reason="the filter is a shell command")
@pytest.mark.parametrize("driver", ["x", "a=b.c"])
def test_the_check_runs_no_content_filter_that_the_repository_names(
    repo: Path, check: Check, driver: str
) -> None:
    ran = repo.parent / "ran"
    (repo / ".gitattributes").write_text(f"doc.md filter={driver}\n", encoding="utf-8")
    (repo / "doc.md").write_text("one", encoding="utf-8")
    commit(repo)
    git(repo, "config", f"filter.{driver}.clean", f"touch '{ran}'; cat")
    git(repo, "config", f"filter.{driver}.required", "true")
    (repo / "doc.md").write_text("two", encoding="utf-8")
    code, out, _ = check(make_record())
    assert code == 0
    assert "1 with uncommitted changes" in out
    assert not ran.exists()
    git(repo, "status")
    assert ran.exists(), "the filter never runs, so this test proves nothing"


def test_a_git_timeout_exits_two(check: Check, monkeypatch: pytest.MonkeyPatch) -> None:
    def slow(*args: Any, **kwargs: Any) -> None:
        raise subprocess.TimeoutExpired("git", 1)

    monkeypatch.setattr(change_sweep.subprocess, "run", slow)
    assert check(make_record())[0] == 2


def test_a_git_hook_environment_does_not_move_the_sweep(
    repo: Path, tmp_path: Path, check: Check, monkeypatch: pytest.MonkeyPatch
) -> None:
    other = tmp_path / "other"
    other.mkdir()
    git(other, "init", "-q")
    (repo / "doc.md").write_text("hosted workers go first", encoding="utf-8")
    monkeypatch.setenv("GIT_DIR", str(other / ".git"))
    monkeypatch.setenv("GIT_WORK_TREE", str(other))
    monkeypatch.setenv("GIT_INDEX_FILE", str(other / "none"))
    assert "OPEN retired-text doc.md:1" in check(make_record())[1]


@pytest.mark.skipif(os.name == "nt", reason="the program is a shell command")
def test_a_missing_object_starts_no_program_that_the_repository_names(
    repo: Path, check: Check
) -> None:
    ran = repo.parent / "ran"
    tree = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "HEAD^{tree}"],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    ).stdout.strip()
    (repo / ".git" / "objects" / tree[:2] / tree[2:]).unlink()
    git(repo, "config", "core.repositoryformatversion", "1")
    git(repo, "config", "extensions.partialClone", "origin")
    git(repo, "config", "remote.origin.url", str(repo))
    git(repo, "config", "remote.origin.promisor", "true")
    git(repo, "config", "remote.origin.uploadpack", f"touch '{ran}'; git-upload-pack")
    code, _, err = check(make_record())
    assert code == 2
    assert "git status failed" in err
    assert not ran.exists()
    subprocess.run(["git", "-C", str(repo), "status"], check=False, capture_output=True)
    assert ran.exists(), "git never fetches, so this test proves nothing"


def test_a_git_that_cannot_blank_a_filter_stops_the_check(
    repo: Path, check: Check, monkeypatch: pytest.MonkeyPatch
) -> None:
    git(repo, "config", "filter.x.clean", "cat")
    real = subprocess.run

    def old_git(command: list[str], *, env: dict[str, str], **kwargs: Any) -> Any:
        return real(command, env=env | {"GIT_CONFIG_COUNT": "0"}, **kwargs)

    monkeypatch.setattr(change_sweep.subprocess, "run", old_git)
    code, _, err = check(make_record())
    assert code == 2
    assert "cannot turn off filter.x.clean" in err


@pytest.mark.parametrize("count", ["abc", "-1", "\u0663"])
def test_a_bad_config_count_exits_two(
    check: Check, monkeypatch: pytest.MonkeyPatch, count: str
) -> None:
    monkeypatch.setenv("GIT_CONFIG_COUNT", count)
    code, _, err = check(make_record())
    assert code == 2
    assert "GIT_CONFIG_COUNT is not a count" in err
