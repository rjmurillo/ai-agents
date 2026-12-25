#!/usr/bin/env python3
"""Tests for push_fix.py against a real git remote."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

import push_fix as pf
import pytest
from pv_exec import Budget
from pv_support import (
    BRANCH,
    Checkout,
    check_envelope,
    check_next,
    check_protocol,
    check_stop,
    expect_in,
    expect_start,
    git,
    symlink_or_skip,
    values,
)

from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from pathlib import Path

    from pv_protocol import Result


def _push(
    repo: Checkout, *paths: str, message: str = "fix: update a", more: tuple[str, ...] = ()
) -> Result:
    named = [part for path in paths for part in ("--path", path)]
    return repo.call(pf, "push_fix", "--message", message, *named, *more)


def _hook(repo: Checkout, name: str, body: str) -> None:
    hook = repo.root / ".git" / "hooks" / name
    hook.parent.mkdir(exist_ok=True)
    hook.write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
    hook.chmod(0o755)


def test_pushes_only_the_named_files(repo: Checkout) -> None:
    repo.write("a.cs", "two\n")
    repo.write("other.txt", "mine\n")
    trailer = "Co-Authored-By: Agent <agent@example.com>"
    result = _push(repo, "a.cs", more=("--trailer", trailer))
    check_next(result, "rerun-pipeline")
    expect_equal(repo.remote_head, repo.head)
    expect_equal(repo.head, values(result)["COMMIT"])
    expect_equal(values(result)["COMMITTED_FILES"], "1")
    expect_equal(git(repo.root, "log", "-1", "--format=%B"), f"fix: update a\n\n{trailer}")
    expect_equal(git(repo.root, "status", "--porcelain"), "?? other.txt")


def test_a_deleted_and_a_new_file_are_committed(repo: Checkout) -> None:
    (repo.root / "a.cs").unlink()
    repo.write("b c.cs", "x\n")
    expect_equal(_push(repo, "a.cs", "b c.cs").exit_code, 0)
    expect_equal(git(repo.root, "ls-files"), "b c.cs")


def test_a_tracked_symlink_is_staged_as_the_link(repo: Checkout) -> None:
    symlink_or_skip(repo.root / "link", "a.cs")
    expect_equal(_push(repo, "link").exit_code, 0)
    expect_start(git(repo.root, "ls-files", "-s", "link"), "120000")


def test_unchanged_files_stop(repo: Checkout) -> None:
    check_stop(_push(repo, "a.cs"), "nothing-to-commit", 1)


def test_a_retry_after_a_refused_push_sends_the_commit(repo: Checkout) -> None:
    server_hook = repo.bare / "hooks" / "pre-receive"
    server_hook.parent.mkdir(exist_ok=True)
    server_hook.write_text("#!/bin/sh\necho policy >&2\nexit 1\n", encoding="utf-8")
    server_hook.chmod(0o755)
    repo.write("a.cs", "two\n")
    before = repo.remote_head
    refused = _push(repo, "a.cs")
    check_stop(refused, "push-rejected", 3)
    expect_in("policy", (repo.root / values(refused)["PUSH_LOG"]).read_text(encoding="utf-8"))
    expect_equal(repo.remote_head, before)
    expect(repo.head != before, "no commit was made")
    server_hook.unlink()
    again = _push(repo, "a.cs")
    expect_equal(again.exit_code, 0)
    expect_equal(values(again)["COMMITTED_FILES"], "0")
    expect_equal(repo.remote_head, repo.head)


def test_a_diverged_remote_is_refused_not_forced(repo: Checkout, tmp_path: Path) -> None:
    other = tmp_path / "other"
    git(tmp_path, "clone", "-q", "-b", BRANCH, str(repo.bare), str(other))
    (other / "b.cs").write_text("theirs\n", encoding="utf-8")
    git(other, "add", "b.cs")
    git(other, "-c", "user.name=O", "-c", "user.email=o@e.com", "commit", "-q", "-m", "theirs")
    git(other, "push", "-q", "origin", BRANCH)
    theirs = repo.remote_head
    repo.write("a.cs", "mine\n")
    check_stop(_push(repo, "a.cs"), "push-rejected", 3)
    expect_equal(repo.remote_head, theirs)


@pytest.mark.parametrize("known_default", [True, False])
def test_an_auth_failure(repo: Checkout, tmp_path: Path, *, known_default: bool) -> None:
    (tmp_path / "ssh-stub").write_text(
        "#!/bin/sh\necho 'git@host: Permission denied (publickey).' >&2\nexit 255\n",
        encoding="utf-8",
    )
    if known_default:
        git(repo.root, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main")
    repo.write("a.cs", "two\n")
    check_stop(_push(repo, "a.cs"), "auth-failed", 4)


@pytest.mark.parametrize("branch", ["main", "master", "trunk"])
def test_a_protected_branch_is_never_pushed(repo: Checkout, branch: str) -> None:
    git(repo.root, "switch", "-q", "-c", branch)
    git(repo.root, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/trunk")
    repo.write("a.cs", "two\n")
    before = repo.head, git(repo.bare, "for-each-ref")
    check_stop(_push(repo, "a.cs"), "protected-branch", 1)
    expect_equal((repo.head, git(repo.bare, "for-each-ref")), before)


@pytest.mark.parametrize(
    "raw",
    ["../x.cs", "/etc/passwd", ".git/config", "sub/.GIT/hooks/x", ".", "", "sub", "-f", "a\0b"],
)
def test_a_path_outside_the_working_files_stops(repo: Checkout, raw: str) -> None:
    (repo.root / "sub").mkdir()
    before = repo.head
    result = repo.call(pf, "push_fix", "--message", "fix: x", f"--path={raw}")
    check_stop(result, "bad-path", 1)
    expect_equal(repo.head, before)


def test_a_path_through_a_symlinked_folder_stops(repo: Checkout, tmp_path: Path) -> None:
    symlink_or_skip(repo.root / "out", tmp_path)
    check_stop(_push(repo, "out/calls.jsonl"), "bad-path", 1)


@pytest.mark.parametrize("raw", [":(top)*", ":/", "*.cs", "gone.cs"])
def test_pathspec_magic_stages_nothing(repo: Checkout, raw: str) -> None:
    repo.write("a.cs", "two\n")
    check_stop(_push(repo, raw), "bad-path", 1)
    expect_equal(git(repo.root, "diff", "--cached", "--name-only"), "")


def test_other_staged_files_stop_before_the_commit(repo: Checkout) -> None:
    repo.write("user.txt", "x\n")
    git(repo.root, "add", "user.txt")
    repo.write("a.cs", "two\n")
    before = repo.head
    expect_in("user.txt", check_stop(_push(repo, "a.cs"), "unrelated-staged", 1))
    expect_equal(repo.head, before)


def test_a_hook_failure_is_reported_and_not_skipped(repo: Checkout) -> None:
    _hook(repo, "pre-commit", "echo 'lint: bad' >&2; exit 1")
    repo.write("a.cs", "two\n")
    before = repo.head
    result = _push(repo, "a.cs")
    check_stop(result, "commit-failed", 1)
    expect_in("lint: bad", (repo.root / values(result)["COMMIT_LOG"]).read_text(encoding="utf-8"))
    expect_equal(repo.head, before)
    expect_equal(before, repo.remote_head)


def test_a_hook_that_uses_all_the_time_leaves_nothing_staged(
    repo: Checkout, monkeypatch: pytest.MonkeyPatch
) -> None:
    _hook(repo, "pre-commit", "sleep 30")
    repo.write("a.cs", "two\n")
    monkeypatch.setattr(pf, "CLEANUP_SECONDS", 4)
    monkeypatch.setattr(Budget, "deadline", time.monotonic() + 7)
    check_stop(_push(repo, "a.cs"), "commit-failed", 1)
    expect_equal(git(repo.root, "diff", "--cached", "--name-only"), "")


@pytest.mark.parametrize(
    "argv",
    [
        ("--message", "feat: not a fix"),
        ("--message", "fix: two\nlines"),
        ("--message", "fix: " + "x" * 201),
        ("--message", "fix: ok", "--trailer", "Signed-off-by: x <a@b.c>"),
        ("--message", "fix: ok", "--trailer", "Co-Authored-By: x <a@b.c>\nX: y"),
        ("--mess", "fix: ok"),
        ("--message", "fix: ok", "--force"),
    ],
)
def test_bad_arguments_stop(repo: Checkout, argv: tuple[str, ...]) -> None:
    repo.write("a.cs", "two\n")
    before = repo.head
    check_stop(repo.call(pf, "push_fix", "--path", "a.cs", *argv), "invalid-args", 2)
    expect_equal(repo.head, before)


def test_at_least_one_path_is_needed(repo: Checkout) -> None:
    check_stop(repo.call(pf, "push_fix", "--message", "fix: x"), "invalid-args", 2)


@pytest.mark.parametrize("fmt", ["human", "json"])
def test_the_script_runs_isolated(repo: Checkout, fmt: str) -> None:
    git(repo.root, "switch", "-q", "-c", "main")
    done = repo.script(pf.SCRIPT, "--message", "fix: x", "--path", "a", "--output-format", fmt)
    expect_equal((done.code, done.stderr), (1, ""))
    if fmt == "human":
        expect_start(check_protocol(done.stdout, 1), "STOP: protected-branch")
    else:
        expect_equal(check_envelope(done.stdout, 1)["BRANCH"], "main")


@pytest.mark.parametrize("known", ["", "main"])
def test_the_remote_names_the_default_branch(repo: Checkout, known: str) -> None:
    # The checkout can know no default, or the one from before the remote changed it.
    if known:
        git(repo.root, "symbolic-ref", "refs/remotes/origin/HEAD", f"refs/remotes/origin/{known}")
    git(repo.bare, "symbolic-ref", "HEAD", f"refs/heads/{BRANCH}")
    repo.write("a.cs", "two\n")
    before = repo.head
    check_stop(_push(repo, "a.cs"), "protected-branch", 1)
    expect_equal(repo.head, before)
    expect_equal(before, repo.remote_head)


def test_an_unknown_default_branch_stops(repo: Checkout) -> None:
    git(repo.bare, "symbolic-ref", "HEAD", "refs/heads/gone")
    repo.write("a.cs", "two\n")
    before = repo.head
    expect_in("unknown", check_stop(_push(repo, "a.cs"), "protected-branch", 1))
    expect_equal(repo.head, before)


def test_commits_of_the_user_are_never_pushed(repo: Checkout) -> None:
    before = repo.remote_head
    mine = repo.commit("user.txt", "x\n", "wip: not ready")
    repo.write("a.cs", "two\n")
    expect_in("wip: not ready", check_stop(_push(repo, "a.cs"), "head-not-pushed", 1))
    expect_equal((repo.head, repo.remote_head), (mine, before))


def test_a_deleted_folder_is_not_a_file(repo: Checkout) -> None:
    (repo.root / "sub").mkdir()
    (repo.root / "sub" / "b.cs").write_text("x\n", encoding="utf-8")
    expect_equal(_push(repo, "sub/b.cs").exit_code, 0)
    (repo.root / "sub" / "b.cs").unlink()
    (repo.root / "sub").rmdir()
    check_stop(_push(repo, "sub"), "bad-path", 1)
    expect_equal(git(repo.root, "diff", "--cached", "--name-only"), "")
    expect_equal(_push(repo, "sub/b.cs").exit_code, 0)


def test_a_log_file_of_the_skill_is_never_committed(repo: Checkout) -> None:
    log = repo.root / ".project-toolkit" / "scratch" / "pipeline-failure-1.txt"
    log.parent.mkdir(parents=True)
    log.write_text("log\n", encoding="utf-8")
    check_stop(_push(repo, log.relative_to(repo.root).as_posix()), "bad-path", 1)


def test_a_hook_log_holds_no_url_password(repo: Checkout) -> None:
    _hook(repo, "pre-commit", "echo 'ok https://u:s3cret@dev.azure.com/x' >&2; exit 1")
    repo.write("a.cs", "two\n")
    log = repo.root / values(_push(repo, "a.cs"))["COMMIT_LOG"]
    expect_equal(log.read_text(encoding="utf-8"), "ok https://dev.azure.com/x\n")


def test_a_pre_push_hook_finding_is_not_an_auth_failure(repo: Checkout) -> None:
    _hook(repo, "pre-push", "echo 'lint: 403 permission denied for x.sh' >&2; exit 1")
    repo.write("a.cs", "two\n")
    check_stop(_push(repo, "a.cs"), "push-rejected", 3)
    _hook(repo, "pre-push", "exit 0")
    repo.write("a.cs", "three\n")
    expect_equal(_push(repo, "a.cs").exit_code, 0)
    expect_equal(repo.remote_head, repo.head)


def test_a_failed_commit_leaves_nothing_staged(repo: Checkout) -> None:
    _hook(repo, "pre-commit", "exit 1")
    repo.write("ci.yml", "x\n")
    check_stop(_push(repo, "ci.yml"), "commit-failed", 1)
    _hook(repo, "pre-commit", "exit 0")
    repo.write("a.cs", "two\n")
    expect_equal(_push(repo, "a.cs").exit_code, 0)
    expect_equal(git(repo.root, "status", "--porcelain", "--", "ci.yml"), "?? ci.yml")


def test_a_hook_that_leaves_a_process_behind_does_not_fail_the_push(
    repo: Checkout, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(pf, "HOOK_TIMEOUT_SECONDS", 2)
    _hook(repo, "post-commit", "sleep 4 &")
    repo.write("a.cs", "two\n")
    check_next(_push(repo, "a.cs"), "rerun-pipeline")
    expect_equal(repo.remote_head, repo.head)


def test_a_failed_commit_keeps_what_the_user_staged(repo: Checkout) -> None:
    _hook(repo, "pre-commit", "exit 1")
    repo.write("a.cs", "two\n")
    git(repo.root, "add", "a.cs")
    check_stop(_push(repo, "a.cs"), "commit-failed", 1)
    expect_equal(git(repo.root, "diff", "--cached", "--name-only"), "a.cs")


def test_a_remote_that_does_not_answer_is_not_a_protected_branch(
    repo: Checkout, tmp_path: Path
) -> None:
    (tmp_path / "ssh-stub").write_text(
        "#!/bin/sh\necho 'ssh: Could not resolve hostname' >&2\nexit 255\n", encoding="utf-8"
    )
    repo.write("a.cs", "two\n")
    before = repo.head
    check_stop(_push(repo, "a.cs"), "ado-error", 3)
    expect_equal(repo.head, before)


def test_a_retry_finds_its_commit_when_the_message_ends_in_a_space(repo: Checkout) -> None:
    _hook(repo, "pre-push", "exit 1")
    repo.write("a.cs", "two\n")
    check_stop(_push(repo, "a.cs", message="fix: x "), "push-rejected", 3)
    _hook(repo, "pre-push", "exit 0")
    expect_equal(_push(repo, "a.cs", message="fix: x ").exit_code, 0)
    expect_equal(repo.remote_head, repo.head)


def test_a_retry_sends_a_commit_that_deleted_a_file(repo: Checkout) -> None:
    repo.write("b.cs", "one\n")
    expect_equal(_push(repo, "b.cs").exit_code, 0)
    _hook(repo, "pre-push", "exit 1")
    (repo.root / "a.cs").unlink()
    repo.write("b.cs", "two\n")
    check_stop(_push(repo, "a.cs", "b.cs"), "push-rejected", 3)
    _hook(repo, "pre-push", "exit 0")
    # Nothing but the deletion: with no path left, git add would stage every file.
    repo.write("other.txt", "mine\n")
    expect_equal(_push(repo, "a.cs").exit_code, 0)
    expect_equal(repo.remote_head, repo.head)
    expect_equal(git(repo.root, "ls-files"), "b.cs")


def test_a_folder_named_head_does_not_confuse_git(repo: Checkout) -> None:
    (repo.root / "HEAD").mkdir()
    repo.write("HEAD/a.txt", "x\n")
    check_next(_push(repo, "HEAD/a.txt"), "rerun-pipeline")


def test_a_single_branch_clone_can_push(repo: Checkout) -> None:
    git(repo.root, "config", "remote.origin.fetch", "+refs/heads/main:refs/remotes/origin/main")
    git(repo.root, "update-ref", "-d", f"refs/remotes/origin/{BRANCH}")
    repo.write("a.cs", "two\n")
    check_next(_push(repo, "a.cs"), "rerun-pipeline")
    expect_equal(repo.remote_head, repo.head)


def test_a_sign_in_that_only_reads_is_an_auth_failure(repo: Checkout, tmp_path: Path) -> None:
    stub = tmp_path / "ssh-stub"
    stub.write_text(
        stub.read_text(encoding="utf-8").replace(
            "exec ",
            'case "$last" in git-receive-pack*) echo "Permission denied" >&2; exit 255;; '
            "esac\nexec ",
        ),
        encoding="utf-8",
    )
    repo.write("a.cs", "two\n")
    check_stop(_push(repo, "a.cs"), "auth-failed", 4)


@pytest.mark.parametrize("deleted", [False, True])
def test_a_push_that_arrived_but_failed_is_done_on_the_retry(
    repo: Checkout, monkeypatch: pytest.MonkeyPatch, *, deleted: bool
) -> None:
    hook = repo.bare / "hooks" / "post-receive"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text("#!/bin/sh\nsleep 5\n", encoding="utf-8")
    hook.chmod(0o755)
    monkeypatch.setattr(pf, "HOOK_TIMEOUT_SECONDS", 2)
    repo.write("a.cs", "two\n")
    if deleted:
        (repo.root / "a.cs").unlink()
    check_stop(_push(repo, "a.cs"), "push-rejected", 3)
    expect_equal(repo.remote_head, repo.head)
    again = _push(repo, "a.cs")
    check_next(again, "rerun-pipeline")
    expect_equal(values(again)["COMMIT"], repo.head)


@pytest.mark.parametrize("renamed", [False, True])
def test_a_deletion_the_agent_staged_is_committed(repo: Checkout, *, renamed: bool) -> None:
    paths = ["a.cs", "b.cs"] if renamed else ["a.cs"]
    git(repo.root, *(["mv", *paths] if renamed else ["rm", "-q", *paths]))
    check_next(_push(repo, *paths), "rerun-pipeline")
    expect_equal(git(repo.root, "ls-files"), "b.cs" if renamed else "")
    expect_equal(repo.remote_head, repo.head)
