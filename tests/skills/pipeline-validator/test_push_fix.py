"""Tests for push_fix.py against a real git remote."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import push_fix as pf
import pytest
from _pv_support import BRANCH, Checkout, assert_envelope, assert_protocol, assert_stop, git, values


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
    (repo.root / "link").symlink_to("a.cs")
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


def test_an_auth_failure_on_push(repo: Checkout, tmp_path: Path) -> None:
    (tmp_path / "ssh-stub").write_text(
        "#!/bin/sh\necho 'git@host: Permission denied (publickey).' >&2\nexit 255\n",
        encoding="utf-8",
    )
    (repo.root / "a.cs").write_text("two\n", encoding="utf-8")
    assert_stop(_push(repo, "a.cs"), "auth-failed", 4)


@pytest.mark.parametrize("branch", ["main", "master", "trunk"])
def test_a_protected_branch_is_never_pushed(repo: Checkout, branch: str) -> None:
    git(repo.root, "switch", "-q", "-c", branch)
    git(repo.root, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/trunk")
    (repo.root / "a.cs").write_text("two\n", encoding="utf-8")
    before = repo.head
    assert_stop(_push(repo, "a.cs"), "protected-branch", 1)
    assert repo.head == before
    assert git(repo.bare, "branch", "--list", branch) == ""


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
    (repo.root / "out").symlink_to(tmp_path)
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
