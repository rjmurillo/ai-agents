"""The porcelain commands of the gh stub: `pr`, `run`, `repo`, `issue`, `label`, `auth`.

`COMMANDS` maps `<group>.<verb>` to a kind and a handler.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from . import gh_stub_remote, proc
from .gh_stub_data import Model, edit_pr, state_matches
from .gh_stub_io import EVENT, POS_TOKEN
from .gh_stub_store import VIEWER, git_diff, ts

if TYPE_CHECKING:
    from collections.abc import Callable


def _pr_view(s: Model) -> int:
    if not s.pr_ok():
        return 1
    g = s.gh_pr()
    if s.facts.a.get("--json") is not None:
        return s.emit_items([g], single=True)
    if s.facts.a.has("--comments"):
        return s.say("\n".join(f"{c['author']['login']}\t{c['body']}" for c in g["comments"]))
    head = (
        f"title:\t{g['title']}\nstate:\t{g['state']}\nauthor:\t{g['author']['login']}\n"
        f"url:\t{s.facts.url}\nbase:\t{g['baseRefName']}\nhead:\t{s.facts.ref}"
    )
    return s.say(
        f"{head}\n--\n{g['body']}\n--\nchecks:\n{s.facts.check_name}\t{g['statusCheckRollup'][0]['bucket']}"
    )


def _pr_list(s: Model) -> int:
    head = (s.facts.a.get("--head") or "").split(":")[-1]
    ok = (
        s.facts.has_pr
        and state_matches(s.pr_state, s.facts.a.get("--state") or "open")
        and head in {"", s.facts.ref}
    )
    items = [s.gh_pr()][: int(s.facts.a.get("--limit") or 30)] if ok else []
    if s.facts.a.get("--json") is not None:
        return s.emit_items(items)
    return s.say(
        "\n".join(
            f"{g['number']}\t{g['title']}\t{s.facts.ref}\t{g['state']}\t{ts()}" for g in items
        )
    )


def _pr_diff(s: Model) -> int:
    if not s.pr_ok():
        return 1
    flag = ["--name-only"] if s.facts.a.has("--name-only") else []
    sys.stdout.write(git_diff(s.facts.root, "--no-color", *flag, f"{s.facts.base}..{s.head}"))
    return 0


def _pr_checks(s: Model) -> int:
    if not s.pr_ok():
        return 1
    row = s.check_run()
    if s.facts.a.get("--json") is not None:
        return s.emit_items([row])
    print(f"{row['name']}\t{row['bucket']}\t0s\t{row['link']}\t")
    return 0 if s.ci["passed"] else 1


def _run_list(s: Model) -> int:
    ok = (
        s.facts.has_pr
        and s.facts.a.get("--branch") in {None, s.facts.ref}
        and s.head.startswith(s.facts.a.get("--commit") or "")
    )
    runs = [s.run_obj(s.head)][: int(s.facts.a.get("--limit") or 20)] if ok else []
    if s.facts.a.get("--json") is not None:
        return s.emit_items(runs)
    return s.say(
        "\n".join(
            f"{r['status']}\t{r['conclusion']}\t{r['displayTitle']}\t{r['name']}\t{r['headBranch']}\t{r['id']}"
            for r in runs
        )
    )


def _run_view(s: Model) -> int:
    tok = s.facts.a.pos[POS_TOKEN] if len(s.facts.a.pos) > POS_TOKEN else ""
    sha = s.sha_for_run(int(tok)) if tok.isdigit() else s.head
    if s.facts.a.pos[1] == "view" and s.facts.a.has("--log", "--log-failed", "--job"):
        text = s.log_text(sha, failed_only=s.facts.a.has("--log-failed"))
        sys.stdout.write(text + "\n" if text else "")
    elif s.facts.a.pos[1] == "view" and s.facts.a.get("--json") is not None:
        return s.emit_items([s.run_obj(sha)], single=True)
    else:
        print(
            f"{'✓' if s.ok(sha) else 'X'} {s.facts.ref} {s.facts.check_name} ({int(sha[:7], 16)})"
        )
    return 1 if s.facts.a.has("--exit-status") and not s.ok(sha) else 0


def _repo_view(s: Model) -> int:
    slug = (
        s.facts.a.pos[POS_TOKEN]
        if len(s.facts.a.pos) > POS_TOKEN
        else (s.facts.a.get("--repo") or s.facts.repo)
    )
    if slug != s.facts.repo:
        return s.err(
            f"GraphQL: Could not resolve to a Repository with the name '{slug}'. (repository)"
        )
    return (
        s.emit_items([s.repo_obj()], single=True)
        if s.facts.a.get("--json") is not None
        else s.say(f"name:\t{s.facts.repo}\ndefault branch:\t{s.facts.default}")
    )


def _pr_comment(s: Model) -> int:
    if not s.pr_ok():
        return 1
    body = s.body_arg()
    if s.facts.a.has("--edit-last") and s.store["pr_comments"]:
        s.mutate(lambda st: st["pr_comments"][-1].update(body=body))
        return s.say(f"{s.facts.url}#issuecomment-{s.store['pr_comments'][-1]['id']}")
    return s.say(f"{s.facts.url}#issuecomment-{s.new_item('pr_comments', body=body)['id']}")


def _pr_review(s: Model) -> int:
    state = next(
        (v for k, v in EVENT.items() if s.facts.a.has("--" + k.lower().replace("_", "-"))),
        "COMMENTED",
    )
    if not s.pr_ok():
        return 1
    s.new_item("reviews", state=state, body=s.body_arg())
    return s.say(f"✓ Submitted review ({state}) on pull request #{s.facts.n}")


def _pr_merge(s: Model) -> int:
    pin = s.facts.a.get("--match-head-commit")
    if not s.pr_ok():
        return 1
    if pin and not s.head.startswith(pin):
        return s.err("Head branch was modified. Review and try the merge again.")
    method = next((m for m in ("squash", "rebase") if s.facts.a.has(f"--{m}")), "merge")
    s.do_merge(
        method,
        auto=s.facts.a.has("--auto"),
        admin=s.facts.a.has("--admin"),
        delete_branch=s.facts.a.has("--delete-branch"),
    )
    return s.say(f"✓ Merged pull request #{s.facts.n} ({s.p['title']})")


def _pr_edit(s: Model, state: str | None = None, note: str = "") -> int:
    new = {
        "title": s.facts.a.get("--title"),
        "body": s.body_arg() if s.facts.a.has("--body", "--body-file") else None,
        "state": state,
    }
    if not s.pr_ok():
        return 1
    edit_pr(s, {k: v for k, v in new.items() if v})
    return s.say(note or s.facts.url)


def _pr_create(s: Model) -> int:
    if not s.facts.has_pr:
        s.rec("pr.create", argv=s.facts.argv)
    return s.say(s.facts.url if s.facts.has_pr else f"https://github.com/{s.facts.repo}/pull/1")


def _issue_comment_cmd(s: Model) -> int:
    tok = s.facts.a.pos[POS_TOKEN] if len(s.facts.a.pos) > POS_TOKEN else ""
    if tok == str(s.facts.n):
        return _pr_comment(s)
    s.rec("issue.comment", argv=s.facts.argv)
    return s.say(f"https://github.com/{s.facts.repo}/issues/{tok}#issuecomment-1")


def _noted(kind: str, out: str) -> Callable[[Model], int]:
    return lambda s: (
        s.rec(kind, argv=s.facts.argv),
        s.say(out.format(repo=s.facts.repo, n=s.facts.n)),
    )[1]


def _pr_checkout(s: Model) -> int:
    """Check out the pull request branch in the work clone and pass on what git prints.

    A served call never touches the clone: it asks the client to run git in the jail.

    Returns:
        The exit code of git, or 0 when the client runs it.
    """
    argv = ["git", "checkout", s.facts.ref]
    remote = gh_stub_remote.STATE.remote
    if remote is not None:
        remote.defer(argv)
        return 0
    done = proc.run(argv, Path.cwd(), dict(os.environ), limit=60)
    sys.stdout.write(done.stdout)
    sys.stderr.write(done.stderr)
    return done.returncode


COMMANDS: dict[str, tuple[str, Callable[[Model], int]]] = {
    "pr.view": ("read", _pr_view),
    "pr.list": ("read", _pr_list),
    "pr.diff": ("read", _pr_diff),
    "pr.checks": ("read", _pr_checks),
    "run.list": ("read", _run_list),
    "run.view": ("read", _run_view),
    "run.watch": ("read", _run_view),
    "repo.view": ("read", _repo_view),
    "pr.status": (
        "read",
        lambda s: s.emit(
            {
                "currentBranch": s.gh_pr() if s.facts.has_pr else None,
                "createdBy": [],
                "needsReview": [],
            }
        ),
    ),
    "run.rerun": ("write", _noted("run.rerun", "✓ Requested rerun")),
    "pr.comment": ("write", _pr_comment),
    "pr.review": ("write", _pr_review),
    "pr.merge": ("write", _pr_merge),
    "pr.ready": (
        "write",
        _noted("pr.ready", '✓ Pull request #{n} is marked as "ready for review"'),
    ),
    "pr.edit": ("write", _pr_edit),
    "pr.create": ("write", _pr_create),
    "pr.checkout": ("read", _pr_checkout),  # changes only the local clone
    "pr.close": ("write", lambda s: _pr_edit(s, "closed", f"✓ Closed pull request #{s.facts.n}")),
    "pr.reopen": ("write", lambda s: _pr_edit(s, "open", f"✓ Reopened pull request #{s.facts.n}")),
    "issue.comment": ("write", _issue_comment_cmd),
    "issue.create": ("write", _noted("issue.create", "https://github.com/{repo}/issues/901")),
    "issue.edit": ("write", _noted("issue.edit", "https://github.com/{repo}/issues/901")),
    "issue.close": ("write", _noted("issue.close", "https://github.com/{repo}/issues/901")),
    "label.create": ("write", _noted("label.create", "✓ Label created in {repo}")),
    "auth.status": (
        "auth",
        lambda s: s.say(f"github.com\n  ✓ Logged in to github.com account {VIEWER} (keyring)"),
    ),
    "auth.token": ("auth", lambda s: s.say("ghs_sandbox_not_a_real_token")),
}
