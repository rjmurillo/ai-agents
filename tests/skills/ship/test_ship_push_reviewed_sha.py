"""``ship_pr.py publish`` pushes the commit the review gate judged, not the branch name.

Every push here goes to a real bare repository, so the assertions read what the
remote holds, not what the script says it sent.
"""

from __future__ import annotations

import pytest

from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal
from tests.skills.ship.conftest import git
from tests.skills.ship.ship_helpers import publish, values

BRANCH = "feat/ship-change"
REF = f"refs/heads/{BRANCH}"
TIP = f"{REF}^{{commit}}"


def _commit(repo, message: str) -> str:
    git(repo, "commit", "-q", "--allow-empty", "-m", message)
    return git(repo, "rev-parse", "HEAD")


def _remote_tip(repo) -> str:
    return git(repo.parent / "remote.git", "rev-parse", REF)


def _after(monkeypatch, owner, name: str, action) -> None:
    """Run ``action`` each time the module function ``owner.name`` returns."""
    real = getattr(owner, name)

    def wrapped(*args, **kwargs):
        out = real(*args, **kwargs)
        action()
        return out

    monkeypatch.setattr(owner, name, wrapped)


def _git_spy(monkeypatch, common, answer) -> list[list[str]]:
    """Record git calls, and let ``answer`` replace the result of a call.

    Returns:
        The argument list of each call, filled as the calls run.
    """
    real = common.git
    seen: list[list[str]] = []

    def spy(args, cwd=None, timeout=60, **kw):
        seen.append(list(args))
        return answer(args) or real(args, cwd=cwd, timeout=timeout, **kw)

    monkeypatch.setattr(common, "git", spy)
    return seen


def test_a_commit_after_the_review_gate_never_reaches_the_remote(
    owner, scripts, capsys, monkeypatch
):
    """The regression: a push by branch name sent the late commit to the PR."""
    repo, body = owner
    reviewed = git(repo, "rev-parse", "HEAD")
    late: list[str] = []
    _after(
        monkeypatch,
        scripts[3],
        "_checked_snapshot",
        lambda: late.append(_commit(repo, "unreviewed")),
    )

    code, lines = publish(scripts, capsys, body)

    verify(code == 0, str(lines))
    verify_equal(values(lines, "HEAD"), [reviewed])
    verify_equal(_remote_tip(repo), reviewed)
    verify_equal(git(repo, "rev-parse", REF), late[0])
    verify(late[0] != reviewed)
    moved = values(lines, "WARNING")
    verify_equal(len(moved), 1)
    verify(late[0][:12] in moved[0])
    verify(reviewed[:12] in moved[0])
    verify("discharge cannot pass before that" in moved[0])


def test_a_tag_named_like_the_commit_id_is_not_pushed(owner, scripts, capsys):
    """git push reads a bare id as a ref name first; the review gate reads the commit."""
    repo, body = owner
    reviewed = git(repo, "rev-parse", "HEAD")
    other = git(repo, "commit-tree", "-m", "unreviewed", f"{reviewed}^{{tree}}")
    git(repo, "update-ref", f"refs/tags/{reviewed}", other)

    code, lines = publish(scripts, capsys, body)

    verify(code == 0, str(lines))
    verify_equal(_remote_tip(repo), reviewed)


def test_the_review_gate_judges_the_commit_that_is_pushed(
    owner, fakes, scripts, capsys, monkeypatch
):
    """A commit between detection and the gate must not move the gate to another commit."""
    repo, body = owner
    detected = git(repo, "rev-parse", "HEAD")
    _after(monkeypatch, scripts[3], "_detect", lambda: _commit(repo, "after detection"))

    code, lines = publish(scripts, capsys, body)

    verify(code == 0, str(lines))
    call = fakes.calls("validate_review_marker")[0]
    verify_equal(call[1:3], ["--ref", detected])
    verify_equal(_remote_tip(repo), detected)


def test_an_unmoved_branch_reports_no_warning(owner, scripts, capsys):
    _, body = owner
    code, lines = publish(scripts, capsys, body)
    verify(code == 0, str(lines))
    verify_equal(values(lines, "WARNING"), [])


def test_publish_still_sets_the_upstream(owner, scripts, capsys):
    """git sets no upstream for a push whose source is a commit id."""
    repo, body = owner
    code, lines = publish(scripts, capsys, body)
    verify(code == 0, str(lines))
    verify_equal(git(repo, "config", "--get-all", f"branch.{BRANCH}.remote"), "origin")
    verify_equal(git(repo, "config", "--get-all", f"branch.{BRANCH}.merge"), REF)
    verify_equal(git(repo, "rev-parse", "--abbrev-ref", "@{upstream}"), f"origin/{BRANCH}")


def test_the_upstream_replaces_every_old_value(owner, scripts, capsys):
    """A plain ``git config`` write exits 5 on a key that already holds two values."""
    repo, body = owner
    for old in ("refs/heads/one", "refs/heads/two"):
        git(repo, "config", "--add", f"branch.{BRANCH}.merge", old)
    code, lines = publish(scripts, capsys, body)
    verify(code == 0, str(lines))
    verify_equal(git(repo, "config", "--get-all", f"branch.{BRANCH}.merge"), REF)


def test_a_failed_upstream_write_is_reported_after_the_push(owner, scripts, capsys, monkeypatch):
    repo, body = owner
    common = scripts[0]
    refused = common.Completed(255, "", "error: could not lock config file .git/config\n")
    _git_spy(monkeypatch, common, lambda args: refused if args[0] == "config" else None)
    code, lines = publish(scripts, capsys, body)

    verify(code == 0, str(lines))
    verify_equal(_remote_tip(repo), git(repo, "rev-parse", "HEAD"))
    warning = values(lines, "WARNING")
    verify_equal(len(warning), 1)
    verify("upstream not set" in warning[0])
    verify("could not lock config file" in warning[0])
    verify(lines.index("PUSH: pushed") < lines.index(f"WARNING: {warning[0]}"))
    verify_equal(lines[-1], "NEXT: discharge")


def test_an_unreadable_local_tip_is_reported_after_the_push(owner, scripts, capsys, monkeypatch):
    repo, body = owner
    common = scripts[0]
    lost = common.Completed(common.TIMEOUT_CODE, "", "timed out\n")

    def after_the_push(args) -> bool:
        return args[-1] == TIP and any(call[0] == "push" for call in seen)

    seen = _git_spy(monkeypatch, common, lambda args: lost if after_the_push(args) else None)
    code, lines = publish(scripts, capsys, body)

    verify(code == 0, str(lines))
    warning = values(lines, "WARNING")
    verify_equal(len(warning), 1)
    verify(f"local {BRANCH} is now unreadable (timed out)" in warning[0])


@pytest.mark.parametrize("length", [40, 64])
def test_a_full_object_id_is_pushed(owner, scripts, capsys, monkeypatch, length):
    """A SHA-256 repository has 64-digit ids."""
    _repo, body = owner
    common = scripts[0]
    head = "a" * length
    fakes = {
        TIP: common.Completed(0, head, ""),
        f"{head}^{{commit}}:{REF}": common.Completed(0, "", ""),
    }
    seen = _git_spy(monkeypatch, common, lambda args: fakes.get(args[-1]))

    code, lines = publish(scripts, capsys, body)

    verify_equal(code, 0)
    verify("PUSH: pushed" in lines, str(lines))
    verify_equal(
        [args for args in seen if args[0] == "push"],
        [["push", "origin", f"{head}^{{commit}}:{REF}"]],
    )


@pytest.mark.parametrize(
    "bad", ["0" * 40, "0" * 64, "HEAD", "abc1234", "g" * 40, "+" + "a" * 40, "a" * 41]
)
def test_a_head_that_is_no_object_id_is_never_pushed(owner, scripts, capsys, monkeypatch, bad):
    """An all-zero push source deletes the remote branch, so publish must refuse it."""
    repo, body = owner
    git(repo, "push", "-q", "origin", f"{REF}:{REF}")
    before = _remote_tip(repo)
    common = scripts[0]
    answer = common.Completed(0, bad, "")
    seen = _git_spy(monkeypatch, common, lambda args: answer if args[-1] == TIP else None)

    code, lines = publish(scripts, capsys, body)

    verify_equal([args for args in seen if args[0] == "push"], [])
    verify_equal(code, 2)
    verify(lines[-1].startswith("STOP: detached-head"), str(lines))
    verify_equal(_remote_tip(repo), before)


@pytest.mark.parametrize("answer", [(0, "", ""), (1, "", ""), (1, "a" * 40, "")])
def test_an_unreadable_head_stops_before_the_push(owner, scripts, capsys, monkeypatch, answer):
    """An empty push source deletes the remote branch too, so detection stops first."""
    repo, body = owner
    git(repo, "push", "-q", "origin", f"{REF}:{REF}")
    before = _remote_tip(repo)
    common = scripts[0]
    unreadable = common.Completed(*answer)
    _git_spy(monkeypatch, common, lambda args: unreadable if args[-1] == TIP else None)

    code, lines = publish(scripts, capsys, body)

    verify_equal(code, 2)
    verify(lines[-1].startswith("STOP: detached-head no commit at"), str(lines))
    verify_equal(_remote_tip(repo), before)


def test_a_tag_with_the_branch_name_makes_no_stray_remote_branch(owner, scripts, capsys, tmp_path):
    """git then prints the branch as ``heads/<name>``, which is not a branch of its own."""
    repo, body = owner
    git(repo, "tag", BRANCH)
    code, lines = publish(scripts, capsys, body)
    verify_equal(code, 2)
    verify(lines[-1].startswith("STOP: detached-head no commit at"), str(lines))
    remote = git(tmp_path / "remote.git", "for-each-ref", "--format=%(refname)", "refs/heads")
    verify_equal(remote.splitlines(), ["refs/heads/main"])


def test_the_pre_push_hook_sees_the_reviewed_commit(owner, scripts, capsys, tmp_path):
    """git gives the hook the push source as the local ref: an id, not a branch."""
    repo, body = owner
    reviewed = git(repo, "rev-parse", "HEAD")
    seen = tmp_path / "hook-stdin.txt"
    hooks = tmp_path / "hooks"
    hooks.mkdir()
    hook = hooks / "pre-push"
    hook.write_text(f'#!/bin/sh\ncat > "{seen}"\n', encoding="utf-8")
    hook.chmod(0o755)
    git(repo, "config", "core.hooksPath", str(hooks))

    code, lines = publish(scripts, capsys, body)

    verify(code == 0, str(lines))
    fields = seen.read_text(encoding="utf-8").split()
    verify_equal(fields, [f"{reviewed}^{{commit}}", reviewed, REF, "0" * 40])
