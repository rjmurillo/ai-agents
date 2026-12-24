#!/usr/bin/env python3
"""Keep one pull request comment that explains a red dispatch closure check.

`Verify dispatch closure against base` goes red on every deliberate change to the
completion gate's own code. Without an explanation on the pull request, an author
cannot tell that result from a regression (issue #7852). When the pull request also
changes the checker, the comment says that the base branch's copy ran.

The report arrives in ``CLOSURE_REPORT``, a job output `_closure_report.py` wrote.
This script never reads the pull request head. File names in the report come from
the head, so each one is escaped again before it enters Markdown.

  * findings: post the comment, or update the earlier one;
  * no findings: update an earlier comment, and never post a new one;
  * no report: change no comment and exit 2, so the wrapper raises a warning. A re-run
    of an old commit writes no report, and it must not replace a current comment.

Only a comment that the workflow's own account wrote is updated. Anyone can paste
the marker into a comment, and its author could edit the text later.

EXIT CODES (ADR-035):
  0 - the comment is current, or none is needed
  2 - configuration: a bad argument or environment value, or a bad or missing report
  3 - external: the GitHub API failed
  4 - auth: the token cannot update the comment (a refused first post exits 3)
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from scripts.ci._closure_report import MAX_ITEM_CHARS, POLICY, REGISTRY, plain  # noqa: E402
from scripts.github_core.api import (  # noqa: E402
    create_issue_comment,
    get_issue_comments,
    update_issue_comment,
)

EXIT_OK = 0
EXIT_CONFIG = 2
EXIT_EXTERNAL = 3
CHECK_NAME = "Verify dispatch closure against base"
MARKER = "<!-- DISPATCH-CLOSURE-EXPLANATION -->"
BOT_LOGIN = "github-actions[bot]"

# Report key, then what the finding means to a reader. Order is print order.
_FINDINGS = (
    ("changed", "Differs from the base branch"),
    ("removed", "Removed by this pull request"),
    ("added", "New file that the gate loads"),
    ("symlinks", "New symlink"),
    ("unresolved", "Dynamic load that the checker cannot follow. Make the load static if you can"),
)


class ReportError(Exception):
    """The report, an argument or the environment cannot be used."""


def parse_report(text: str) -> dict[str, Any]:
    """The report the closure job wrote."""
    if not text.strip():
        raise ReportError("the closure job wrote no report, so no comment was changed")
    try:
        report = json.loads(text)
        found, totals = report["found"], report["totals"]
        lists = [found[key] for key in (*dict(_FINDINGS), "stale", "checker_changed")]
        shaped = all(isinstance(items, list) for items in lists)
        shaped = shaped and all(isinstance(item, str) for items in lists for item in items)
        shaped = shaped and all(isinstance(totals[key], int) for key, _ in _FINDINGS)
        flags = (report["clean"], report["registry_changed"])
        shaped = shaped and all(isinstance(flag, bool) for flag in flags)
    except (json.JSONDecodeError, KeyError, TypeError) as exc:
        raise ReportError(f"CLOSURE_REPORT is not a closure report: {exc!r}") from exc
    if not shaped:
        raise ReportError("CLOSURE_REPORT holds a value of the wrong type")
    return dict(report)


def _code(name: str) -> str:
    """``name`` as a code span that it cannot close, capped after it is escaped.

    `<` is escaped because `post_issue_comment.py` finds its own comment by an HTML
    marker anywhere in the text, so a file name could make it overwrite this one.
    """
    escaped = plain(name).replace("`", "\\x60").replace("<", "\\x3c")
    return f"`{escaped[:MAX_ITEM_CHARS]}`"


def _finding_lines(report: dict[str, Any]) -> list[str]:
    lines: list[str] = []
    for key, meaning in _FINDINGS:
        items = report["found"][key]
        if not items:
            continue
        lines += [f"**{meaning}**", "", *(f"- {_code(item)}" for item in items)]
        hidden = report["totals"][key] - len(items)
        if hidden > 0:
            lines.append(f"- and {hidden} more in the job log")
        lines.append("")
    return lines


def _next_steps(report: dict[str, Any], policy_url: str) -> list[str]:
    found = report["found"]
    blocking = [item for key, _ in _FINDINGS for item in found[key]]
    policy = (
        "The agent that works on this pull request decides the disposition. "
        f"It needs no owner approval ([policy]({policy_url}))."
    )
    if blocking == found["changed"] == [REGISTRY]:
        return [
            f"The only finding is the disposition registry, {_code(REGISTRY)}. "
            "The gate reads that file, so every change to it turns this check red. "
            "A registry change cannot waive itself, so the completion gate still reports this "
            "pull request. "
            "Do not open another registry pull request for it, because that one is red too. "
            "Review the entry, write the reason in the pull request body, and decide on the "
            "merge from the required checks.",
            "",
            policy,
        ]
    steps = [
        "1. Read each file above. If this pull request did not mean to change it, revert it.",
        "2. If the change is deliberate, keep it. "
        "Do not edit the file only to turn this check green.",
        f"3. Record a disposition in the `{CHECK_NAME}` entry of {_code(REGISTRY)}, in its own "
        "pull request. Add this pull request's number to `pull_requests`. Add the files above "
        "and why they change to `reason`. Make sure that `expires` is a future date.",
        "4. Merge that pull request first. Then merge the base branch into this one. "
        "The completion gate accepts only a registry that matches the base branch.",
        "",
        policy,
    ]
    if report["registry_changed"]:
        steps += ["", "The registry change in this pull request cannot waive this pull request."]
    return steps


def render(report: dict[str, Any], head_sha: str, run_url: str, repo_url: str) -> str:
    """The comment body for this report."""
    where = f"commit `{head_sha[:12]}` ([job log]({run_url}))"
    if report["clean"]:
        return "\n".join(
            [
                MARKER,
                f"## `{CHECK_NAME}` has no findings",
                "",
                f"The earlier findings are gone at {where}. No action is needed.",
            ]
        )
    lines = [
        MARKER,
        f"## Why `{CHECK_NAME}` is red",
        "",
        "The check compares the files that the merge completion gate runs or reads with the "
        "base branch, and it looks for new symlinks. "
        "It reports every difference, deliberate or not. "
        "It does not test whether the change is correct, and this comment does not approve it.",
        "",
        f"Findings at {where}:",
        "",
        *_finding_lines(report),
        "### What to do",
        "",
        *_next_steps(report, f"{repo_url}/blob/main/{POLICY}"),
    ]
    if report["found"]["checker_changed"]:
        names = ", ".join(_code(item) for item in report["found"]["checker_changed"])
        lines += [
            "",
            "### This pull request also changes the checker",
            "",
            f"It changes {names}. The job uses the base branch's copy, so the new version "
            "cannot clear its own result. The new version takes effect after the merge. "
            "Until then, use its own tests as the evidence.",
        ]
    if report["found"]["stale"]:
        lines += [
            "",
            "The base branch also moved some gate files after this branch started. "
            "The log lists them as STALE. They do not fail the check.",
        ]
    return "\n".join(lines)


def find_comment(comments: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The explanation this workflow posted earlier, or None."""
    for comment in comments:
        author = (comment.get("user") or {}).get("login")
        if author == BOT_LOGIN and str(comment.get("body") or "").startswith(MARKER):
            return comment
    return None


def sync(owner: str, repo: str, number: int, clean: bool, body: str) -> str:
    """Bring the comment in line with ``body`` and say what was done."""
    existing = find_comment(get_issue_comments(owner, repo, number))
    if existing is None:
        if clean:
            return "no comment needed"
        create_issue_comment(owner, repo, number, body)
        return "comment posted"
    if existing["body"] == body:
        return "comment is current"
    update_issue_comment(owner, repo, existing["id"], body)
    return "comment updated"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n", maxsplit=1)[0])
    parser.add_argument("--pull-number", type=int, required=True)
    parser.add_argument("--head-sha", required=True, help="Head commit the report describes.")
    parser.add_argument(
        "--dry-run", action="store_true", help="Print the comment and call no GitHub API."
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        slug = os.environ.get("GITHUB_REPOSITORY", "")
        if not re.fullmatch(r"[\w.-]+/[\w.-]+", slug):
            raise ReportError("GITHUB_REPOSITORY is not owner/name")
        if not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", args.head_sha):
            raise ReportError("--head-sha is not a full commit id")
        report = parse_report(os.environ.get("CLOSURE_REPORT", ""))
    except ReportError as exc:
        print(plain(f"ERROR: {exc}"), file=sys.stderr)
        return EXIT_CONFIG
    owner, repo = slug.split("/")
    repo_url = f"{os.environ.get('GITHUB_SERVER_URL', 'https://github.com')}/{slug}"
    run_url = f"{repo_url}/actions/runs/{os.environ.get('GITHUB_RUN_ID', '')}"
    body = render(report, args.head_sha, run_url, repo_url)
    if args.dry_run:
        print(body)
        return EXIT_OK
    try:
        done = sync(owner, repo, args.pull_number, report["clean"], body)
    except (subprocess.TimeoutExpired, RuntimeError) as exc:
        print(plain(f"ERROR: the GitHub API call failed: {exc}"), file=sys.stderr)
        return EXIT_EXTERNAL
    print(f"dispatch-closure: {done}")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
