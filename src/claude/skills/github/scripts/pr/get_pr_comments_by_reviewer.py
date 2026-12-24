#!/usr/bin/env python3
"""Get PR comments grouped by reviewer login.

Retrieves review comments and optionally issue comments for one or more PRs,
then groups them by reviewer. Supports filtering by reviewer, date range,
and comment type.

Exit codes follow ADR-035:
    0 - Success
    1 - Invalid parameters
    2 - Config or usage error
    3 - External error (API failure, or the PR was not found)
    4 - Auth error
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import warnings
from datetime import UTC, datetime
from typing import Any, cast

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from skill_bootstrap import ensure_plugin_paths

ensure_plugin_paths(__file__)

from github_core.api import (
    assert_gh_authenticated,
    error_and_exit,
    gh_api_paginated,
    gh_graphql,
    resolve_repo_params,
)
from github_core.bot_config import canonicalize_login
from github_core.output import add_output_format_arg, get_output_format

# ---------------------------------------------------------------------------
# Core logic
# ---------------------------------------------------------------------------

_PR_AUTHOR_QUERY = """\
query($owner: String!, $repo: String!, $number: Int!) {
  repository(owner: $owner, name: $repo) {
    pullRequest(number: $number) {
      author {
        login
        ... on Bot { databaseId }
        ... on User { databaseId }
      }
    }
  }
}"""


def _parse_iso_date(date_str: str) -> datetime | None:
    """Parse an ISO 8601 date string to a timezone-aware datetime."""
    if not date_str:
        return None
    try:
        dt = datetime.fromisoformat(date_str.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=UTC)
        return dt
    except ValueError:
        return None


def _account_id(actor: dict[str, Any]) -> int | None:
    """Return a numeric REST or GraphQL account ID when present."""
    account_id = actor.get("id")
    if not isinstance(account_id, int):
        account_id = actor.get("databaseId")
    return account_id if isinstance(account_id, int) else None


def _actor_login(actor: dict[str, Any], context: str) -> str:
    """Return a string login, rejecting malformed API actor payloads."""
    login = actor.get("login")
    if login is None:
        return ""
    if not isinstance(login, str):
        raise RuntimeError(f"{context} login is not a string")
    return login


def _fetch_complete_comments(endpoint: str) -> list[dict[str, Any]]:
    """Reject the pagination helper's documented partial result."""
    with warnings.catch_warnings():
        warnings.simplefilter("error", UserWarning)
        try:
            return cast(list[dict[str, Any]], gh_api_paginated(endpoint))
        except UserWarning as exc:
            raise RuntimeError(f"Incomplete pagination for {endpoint}: {exc}") from exc


def _fetch_pr_author(owner: str, repo: str, pr_number: int) -> tuple[str, int | None]:
    """Fetch the PR author login and numeric account ID when available."""
    response = gh_graphql(
        _PR_AUTHOR_QUERY,
        {
            "owner": owner,
            "repo": repo,
            "number": pr_number,
        },
    )
    repository = response.get("repository")
    pull_request = repository.get("pullRequest") if isinstance(repository, dict) else None
    if not isinstance(pull_request, dict):
        error_and_exit(f"PR #{pr_number} not found", 3)
    assert isinstance(pull_request, dict)
    author = pull_request.get("author")
    if author is None:
        return "", None
    if not isinstance(author, dict):
        raise RuntimeError("PR author payload is not an object")
    return _actor_login(author, "PR author"), _account_id(author)


def _reviewer_entry(
    reviewer_map: dict[str, dict[str, Any]],
    login: str,
    user_type: str,
    actor_id: int | None,
) -> dict[str, Any]:
    """Return an ID-first reviewer entry while preserving observed aliases."""
    if actor_id is not None:
        for candidate in reviewer_map.values():
            if actor_id in candidate["actor_ids"]:
                return candidate

    existing_entry = reviewer_map.get(login)
    if existing_entry is not None and (
        actor_id is None
        or not existing_entry["actor_ids"]
        or actor_id in existing_entry["actor_ids"]
    ):
        return existing_entry

    key = login if login not in reviewer_map else f"{login}#{actor_id}"
    entry = {
        "login": login,
        "user_type": user_type,
        "total_comments": 0,
        "review_comments": 0,
        "issue_comments": 0,
        "prs": [],
        "comments": [],
        "aliases": [],
        "actor_ids": [],
    }
    reviewer_map[key] = entry
    return entry


def get_pr_comments_by_reviewer(
    owner: str,
    repo: str,
    pr_numbers: list[int],
    *,
    include_reviewers: list[str] | None = None,
    exclude_reviewers: list[str] | None = None,
    since: str = "",
    until: str = "",
    comment_type: str = "all",
    exclude_self_comments: bool = True,
) -> dict[str, Any]:
    """Group PR comments by reviewer login.

    Args:
        owner: Repository owner.
        repo: Repository name.
        pr_numbers: List of PR numbers to fetch comments from.
        include_reviewers: Only include these reviewer logins.
        exclude_reviewers: Exclude these reviewer logins.
        since: ISO 8601 date; only comments after this date.
        until: ISO 8601 date; only comments before this date.
        comment_type: "review", "issue", or "all".
        exclude_self_comments: Skip comments by the PR author on their own PR.

    Returns:
        Dict with grouped reviewer data and summary.
    """
    since_dt = _parse_iso_date(since)
    until_dt = _parse_iso_date(until)
    # Canonicalize both the filters and the observed logins so one integration
    # reaching the API under several logins groups as one reviewer (issue
    # #4378). Filters are canonicalized too, so a caller naming any alias still
    # matches the actor.
    include_set = {canonicalize_login(r) for r in include_reviewers} if include_reviewers else None
    exclude_set = {canonicalize_login(r) for r in exclude_reviewers} if exclude_reviewers else set()

    reviewer_map: dict[str, dict[str, Any]] = {}
    total_comments = 0
    prs_processed = 0

    for pr_number in pr_numbers:
        pr_author, pr_author_id = _fetch_pr_author(owner, repo, pr_number)
        comments: list[dict[str, Any]] = []

        if comment_type in ("review", "all"):
            review_comments = _fetch_complete_comments(
                f"repos/{owner}/{repo}/pulls/{pr_number}/comments"
            )
            for c in review_comments:
                user = c.get("user")
                if user is None:
                    continue
                if not isinstance(user, dict):
                    raise RuntimeError("Review comment user payload is not an object")
                comments.append(
                    {
                        "login": _actor_login(user, "review comment author"),
                        "actor_id": _account_id(user),
                        "user_type": user.get("type", "User"),
                        "body": c.get("body", ""),
                        "created_at": c.get("created_at", ""),
                        "updated_at": c.get("updated_at", ""),
                        "path": c.get("path"),
                        "html_url": c.get("html_url"),
                        "comment_type": "review",
                        "pr_number": pr_number,
                    }
                )

        if comment_type in ("issue", "all"):
            issue_comments = _fetch_complete_comments(
                f"repos/{owner}/{repo}/issues/{pr_number}/comments"
            )
            for c in issue_comments:
                user = c.get("user")
                if user is None:
                    continue
                if not isinstance(user, dict):
                    raise RuntimeError("Issue comment user payload is not an object")
                comments.append(
                    {
                        "login": _actor_login(user, "issue comment author"),
                        "actor_id": _account_id(user),
                        "user_type": user.get("type", "User"),
                        "body": c.get("body", ""),
                        "created_at": c.get("created_at", ""),
                        "updated_at": c.get("updated_at", ""),
                        "path": None,
                        "html_url": c.get("html_url"),
                        "comment_type": "issue",
                        "pr_number": pr_number,
                    }
                )

        author_key = canonicalize_login(pr_author, pr_author_id)
        for comment in comments:
            observed = comment["login"]
            if not isinstance(observed, str):
                raise RuntimeError("Normalized comment login is not a string")
            if not observed:
                continue
            actor_id = comment["actor_id"]
            login = canonicalize_login(observed, actor_id)
            is_self_comment = (
                actor_id == pr_author_id
                if actor_id is not None and pr_author_id is not None
                else login == author_key
            )
            if exclude_self_comments and is_self_comment:
                continue
            if include_set and login not in include_set:
                continue
            if login in exclude_set:
                continue

            created_dt = _parse_iso_date(comment["created_at"])
            if since_dt and created_dt and created_dt < since_dt:
                continue
            if until_dt and created_dt and created_dt > until_dt:
                continue

            entry = _reviewer_entry(
                reviewer_map,
                login,
                comment["user_type"],
                actor_id,
            )
            if observed not in entry["aliases"]:
                entry["aliases"].append(observed)
            if actor_id is not None and actor_id not in entry["actor_ids"]:
                entry["actor_ids"].append(actor_id)
            entry["total_comments"] += 1
            if comment["comment_type"] == "review":
                entry["review_comments"] += 1
            else:
                entry["issue_comments"] += 1
            if pr_number not in entry["prs"]:
                entry["prs"].append(pr_number)
            entry["comments"].append(
                {
                    "pr_number": comment["pr_number"],
                    "body": comment["body"],
                    "created_at": comment["created_at"],
                    "path": comment["path"],
                    "html_url": comment["html_url"],
                    "comment_type": comment["comment_type"],
                }
            )
            total_comments += 1

        prs_processed += 1

    reviewers = sorted(
        reviewer_map.values(),
        key=lambda r: r["total_comments"],
        reverse=True,
    )

    output = {
        "success": True,
        "owner": owner,
        "repo": repo,
        "prs_processed": prs_processed,
        "total_reviewers": len(reviewers),
        "total_comments": total_comments,
        "reviewers": reviewers,
    }

    reviewer_summary = ", ".join(f"{r['login']}({r['total_comments']})" for r in reviewers[:5])
    print(
        f"Grouped {total_comments} comments from {prs_processed} PR(s) "
        f"across {len(reviewers)} reviewer(s): {reviewer_summary}",
        file=sys.stderr,
    )

    return output


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


_HELP_EPILOG = """\
examples:
  %(prog)s --pull-request 123
  %(prog)s --pull-request 123 124 --include-reviewer octocat

exit codes:
  0  success
  2  config or usage error
  3  external error (API failure, or PR not found)
  4  auth error
"""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Get PR comments grouped by reviewer login.",
        epilog=_HELP_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--owner", default="", help="Repository owner")
    parser.add_argument("--repo", default="", help="Repository name")
    parser.add_argument(
        "--pull-request",
        type=int,
        nargs="+",
        required=True,
        help="One or more PR numbers",
    )
    parser.add_argument(
        "--include-reviewer",
        nargs="*",
        default=None,
        help="Only include these reviewer logins",
    )
    parser.add_argument(
        "--exclude-reviewer",
        nargs="*",
        default=None,
        help="Exclude these reviewer logins",
    )
    parser.add_argument(
        "--since",
        default="",
        help="Only comments after this ISO 8601 date",
    )
    parser.add_argument(
        "--until",
        default="",
        help="Only comments before this ISO 8601 date",
    )
    parser.add_argument(
        "--comment-type",
        choices=["review", "issue", "all"],
        default="all",
        help="Type of comments to include (default: all)",
    )
    parser.add_argument(
        "--include-self-comments",
        action="store_true",
        help="Include comments by the PR author on their own PR",
    )
    add_output_format_arg(parser)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    assert_gh_authenticated()

    resolved = resolve_repo_params(args.owner, args.repo)
    owner = resolved.owner
    repo = resolved.repo

    try:
        result = get_pr_comments_by_reviewer(
            owner,
            repo,
            args.pull_request,
            include_reviewers=args.include_reviewer,
            exclude_reviewers=args.exclude_reviewer,
            since=args.since,
            until=args.until,
            comment_type=args.comment_type,
            exclude_self_comments=not args.include_self_comments,
        )
    except (RuntimeError, subprocess.TimeoutExpired) as exc:
        error_and_exit(f"Failed to get PR comments: {exc}", 3)

    if get_output_format(args.output_format) == "json":
        print(json.dumps(result, indent=2))
        return 0
    print(
        f"{result['total_comments']} comment(s) from {result['total_reviewers']} "
        f"reviewer(s) on {result['prs_processed']} PR(s)"
    )
    for reviewer in result["reviewers"]:
        print(f"  {reviewer['login']}: {reviewer['total_comments']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
