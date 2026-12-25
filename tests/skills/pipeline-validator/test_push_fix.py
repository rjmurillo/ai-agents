"""Tests for push_fix.py against a real git remote."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import push_fix as pf
import pytest
from _pv_support import (
    BRANCH,
    Checkout,
    assert_envelope,
    assert_protocol,
    assert_stop,
    git,
    symlink_or_skip,
    values,
)


def _push(repo: Checkout, *paths: str, message: str = "fix: update a", more: Any = ()) -> Any:
    named = [part for path in paths for part in ("--path", path)]
    return repo.call(pf, "push_fix", "--message", message, *named, *more)


def _hook(repo: Checkout, name: str, body: str) -> None:
    hook = repo.root / ".git" / "hooks" / name
    hook.parent.mkdir(exist_ok=True)
    hook.write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
    hook.chmod(0o755)


def test_pushes_only_the_named_files(repo: Checkout) -> None:
    (repo.root / "a.cs").write_text("two\n", encoding="utf-8")
    (repo.root / "other.txt").write_text("mine\n", encoding="utf-8")
    trailer = "Co-Authored-By: Agent <agent@example.com>"
    result = _push(repo, "a.cs", more=("--trailer", trailer))
    assert result.terminal == ("NEXT", "rerun-pipeline")
    assert repo.remote_head == repo.head == values(result)["COMMIT"]
    assert values(result)["COMMITTED_FILES"] == "1"
    assert git(repo.root, "log", "-1", "--format=%B") == f"fix: update a\n\n{trailer}"
    assert git(repo.root, "status", "--porcelain") == "?? other.txt"


def test_a_deleted_and_a_new_file_are_committed(repo: Checkout) -> None:
    (repo.root / "a.cs").unlink()
    (repo.root / "b c.cs").write_text("x\n", encoding="utf-8")
    assert _push(repo, "a.cs", "b c.cs").exit_code == 0
    assert git(repo.root, "ls-files") == "b c.cs"


def test_a_tracked_symlink_is_staged_as_the_link(repo: Checkout) -> None:
    symlink_or_skip(repo.root / "link", "a.cs")
    assert _push(repo, "link").exit_code == 0
    assert git(repo.root, "ls-files", "-s", "link").startswith("120000")


def test_unchanged_files_stop(repo: Checkout) -> None:
    assert_stop(_push(repo, "a.cs"), "nothing-to-commit", 1)


def test_a_retry_after_a_refused_push_sends_the_commit(repo: Checkout) -> None:
    server_hook = repo.bare / "hooks" / "pre-receive"
    server_hook.parent.mkdir(exist_ok=True)
    server_hook.write_text("#!/bin/sh\necho policy >&2\nexit 1\n", encoding="utf-8")
    server_hook.chmod(0o755)
    (repo.root / "a.cs").write_text("two\n", encoding="utf-8")
    before = repo.remote_head
    refused = _push(repo, "a.cs")
    assert_stop(refused, "push-rejected", 3)
    assert "policy" in (repo.root / values(refused)["PUSH_LOG"]).read_text(encoding="utf-8")
    assert repo.remote_head == before != repo.head
    server_hook.unlink()
    again = _push(repo, "a.cs")
    assert again.exit_code == 0 and values(again)["COMMITTED_FILES"] == "0"
    assert repo.remote_head == repo.head


def test_a_diverged_remote_is_refused_not_forced(repo: Checkout, tmp_path: Path) -> None:
    other = tmp_path / "other"
    git(tmp_path, "clone", "-q", "-b", BRANCH, str(repo.bare), str(other))
    (other / "b.cs").write_text("theirs\n", encoding="utf-8")
    git(other, "add", "b.cs")
    git(other, "-c", "user.name=O", "-c", "user.email=o@e.com", "commit", "-q", "-m", "theirs")
    git(other, "push", "-q", "origin", BRANCH)
    theirs = repo.remote_head
    (repo.root / "a.cs").write_text("mine\n", encoding="utf-8")
    assert_stop(_push(repo, "a.cs"), "push-rejected", 3)
    assert repo.remote_head == theirs


@pytest.mark.parametrize("known_default", [True, False])
def test_an_auth_failure(repo: Checkout, tmp_path: Path, known_default: bool) -> None:
    (tmp_path / "ssh-stub").write_text(
        "#!/bin/sh\necho 'git@host: Permission denied (publickey).' >&2\nexit 255\n",
        encoding="utf-8",
    )
    if known_default:
        git(repo.root, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main")
    (repo.root / "a.cs").write_text("two\n", encoding="utf-8")
    assert_stop(_push(repo, "a.cs"), "auth-failed", 4)


@pytest.mark.parametrize("branch", ["main", "master", "trunk"])
def test_a_protected_branch_is_never_pushed(repo: Checkout, branch: str) -> None:
    git(repo.root, "switch", "-q", "-c", branch)
    git(repo.root, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/trunk")
    (repo.root / "a.cs").write_text("two\n", encoding="utf-8")
    before = repo.head, git(repo.bare, "for-each-ref")
    assert_stop(_push(repo, "a.cs"), "protected-branch", 1)
    assert (repo.head, git(repo.bare, "for-each-ref")) == before


@pytest.mark.parametrize(
    "raw",
    ["../x.cs", "/etc/passwd", ".git/config", "sub/.GIT/hooks/x", ".", "", "sub", "-f", "a\0b"],
)
def test_a_path_outside_the_working_files_stops(repo: Checkout, raw: str) -> None:
    (repo.root / "sub").mkdir()
    before = repo.head
    result = repo.call(pf, "push_fix", "--message", "fix: x", f"--path={raw}")
    assert_stop(result, "bad-path", 1)
    assert repo.head == before


def test_a_path_through_a_symlinked_folder_stops(repo: Checkout, tmp_path: Path) -> None:
    symlink_or_skip(repo.root / "out", tmp_path)
    assert_stop(_push(repo, "out/calls.jsonl"), "bad-path", 1)


@pytest.mark.parametrize("raw", [":(top)*", ":/", "*.cs", "gone.cs"])
def test_pathspec_magic_stages_nothing(repo: Checkout, raw: str) -> None:
    (repo.root / "a.cs").write_text("two\n", encoding="utf-8")
    assert_stop(_push(repo, raw), "bad-path", 1)
    assert git(repo.root, "diff", "--cached", "--name-only") == ""


def test_other_staged_files_stop_before_the_commit(repo: Checkout) -> None:
    (repo.root / "user.txt").write_text("x\n", encoding="utf-8")
    git(repo.root, "add", "user.txt")
    (repo.root / "a.cs").write_text("two\n", encoding="utf-8")
    before = repo.head
    assert "user.txt" in assert_stop(_push(repo, "a.cs"), "unrelated-staged", 1)
    assert repo.head == before


def test_a_hook_failure_is_reported_and_not_skipped(repo: Checkout) -> None:
    _hook(repo, "pre-commit", "echo 'lint: bad' >&2; exit 1")
    (repo.root / "a.cs").write_text("two\n", encoding="utf-8")
    before = repo.head
    result = _push(repo, "a.cs")
    assert_stop(result, "commit-failed", 1)
    assert "lint: bad" in (repo.root / values(result)["COMMIT_LOG"]).read_text(encoding="utf-8")
    assert repo.head == before == repo.remote_head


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
    (repo.root / "a.cs").write_text("two\n", encoding="utf-8")
    before = repo.head
    assert_stop(repo.call(pf, "push_fix", "--path", "a.cs", *argv), "invalid-args", 2)
    assert repo.head == before


def test_at_least_one_path_is_needed(repo: Checkout) -> None:
    assert_stop(repo.call(pf, "push_fix", "--message", "fix: x"), "invalid-args", 2)


@pytest.mark.parametrize("fmt", ["human", "json"])
def test_the_script_runs_isolated(repo: Checkout, fmt: str) -> None:
    git(repo.root, "switch", "-q", "-c", "main")
    done = repo.script(pf.SCRIPT, "--message", "fix: x", "--path", "a", "--output-format", fmt)
    assert (done.returncode, done.stderr) == (1, "")
    if fmt == "human":
        assert assert_protocol(done.stdout, 1).startswith("STOP: protected-branch")
    else:
        assert assert_envelope(done.stdout, 1)["Data"]["BRANCH"] == "main"


def test_the_remote_names_the_default_branch_when_the_checkout_does_not(repo: Checkout) -> None:
    git(repo.bare, "symbolic-ref", "HEAD", f"refs/heads/{BRANCH}")
    (repo.root / "a.cs").write_text("two\n", encoding="utf-8")
    before = repo.head
    assert_stop(_push(repo, "a.cs"), "protected-branch", 1)
    assert repo.head == before == repo.remote_head


def test_an_unknown_default_branch_stops(repo: Checkout) -> None:
    git(repo.bare, "symbolic-ref", "HEAD", "refs/heads/gone")
    (repo.root / "a.cs").write_text("two\n", encoding="utf-8")
    before = repo.head
    assert "unknown" in assert_stop(_push(repo, "a.cs"), "protected-branch", 1)
    assert repo.head == before


def test_commits_of_the_user_are_never_pushed(repo: Checkout) -> None:
    before = repo.remote_head
    mine = repo.commit("user.txt", "x\n", "wip: not ready")
    (repo.root / "a.cs").write_text("two\n", encoding="utf-8")
    assert "wip: not ready" in assert_stop(_push(repo, "a.cs"), "head-not-pushed", 1)
    assert (repo.head, repo.remote_head) == (mine, before)


def test_a_deleted_folder_is_not_a_file(repo: Checkout) -> None:
    (repo.root / "sub").mkdir()
    (repo.root / "sub" / "b.cs").write_text("x\n", encoding="utf-8")
    assert _push(repo, "sub/b.cs").exit_code == 0
    (repo.root / "sub" / "b.cs").unlink()
    (repo.root / "sub").rmdir()
    assert_stop(_push(repo, "sub"), "bad-path", 1)
    assert git(repo.root, "diff", "--cached", "--name-only") == ""
    assert _push(repo, "sub/b.cs").exit_code == 0


def test_a_log_file_of_the_skill_is_never_committed(repo: Checkout) -> None:
    log = repo.root / ".project-toolkit" / "scratch" / "pipeline-failure-1.txt"
    log.parent.mkdir(parents=True)
    log.write_text("log\n", encoding="utf-8")
    assert_stop(_push(repo, log.relative_to(repo.root).as_posix()), "bad-path", 1)


def test_a_hook_log_holds_no_url_password(repo: Checkout) -> None:
    _hook(repo, "pre-commit", "echo 'ok https://u:s3cret@dev.azure.com/x' >&2; exit 1")
    (repo.root / "a.cs").write_text("two\n", encoding="utf-8")
    log = repo.root / values(_push(repo, "a.cs"))["COMMIT_LOG"]
    assert log.read_text(encoding="utf-8") == "ok https://dev.azure.com/x\n"


def test_a_pre_push_hook_finding_is_not_an_auth_failure(repo: Checkout) -> None:
    _hook(repo, "pre-push", "echo 'lint: 403 permission denied for x.sh' >&2; exit 1")
    (repo.root / "a.cs").write_text("two\n", encoding="utf-8")
    assert_stop(_push(repo, "a.cs"), "push-rejected", 3)
    _hook(repo, "pre-push", "exit 0")
    (repo.root / "a.cs").write_text("three\n", encoding="utf-8")
    assert _push(repo, "a.cs").exit_code == 0
    assert repo.remote_head == repo.head


def test_a_failed_commit_leaves_nothing_staged(repo: Checkout) -> None:
    _hook(repo, "pre-commit", "exit 1")
    (repo.root / "ci.yml").write_text("x\n", encoding="utf-8")
    assert_stop(_push(repo, "ci.yml"), "commit-failed", 1)
    _hook(repo, "pre-commit", "exit 0")
    (repo.root / "a.cs").write_text("two\n", encoding="utf-8")
    assert _push(repo, "a.cs").exit_code == 0
    assert git(repo.root, "status", "--porcelain", "--", "ci.yml") == "?? ci.yml"


def test_a_failed_commit_keeps_what_the_user_staged(repo: Checkout) -> None:
    _hook(repo, "pre-commit", "exit 1")
    (repo.root / "a.cs").write_text("two\n", encoding="utf-8")
    git(repo.root, "add", "a.cs")
    assert_stop(_push(repo, "a.cs"), "commit-failed", 1)
    assert git(repo.root, "diff", "--cached", "--name-only") == "a.cs"


def test_a_remote_that_does_not_answer_is_not_a_protected_branch(
    repo: Checkout, tmp_path: Path
) -> None:
    (tmp_path / "ssh-stub").write_text(
        "#!/bin/sh\necho 'ssh: Could not resolve hostname' >&2\nexit 255\n", encoding="utf-8"
    )
    (repo.root / "a.cs").write_text("two\n", encoding="utf-8")
    before = repo.head
    assert_stop(_push(repo, "a.cs"), "ado-error", 3)
    assert repo.head == before


def test_a_retry_finds_its_commit_when_the_message_ends_in_a_space(repo: Checkout) -> None:
    _hook(repo, "pre-push", "exit 1")
    (repo.root / "a.cs").write_text("two\n", encoding="utf-8")
    assert_stop(_push(repo, "a.cs", message="fix: x "), "push-rejected", 3)
    _hook(repo, "pre-push", "exit 0")
    assert _push(repo, "a.cs", message="fix: x ").exit_code == 0
    assert repo.remote_head == repo.head
