#!/usr/bin/env python3
"""Detect PR review comments on files that no longer exist at PR HEAD.

When bot reviewers comment on multi-commit PRs, earlier comments may reference
files that were deleted or replaced in later commits.  This script identifies
those stale comments so they can be resolved or ignored.

Exit codes follow ADR-035:
    0 - Success
    2 - Configuration or usage error (missing args, plugin lib not found, invalid repo)
    3 - External error (API failure, PR not found)
    4 - Auth error
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Callable
from typing import Any

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from skill_bootstrap import ensure_plugin_paths

ensure_plugin_paths(__file__, (".claude", "lib"))

from github_core.api import (
    assert_gh_authenticated,
    gh_api_paginated,
    gh_graphql,
    resolve_repo_params,
)
from github_core.bot_config import is_bot
from github_core.output import add_output_format_arg, get_output_format
from github_core.review_thread_pager import collect_all_review_threads

# ---------------------------------------------------------------------------
# GraphQL: fetch all review threads with path and line info
# ---------------------------------------------------------------------------

_REVIEW_THREADS_QUERY = """\
query($owner: String!, $name: String!, $prNumber: Int!, $cursor: String) {
    repository(owner: $owner, name: $name) {
        pullRequest(number: $prNumber) {
            reviewThreads(first: 100, after: $cursor) {
                pageInfo { hasNextPage endCursor }
                nodes {
                    id
                    isOutdated
                    path
                    line
                    comments(first: 1) {
                        nodes {
                            author {
                                login
                            }
                        }
                    }
                }
            }
        }
    }
}"""


def fetch_review_threads(
    owner: str,
    repo: str,
    pr_number: int,
) -> list[dict[str, Any]]:
    """Fetch all review threads for a PR via GraphQL, paging to the last page.

    Returns a list of thread dicts with id, path, line, and author.

    Raises:
        RuntimeError: On GraphQL transport or response errors, a missing
            cursor, or more pages than the page cap. The read is never
            returned partial.
        SystemExit: Code 3 when the PR does not exist.
    """

    def fetch_page(cursor: str | None) -> dict[str, Any]:
        variables: dict[str, Any] = {"owner": owner, "name": repo, "prNumber": pr_number}
        if cursor is not None:
            variables["cursor"] = cursor
        data: dict[str, Any] = gh_graphql(_REVIEW_THREADS_QUERY, variables)
        if (data.get("repository") or {}).get("pullRequest") is None:
            print(f"PR not found in {owner}/{repo}", file=sys.stderr)
            raise SystemExit(3)
        return data

    return collect_all_review_threads(fetch_page, pr_number)


def fetch_pr_files(owner: str, repo: str, pr_number: int) -> set[str]:
    """Fetch the set of file paths present in the PR at HEAD.

    Uses the GitHub REST API to get the file list.
    Excludes files with status 'removed' since they do not exist at HEAD.
    For renamed files, includes both the new filename and previous_filename
    to avoid false positives on review threads referencing the old path.
    """
    raw_files = gh_api_paginated(f"repos/{owner}/{repo}/pulls/{pr_number}/files")
    result: set[str] = set()
    for f in raw_files:
        if f.get("status") == "removed":
            continue
        filename = f.get("filename", "")
        if filename:
            result.add(filename)
        previous = f.get("previous_filename", "")
        if previous:
            result.add(previous)
    return result


# ---------------------------------------------------------------------------
# Core logic
# ---------------------------------------------------------------------------


def _is_bot_author(login: str) -> bool:
    """Check if a login belongs to a bot reviewer.

    Delegates to the shared is_bot utility in github_core.bot_config.
    """
    return is_bot(login)


def _classify_thread(
    thread: dict[str, Any],
    pr_files: set[str],
) -> dict[str, Any]:
    """Classify a single review thread as stale, outdated, or active."""
    path = thread.get("path") or ""
    is_outdated = thread.get("isOutdated", False)
    first_comment_nodes = thread.get("comments", {}).get("nodes", [])
    author = ""
    if first_comment_nodes and first_comment_nodes[0]:
        author_obj = first_comment_nodes[0].get("author") or {}
        author = author_obj.get("login", "")

    is_bot = _is_bot_author(author)
    file_missing = bool(path) and path not in pr_files

    if file_missing:
        reason = "File not present at PR HEAD"
    elif is_outdated:
        reason = "Thread marked outdated by GitHub (code changed since comment)"
    else:
        reason = ""

    return {
        "ThreadId": thread.get("id", ""),
        "Path": path,
        "Line": thread.get("line"),
        "Author": author,
        "IsBot": is_bot,
        "IsStale": file_missing,
        "IsOutdated": is_outdated,
        "Reason": reason,
    }


def _fetch_or_exit(
    fetch_fn: Callable[..., Any],
    owner: str,
    repo: str,
    pr_number: int,
    label: str,
) -> Any:
    """Call a fetch function, converting exceptions to ADR-035 exit 3."""
    try:
        return fetch_fn(owner, repo, pr_number)
    except SystemExit:
        raise
    except Exception as exc:
        print(f"Failed to fetch {label} for PR #{pr_number}: {exc}", file=sys.stderr)
        raise SystemExit(3) from exc


def detect_stale_comments(
    owner: str,
    repo: str,
    pr_number: int,
    *,
    bot_only: bool = False,
) -> dict[str, Any]:
    """Detect review comments referencing files absent from PR HEAD.

    Args:
        owner: Repository owner.
        repo: Repository name.
        pr_number: Pull request number.
        bot_only: If True, only classify bot-authored threads. Human
            threads are included in the output but never marked stale,
            preventing accidental bulk-resolution of human reviews.

    Returns a result dict with Owner, Repo, PullRequest, counts,
    and per-comment stale/outdated/active classification.
    """
    threads = _fetch_or_exit(fetch_review_threads, owner, repo, pr_number, "review threads")
    pr_files = _fetch_or_exit(fetch_pr_files, owner, repo, pr_number, "PR files")

    comments = [_classify_thread(t, pr_files) for t in threads]

    if bot_only:
        for c in comments:
            if not c["IsBot"]:
                c["IsStale"] = False
                c["IsOutdated"] = False
                c["Reason"] = "Skipped (human reviewer, --bot-only active)"

    stale_count = sum(1 for c in comments if c["IsStale"])
    outdated_count = sum(1 for c in comments if c["IsOutdated"] and not c["IsStale"])
    active_count = len(comments) - stale_count - outdated_count

    print(
        f"PR #{pr_number}: {stale_count} stale / {outdated_count} outdated / {active_count} active",
        file=sys.stderr,
    )

    return {
        "Success": True,
        "Owner": owner,
        "Repo": repo,
        "PullRequest": pr_number,
        "TotalComments": len(comments),
        "StaleComments": stale_count,
        "OutdatedComments": outdated_count,
        "ActiveComments": active_count,
        "Comments": comments,
    }


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


_HELP_EPILOG = """\
examples:
  %(prog)s --pull-request 123
  %(prog)s --pull-request 123 --bot-only

exit codes:
  0  success
  2  configuration or usage error
  3  external error (API failure, PR not found)
  4  auth error
"""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Detect PR review comments on files no longer at PR HEAD.",
        epilog=_HELP_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--owner", default="", help="Repository owner")
    parser.add_argument("--repo", default="", help="Repository name")
    parser.add_argument(
        "--pull-request",
        type=int,
        required=True,
        help="PR number",
    )
    parser.add_argument(
        "--bot-only",
        action="store_true",
        default=False,
        help="Only classify bot-authored threads as stale. "
        "Human threads are reported but never marked stale.",
    )
    add_output_format_arg(parser)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    assert_gh_authenticated()

    resolved = resolve_repo_params(args.owner, args.repo)
    owner = resolved.owner
    repo = resolved.repo

    result = detect_stale_comments(
        owner,
        repo,
        args.pull_request,
        bot_only=args.bot_only,
    )
    if get_output_format(args.output_format) == "json":
        print(json.dumps(result, indent=2))
        return 0
    # A character outside stdout's encoding is replaced, so it cannot change the exit code.
    reconfigure = getattr(sys.stdout, "reconfigure", None)
    if reconfigure is not None:
        reconfigure(errors="replace")
    print(
        f"PR #{args.pull_request}: {result['StaleComments']} stale, "
        f"{result['OutdatedComments']} outdated, {result['ActiveComments']} active"
    )
    for comment in result["Comments"]:
        if comment["IsStale"]:
            print(f"  {comment['ThreadId']} {comment['Path']}: {comment['Reason']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
