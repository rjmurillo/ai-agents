"""Keep one pull request comment that explains a red dispatch closure check.

`Verify dispatch closure against base` goes red on every deliberate change to the
completion gate's own code. Without an explanation on the pull request, an author
cannot tell that result from a regression (issue #7852). When the pull request also
changes the checker, the comment says that the base branch's copy ran.

The report arrives in ``CLOSURE_REPORT``, a job output `dispatch_closure_report.py`
wrote. This module reads the head's commit id, never its files. File names in the
report come from the head, so each one is escaped again before it enters Markdown.

  * findings: post the comment, or update the earlier one;
  * no findings: update an earlier comment, and never post a new one;
  * no report: change no comment and exit 2, so the wrapper raises a warning;
  * a report on a commit that is no longer the head: change no comment. A re-run of
    only this job on an old run gets that run's old report again.

Only a comment that the workflow's own account wrote is updated. Anyone can paste
the marker into a comment, and its author could edit the text later.

EXIT CODES (ADR-035):
  0 - the comment is current, none is needed, or the report is on an old commit
  1 - the comment list, a post or an update timed out, or a post or an update gave an
      unreadable answer; the traceback names it
  2 - configuration: a bad argument, or a bad or missing report
  3 - external: the GitHub API refused a call, or the head or the comment list could
      not be read
  4 - auth: the token cannot update the comment (a refused first post exits 3)
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import TYPE_CHECKING

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.github_core.api import (
    create_issue_comment,
    get_issue_comments,
    gh_api_get,
    update_issue_comment,
)
from scripts.validation.dispatch_closure_report import (
    MAX_ITEM_CHARS,
    POLICY,
    REGISTRY,
    ClosurePayload,
    plain,
)

if TYPE_CHECKING:
    from collections.abc import Sequence

EXIT_OK = 0
EXIT_CONFIG = 2
EXIT_EXTERNAL = 3
CHECK_NAME = "Verify dispatch closure against base"
MARKER = "<!-- DISPATCH-CLOSURE-EXPLANATION -->"
BOT_LOGIN = "github-actions[bot]"

# Report key, then what the finding means to a reader. Order is print order.
FINDINGS = {
    "changed": "Differs from the base branch",
    "removed": "Removed by this pull request",
    "added": "New file that the gate loads",
    "symlinks": "New symlink",
    "unresolved": ("Dynamic load that the checker cannot follow. Make the load static if you can"),
}
_INTRO = (
    "The check compares the files that the merge completion gate runs or reads with the "
    "base branch, and it looks for new symlinks. It reports every difference, deliberate "
    "or not. It does not test whether the change is correct, and this comment does not "
    "approve it."
)
_REGISTRY_ONLY = (
    f"The only finding is the disposition registry, `{REGISTRY}`. The gate reads that file, "
    "so every change to it turns this check red. A registry change cannot waive itself. Do "
    "not open another registry pull request for it, because that one is red too. Review the "
    "entry, write the reason in the pull request body, and decide on the merge from the "
    "required checks."
)
_STEPS = f"""\
1. Read each file above. If this pull request did not mean to change it, revert it.
2. If the change is deliberate, keep it. Do not edit the file only to turn this check green.
3. Record a disposition in the `{CHECK_NAME}` entry of `{REGISTRY}`, in its own pull request. \
Add this pull request's number to `pull_requests`. Add the files above and why they change to \
`reason`. Make sure that `expires` is a future date.
4. Merge that pull request first. Then merge the base branch into this one. The merge \
readiness check reads the registry from this branch, and it must match the base branch."""
# True for every kind of finding: the gate skips a removed file, so this names no removal.
_STAYS_RED = (
    "This check stays red until this pull request merges. Until then, the local completion gate "
    "also halts on a gate file that is changed or new, that is behind a new symlink, or that has "
    "a dynamic load it cannot follow. A disposition does not lift that halt: a person must "
    "inspect the diff and approve the run. An agent must not pass "
    "`--approve-untrusted-config` on its own."
)
_STALE_NOTE = (
    "The base branch also moved some gate files after this branch started. The log lists "
    "them as STALE. They do not fail the check."
)


def _code(name: str) -> str:
    # Escaped, then capped, so a name cannot close its code span or grow the comment past
    # GitHub's limit. `<` is escaped because post_issue_comment.py finds its own comment by
    # an HTML marker anywhere in the text, so a name could make it overwrite this one.
    escaped = plain(name).replace("`", "\\x60").replace("<", "\\x3c")
    return f"`{escaped[:MAX_ITEM_CHARS]}`"


def _finding_list(report: ClosurePayload) -> str:
    blocks = []
    for key, meaning in FINDINGS.items():
        items = report.found[key]
        if items:
            lines = [f"**{meaning}**", "", *(f"- {_code(item)}" for item in items)]
            hidden = report.totals[key] - len(items)
            if hidden:
                lines.append(f"- and {hidden} more in the job log")
            blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


def _next_steps(report: ClosurePayload, repo_url: str) -> list[str]:
    policy = (
        "The agent that works on this pull request decides the disposition. "
        f"It needs no owner approval ([policy]({repo_url}/blob/main/{POLICY}))."
    )
    if report.registry_changed and sum(report.totals[key] for key in FINDINGS) == 1:
        return [_REGISTRY_ONLY, policy, _STAYS_RED]
    steps = [_STEPS, policy, _STAYS_RED]
    if report.registry_changed:
        steps.append("The registry change in this pull request cannot waive this pull request.")
    return steps


def render(report: ClosurePayload, head_sha: str, run_url: str, repo_url: str) -> str:
    """Write the comment for this report.

    Returns:
        The Markdown body, marker first.
    """
    where = f"commit `{head_sha[:12]}` ([job log]({run_url}))"
    if report.clean:
        title = f"{MARKER}\n## `{CHECK_NAME}` has no findings"
        return f"{title}\n\nThe earlier findings are gone at {where}. No action is needed."
    parts = [
        f"{MARKER}\n## Why `{CHECK_NAME}` is red",
        _INTRO,
        f"Findings at {where}:",
        _finding_list(report),
        "### What to do",
        *_next_steps(report, repo_url),
    ]
    checker = report.found["checker_changed"]
    if checker:
        names = ", ".join(_code(item) for item in checker)
        parts += [
            "### This pull request also changes the checker",
            (
                f"It changes {names}. The job uses the base branch's copy, so the new version "
                "cannot clear its own result. The new version takes effect after the merge. "
                "Until then, use its own tests as the evidence."
            ),
        ]
    if report.found["stale"]:
        parts.append(_STALE_NOTE)
    return "\n\n".join(parts)


def _is_ours(user: dict[str, str] | None, body: str | None) -> bool:
    # GitHub sends a null user for a deleted account.
    return bool(user and body and user["login"] == BOT_LOGIN and body.startswith(MARKER))


def sync(slug: str, number: int, body: str, *, clean: bool) -> str:
    """Bring the comment in line with ``body``.

    Returns:
        What was done, for the log.
    """
    owner, repo = slug.split("/")
    comments = get_issue_comments(owner, repo, number)
    existing = next((c for c in comments if _is_ours(c["user"], c["body"])), None)
    if existing is None:
        if clean:
            return "no comment needed"
        create_issue_comment(owner, repo, number, body)
        return "comment posted"
    if existing["body"] == body:
        return "comment is current"
    update_issue_comment(owner, repo, existing["id"], body)
    return "comment updated"


def commit_id(value: str) -> str:
    """Check a full commit id. Argparse turns the error into exit 2.

    Returns:
        ``value``, unchanged.

    Raises:
        ValueError: ``value`` is anything else.
    """
    if not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", value):
        raise ValueError(value)
    return value


def build_parser() -> argparse.ArgumentParser:
    """Describe the command line.

    Returns:
        The parser.
    """
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n", maxsplit=1)[0])
    parser.add_argument("--repo", required=True, help="Repository as owner/name.")
    parser.add_argument("--pull-number", type=int, required=True)
    parser.add_argument("--head-sha", type=commit_id, required=True, help="Commit of the report.")
    parser.add_argument("--run-id", required=True, help="Workflow run that wrote the report.")
    parser.add_argument(
        "--dry-run", action="store_true", help="Print the comment and call no GitHub API."
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Bring the comment in line with ``$CLOSURE_REPORT``.

    Returns:
        An exit code from the module docstring.
    """
    args = build_parser().parse_args(argv)
    text = os.environ.get("CLOSURE_REPORT")
    if not text:
        print("ERROR: the closure job wrote no report; no comment was changed", file=sys.stderr)
        return EXIT_CONFIG
    try:
        report = ClosurePayload(**json.loads(text))
    except (TypeError, ValueError) as exc:
        print(plain(f"ERROR: CLOSURE_REPORT is not a closure report: {exc}"), file=sys.stderr)
        return EXIT_CONFIG
    repo_url = f"https://github.com/{args.repo}"
    body = render(report, args.head_sha, f"{repo_url}/actions/runs/{args.run_id}", repo_url)
    if args.dry_run:
        print(body)
        return EXIT_OK
    pull, error = gh_api_get(f"repos/{args.repo}/pulls/{args.pull_number}")
    match pull:
        case {"head": {"sha": args.head_sha}}:
            done = sync(args.repo, args.pull_number, body, clean=report.clean)
        case {"head": {"sha": str()}}:
            done = f"{args.head_sha} is no longer the head; no comment was changed"
        case _:
            reason = error or "the answer has no head commit"
            print(plain(f"ERROR: cannot read the pull request: {reason}"), file=sys.stderr)
            return EXIT_EXTERNAL
    print(f"dispatch-closure: {done}")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
