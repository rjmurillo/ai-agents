"""The check reads the named repository and starts no program of its own config."""

from __future__ import annotations

import asyncio
import errno
import os
import sys
import time
from typing import TYPE_CHECKING

import pytest

from tests.lib.expectations import expect, expect_equal, expect_in
from tests.skills.debug.support import Done
from tests.skills.skillopt.change_record.conftest import (
    Check,
    change_git,
    commit,
    git,
    make_record,
)

if TYPE_CHECKING:
    from pathlib import Path

LIMIT_SECONDS = 20


def test_a_folder_below_the_root_exits_two(repo: Path, check: Check) -> None:
    (repo / "docs").mkdir()
    (repo / "docs" / "rule.md").write_text("Local workers go first.", encoding="utf-8")
    code, _, err = check(make_record(), repo / "docs")
    expect_equal(code, 2)
    expect_in("--repo must be the repository root", err)


def test_a_folder_with_no_repository_exits_two(tmp_path: Path, check: Check) -> None:
    plain = tmp_path / "plain"
    plain.mkdir()
    code, _, err = check(make_record(), plain)
    expect_equal(code, 2)
    expect_in("git rev-parse failed", err)


def test_each_git_call_turns_off_the_program_a_repository_can_name(
    check: Check, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[tuple[str, ...]] = []
    real = asyncio.create_subprocess_exec

    async def spy(*command, **options):
        calls.append(command)
        return await real(*command, **options)

    monkeypatch.setattr(change_git.asyncio, "create_subprocess_exec", spy)
    expect_equal(check(make_record())[0], 0)
    expect(calls, "the check never called git")
    expect(
        all("core.fsmonitor=false" in command for command in calls),
        f"one call can start the program: {calls}",
    )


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
    expect_equal(code, 0)
    expect_in("1 with uncommitted changes", out)
    expect(not ran.exists(), "the check started the program")
    git(repo, "status")
    expect(ran.exists(), "the filter never runs, so this test proves nothing")


def test_a_git_timeout_exits_two(check: Check, monkeypatch: pytest.MonkeyPatch) -> None:
    real = asyncio.create_subprocess_exec
    children = []

    async def slow(*_command, **options):
        child = await real(sys.executable, "-c", "import time; time.sleep(60)", **options)
        children.append(child)
        return child

    monkeypatch.setattr(change_git.asyncio, "create_subprocess_exec", slow)
    monkeypatch.setattr(change_git, "GIT_TIMEOUT_SECONDS", 0.2)
    start = time.monotonic()
    code, _, err = check(make_record())
    expect_equal(code, 2)
    expect_in("git rev-parse failed", err)
    expect_in("no answer in 0.2 seconds", err)
    expect(time.monotonic() - start < LIMIT_SECONDS, "the check waited for the slow program")
    expect(children[0].returncode is not None, "the slow program still runs")


def test_a_host_with_no_temporary_folder_exits_two(
    check: Check, monkeypatch: pytest.MonkeyPatch
) -> None:
    def no_folder():
        raise FileNotFoundError(errno.ENOENT, "No usable temporary directory found")

    monkeypatch.setattr(change_git, "TemporaryFile", no_folder)
    code, out, err = check(make_record())
    expect_equal(code, 2)
    expect(not out, out)
    expect_in("git rev-parse failed", err)
    expect_in("No usable temporary directory", err)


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
    expect_in("OPEN retired-text doc.md:1", check(make_record())[1])


@pytest.mark.skipif(os.name == "nt", reason="the program is a shell command")
def test_a_missing_object_starts_no_program_that_the_repository_names(
    repo: Path, check: Check
) -> None:
    ran = repo.parent / "ran"
    tree = git(repo, "rev-parse", "HEAD^{tree}")
    (repo / ".git" / "objects" / tree[:2] / tree[2:]).unlink()
    git(repo, "config", "core.repositoryformatversion", "1")
    git(repo, "config", "extensions.partialClone", "origin")
    git(repo, "config", "remote.origin.url", str(repo))
    git(repo, "config", "remote.origin.promisor", "true")
    git(repo, "config", "remote.origin.uploadpack", f"touch '{ran}'; git-upload-pack")
    code, _, err = check(make_record())
    expect_equal(code, 2)
    expect_in("git status failed", err)
    expect(not ran.exists(), "the check started the program")
    Done(["git", "status"], repo)
    expect(ran.exists(), "git never fetches, so this test proves nothing")


def test_a_git_that_cannot_blank_a_filter_stops_the_check(
    repo: Path, check: Check, monkeypatch: pytest.MonkeyPatch
) -> None:
    git(repo, "config", "filter.x.clean", "cat")
    real = asyncio.create_subprocess_exec

    async def old_git(*command, env, **options):
        return await real(*command, env=env | {"GIT_CONFIG_COUNT": "0"}, **options)

    monkeypatch.setattr(change_git.asyncio, "create_subprocess_exec", old_git)
    code, _, err = check(make_record())
    expect_equal(code, 2)
    expect_in("cannot turn off filter.x.clean", err)


@pytest.mark.parametrize("count", ["abc", "-1", "\u0663"])
def test_a_bad_config_count_exits_two(
    check: Check, monkeypatch: pytest.MonkeyPatch, count: str
) -> None:
    monkeypatch.setenv("GIT_CONFIG_COUNT", count)
    code, _, err = check(make_record())
    expect_equal(code, 2)
    expect_in("GIT_CONFIG_COUNT is not a count", err)
