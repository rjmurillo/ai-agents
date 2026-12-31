"""``ship_pr.py publish`` pushes the commit the review gate judged, not the branch name.

Every push here goes to a real bare repository, so the assertions read what the
remote holds, not what the script says it sent.
"""

from __future__ import annotations

import pytest

from tests.skills.ship.conftest import git
from tests.skills.ship.ship_helpers import publish, values

BRANCH = "feat/ship-change"
REF = f"refs/heads/{BRANCH}"


def _commit(repo, message: str) -> str:
    git(repo, "commit", "-q", "--allow-empty", "-m", message)
    return git(repo, "rev-parse", "HEAD")


def _after(monkeypatch, owner, name: str, action) -> None:
    """Run ``action`` each time the module function ``owner.name`` returns."""
    real = getattr(owner, name)

    def wrapped(*args, **kwargs):
        out = real(*args, **kwargs)
        action()
        return out

    monkeypatch.setattr(owner, name, wrapped)


def _git_spy(monkeypatch, common, before=None, answer=None) -> list[list[str]]:
    """Record git calls; ``before`` runs ahead of a call, ``answer`` may replace its result."""
    real = common.git
    seen: list[list[str]] = []

    def spy(args, cwd=None, timeout=60, **kw):
        seen.append(list(args))
        if before is not None:
            before(args)
        fake = answer(args) if answer is not None else None
        return fake if fake is not None else real(args, cwd=cwd, timeout=timeout, **kw)

    monkeypatch.setattr(common, "git", spy)
    return seen


def test_a_commit_after_the_review_gate_never_reaches_the_remote(
    owner, scripts, capsys, monkeypatch, tmp_path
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

    assert code == 0, lines
    assert values(lines, "HEAD") == [reviewed]
    assert git(tmp_path / "remote.git", "rev-parse", REF) == reviewed
    assert git(repo, "rev-parse", REF) == late[0] != reviewed
    moved = values(lines, "WARNING")
    assert len(moved) == 1
    assert late[0][:12] in moved[0]
    assert reviewed[:12] in moved[0]
    assert "discharge cannot pass before that" in moved[0]


def test_a_tag_named_like_the_commit_id_is_not_pushed(owner, scripts, capsys, tmp_path):
    """git push reads a bare id as a ref name first; the review gate reads the commit."""
    repo, body = owner
    reviewed = git(repo, "rev-parse", "HEAD")
    other = git(repo, "commit-tree", "-m", "unreviewed", f"{reviewed}^{{tree}}")
    git(repo, "update-ref", f"refs/tags/{reviewed}", other)

    code, lines = publish(scripts, capsys, body)

    assert code == 0, lines
    assert git(tmp_path / "remote.git", "rev-parse", REF) == reviewed


def test_the_review_gate_judges_the_commit_that_is_pushed(
    owner, fakes, scripts, capsys, monkeypatch, tmp_path
):
    """A commit between detection and the gate must not move the gate to another commit."""
    repo, body = owner
    detected = git(repo, "rev-parse", "HEAD")
    _after(monkeypatch, scripts[3], "_detect", lambda: _commit(repo, "after detection"))

    code, lines = publish(scripts, capsys, body)

    assert code == 0, lines
    call = fakes.calls("validate_review_marker")[0]
    assert call[1:3] == ["--ref", detected]
    assert git(tmp_path / "remote.git", "rev-parse", REF) == detected


def test_an_unmoved_branch_reports_no_warning(owner, scripts, capsys):
    _, body = owner
    code, lines = publish(scripts, capsys, body)
    assert code == 0, lines
    assert values(lines, "WARNING") == []


def test_publish_still_sets_the_upstream(owner, scripts, capsys):
    """git sets no upstream for a push whose source is a commit id."""
    repo, body = owner
    code, lines = publish(scripts, capsys, body)
    assert code == 0, lines
    assert git(repo, "config", "--get-all", f"branch.{BRANCH}.remote") == "origin"
    assert git(repo, "config", "--get-all", f"branch.{BRANCH}.merge") == REF
    assert git(repo, "rev-parse", "--abbrev-ref", "@{upstream}") == f"origin/{BRANCH}"


def test_the_upstream_replaces_every_old_value(owner, scripts, capsys):
    """A plain ``git config`` write exits 5 on a key that already holds two values."""
    repo, body = owner
    for old in ("refs/heads/one", "refs/heads/two"):
        git(repo, "config", "--add", f"branch.{BRANCH}.merge", old)
    code, lines = publish(scripts, capsys, body)
    assert code == 0, lines
    assert git(repo, "config", "--get-all", f"branch.{BRANCH}.merge") == REF


def test_a_failed_upstream_write_is_reported_after_the_push(
    owner, scripts, capsys, monkeypatch, tmp_path
):
    repo, body = owner
    common = scripts[0]

    def refuse(args):
        if args[:1] == ["config"]:
            return common.Completed(255, "", "error: could not lock config file .git/config\n")
        return None

    _git_spy(monkeypatch, common, answer=refuse)
    code, lines = publish(scripts, capsys, body)

    assert code == 0, lines
    assert git(tmp_path / "remote.git", "rev-parse", REF) == git(repo, "rev-parse", "HEAD")
    warning = values(lines, "WARNING")
    assert len(warning) == 1
    assert "upstream not set" in warning[0]
    assert "could not lock config file" in warning[0]
    assert lines.index("PUSH: pushed") < lines.index(f"WARNING: {warning[0]}")
    assert lines[-1] == "NEXT: discharge"


def test_an_unreadable_local_tip_is_reported_after_the_push(owner, scripts, capsys, monkeypatch):
    repo, body = owner
    common = scripts[0]
    pushed: list[bool] = []

    def lose_the_tip(args):
        if args[:1] == ["push"]:
            pushed.append(True)
        elif pushed and args[-1] == f"{REF}^{{commit}}":
            return common.Completed(common.TIMEOUT_CODE, "", "timed out\n")
        return None

    _git_spy(monkeypatch, common, answer=lose_the_tip)
    code, lines = publish(scripts, capsys, body)

    assert code == 0, lines
    warning = values(lines, "WARNING")
    assert len(warning) == 1
    assert f"local {BRANCH} is now unreadable (timed out)" in warning[0]


@pytest.mark.parametrize("length", [40, 64])
def test_a_full_object_id_is_pushed(owner, scripts, monkeypatch, length):
    """A SHA-256 repository has 64-digit ids."""
    repo, _ = owner
    common, detect, pr = scripts[0], scripts[1], scripts[3]
    head = "a" * length
    ctx = detect.Context(repo, "github", "github.com", BRANCH, "main", head, None, "", "", "owner")
    result = common.Result("ship_pr.py", pr.REASONS)
    seen = _git_spy(monkeypatch, common, answer=lambda _: common.Completed(0, head, ""))

    assert pr._push_now(ctx, result, 60) is True

    assert seen[0] == ["push", "origin", f"{head}^{{commit}}:{REF}"]


@pytest.mark.parametrize(
    "bad", ["", "0" * 40, "0" * 64, "HEAD", "abc1234", "g" * 40, "+" + "a" * 40, "a" * 41]
)
def test_a_head_that_is_no_object_id_is_never_pushed(
    owner, scripts, capsys, monkeypatch, tmp_path, bad
):
    """An empty or all-zero push source deletes the remote branch, so push must refuse it."""
    repo, _ = owner
    git(repo, "push", "-q", "origin", f"{REF}:{REF}")
    before = git(tmp_path / "remote.git", "rev-parse", REF)
    common, detect, pr = scripts[0], scripts[1], scripts[3]
    ctx = detect.Context(repo, "github", "github.com", BRANCH, "main", bad, None, "", "", "owner")
    result = common.Result("ship_pr.py", pr.REASONS)
    seen = _git_spy(monkeypatch, common)

    assert pr._push_now(ctx, result, 60) is False

    assert not [args for args in seen if args[:1] == ["push"]]
    assert result.terminal is not None
    assert result.terminal[0] == "STOP"
    assert result.terminal[1].startswith("push-failed")
    assert git(tmp_path / "remote.git", "rev-parse", REF) == before


def test_an_unreadable_head_stops_before_the_push(owner, scripts, capsys, monkeypatch, tmp_path):
    repo, body = owner
    git(repo, "push", "-q", "origin", f"{REF}:{REF}")
    before = git(tmp_path / "remote.git", "rev-parse", REF)
    common = scripts[0]

    def unreadable(args):
        if args[:1] == ["rev-parse"] and args[-1] == f"{REF}^{{commit}}":
            return common.Completed(1, "", "")
        return None

    _git_spy(monkeypatch, common, answer=unreadable)
    code, lines = publish(scripts, capsys, body)

    assert code == 2
    assert lines[-1].startswith("STOP: detached-head")
    assert git(tmp_path / "remote.git", "rev-parse", REF) == before


def test_a_tag_with_the_branch_name_makes_no_stray_remote_branch(owner, scripts, capsys, tmp_path):
    """git then prints the branch as ``heads/<name>``, which is not a branch of its own."""
    repo, body = owner
    git(repo, "tag", BRANCH)
    code, lines = publish(scripts, capsys, body)
    assert code == 2
    assert lines[-1].startswith("STOP: detached-head")
    remote = git(tmp_path / "remote.git", "for-each-ref", "--format=%(refname)", "refs/heads")
    assert remote.splitlines() == ["refs/heads/main"]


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

    assert code == 0, lines
    fields = seen.read_text(encoding="utf-8").split()
    assert fields == [f"{reviewed}^{{commit}}", reviewed, REF, "0" * 40]
