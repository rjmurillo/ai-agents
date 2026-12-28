#!/usr/bin/env python3
# taste-lint: ignore complexity -- pre-existing debt, unlinted before the ADR-119 source classification
# taste-lint: ignore file-size -- pre-existing debt, unlinted before the ADR-119 source classification
"""Get all comments for a GitHub Pull Request with domain classification and stale detection.

Retrieves PR review comments (code-level) and optionally issue comments (PR-level)
with full pagination support. Each comment is classified into a domain (security,
bug, style, summary, or general) for priority-based triage.

Can also detect stale comments that reference deleted files, out-of-range lines,
or changed code.

Exit codes follow ADR-035:
    0 - Success
    1 - Invalid parameters
    2 - Config or usage error
    3 - External error (API failure, or the PR was not found)
    4 - Auth error
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import subprocess
import sys
import urllib.parse
from collections import Counter
from typing import Any, NamedTuple

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from skill_bootstrap import ensure_plugin_paths

ensure_plugin_paths(__file__, (".claude", "lib"))

from github_core.api import (
    assert_gh_authenticated,
    error_and_exit,
    get_unresolved_review_threads,
    gh_api_paginated,
    resolve_repo_params,
)
from github_core.bot_config import is_bot
from github_core.comment_classification import classify_domain
from github_core.output import write_skill_error, write_skill_output

_SCRIPT_NAME = "get_pr_review_comments.py"

# ---------------------------------------------------------------------------
# Reviewer-priority classification
# ---------------------------------------------------------------------------
# Contract: .claude/skills/pr/references/respond.md, "Reviewer Priority".
# The table maps cursor[bot]=P0, humans=P1, coderabbitai[bot]=P2, Copilot=P2.
# A bot that is not one of those named reviewers falls to the deterministic
# "Unknown" tier so no comment is dropped from triage.
_REVIEWER_PRIORITY_BY_LOGIN: dict[str, str] = {
    "cursor[bot]": "P0",
    "coderabbitai[bot]": "P2",
    "copilot": "P2",
    "github-copilot[bot]": "P2",  # bot-login variant of the Copilot reviewer
    "copilot-pull-request-reviewer[bot]": "P2",  # production Copilot PR reviewer
    "copilot-pull-request-reviewer": "P2",  # User-type variant
}

_REVIEWER_TIERS: tuple[str, ...] = ("P0", "P1", "P2", "Unknown")
_DOMAIN_GROUPS: tuple[str, ...] = ("Security", "Bug", "Style", "Summary", "General")


def classify_reviewer_priority(author: str, author_type: str) -> str:
    """Map a comment author to a reviewer-priority tier.

    Order per the Reviewer Priority table in the pr skill (references/respond.md):
    P0 cursor[bot], P1 human reviewers, P2 named reviewer bots. An author that
    is a bot but not one of the named reviewer bots falls to the deterministic
    "Unknown" tier. Ghost/deleted accounts (empty author) also fall to Unknown.
    """
    if not author:
        return "Unknown"
    mapped = _REVIEWER_PRIORITY_BY_LOGIN.get(author.lower())
    if mapped is not None:
        return mapped
    if not is_bot(author, author_type or None):
        return "P1"
    return "Unknown"


def _comment_user(comment: dict[str, Any]) -> dict[str, Any]:
    """Return the GitHub user payload, or an empty payload for ghost accounts."""
    user = comment.get("user")
    return user if isinstance(user, dict) else {}


def _group_comments_by_reviewer_priority(
    comments: list[dict[str, Any]],
    include_domain: bool,
) -> dict[str, Any]:
    """Bucket comments into reviewer-priority tiers, optionally nesting domains.

    Tiers are inserted in P0, P1, P2, Unknown order. When include_domain is set,
    each tier maps a domain group (Security, Bug, Style, Summary, General order)
    to its comments; otherwise each tier maps to a flat list. Insertion order is
    the processing order the skill consumes, so the output is deterministic.
    """
    grouped: dict[str, Any] = {
        tier: ({d: [] for d in _DOMAIN_GROUPS} if include_domain else [])
        for tier in _REVIEWER_TIERS
    }
    for comment in comments:
        tier = classify_reviewer_priority(comment.get("Author", ""), comment.get("AuthorType", ""))
        if include_domain:
            domain = (comment.get("Domain") or "general").capitalize()
            bucket = domain if domain in _DOMAIN_GROUPS else "General"
            grouped[tier][bucket].append(comment)
        else:
            grouped[tier].append(comment)
    return grouped


# ---------------------------------------------------------------------------
# Stale detection helpers
# ---------------------------------------------------------------------------


def get_pr_head_sha(owner: str, repo: str, pr_number: int) -> str | None:
    """Fetch the PR's head commit SHA."""
    result = subprocess.run(
        [
            "gh",
            "api",
            f"repos/{owner}/{repo}/pulls/{pr_number}",
            "--jq",
            ".head.sha",
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )
    if result.returncode != 0:
        print(
            f"WARNING: Failed to fetch PR head SHA. Error: {result.stderr}",
            file=sys.stderr,
        )
        return None
    return result.stdout.strip() or None


def get_pr_file_tree(owner: str, repo: str, head_sha: str | None) -> list[str]:
    """Fetch and return file paths in the PR's head commit."""
    if not head_sha:
        return []

    result = subprocess.run(
        [
            "gh",
            "api",
            f"repos/{owner}/{repo}/git/trees/{head_sha}?recursive=1",
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )
    if result.returncode != 0:
        print(
            f"WARNING: Failed to fetch file tree. Error: {result.stderr}",
            file=sys.stderr,
        )
        return []

    try:
        tree_data = json.loads(result.stdout)
    except json.JSONDecodeError:
        return []

    if not tree_data or not tree_data.get("tree"):
        return []

    return [item["path"] for item in tree_data["tree"] if item.get("type") == "blob"]


def get_file_content(
    owner: str,
    repo: str,
    path: str,
    head_sha: str | None,
    content_cache: dict[str, str | None],
) -> str | None:
    """Fetch and cache file content from PR's head commit."""
    if path in content_cache:
        return content_cache[path]

    if not head_sha:
        content_cache[path] = None
        return None

    encoded_path = urllib.parse.quote(path, safe="")
    result = subprocess.run(
        [
            "gh",
            "api",
            f"repos/{owner}/{repo}/contents/{encoded_path}?ref={head_sha}",
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )

    if result.returncode != 0:
        content_cache[path] = None
        return None

    try:
        content_data = json.loads(result.stdout)
    except json.JSONDecodeError:
        content_cache[path] = None
        return None

    if not content_data or not content_data.get("content"):
        content_cache[path] = None
        return None

    try:
        decoded = base64.b64decode(content_data["content"]).decode("utf-8")
    except (ValueError, UnicodeDecodeError):
        content_cache[path] = None
        return None

    content_cache[path] = decoded
    return decoded


def test_line_exists(line: int, content: str) -> bool:
    """Check if a line number exists in the file content."""
    if not content:
        return False
    line_count = len(re.split(r"\r\n|\r|\n", content))
    return 0 < line <= line_count


def test_diff_hunk_match(line: int, diff_hunk: str, content: str) -> bool:
    """Check if diff hunk context still matches current file content."""
    if not diff_hunk or not content:
        return True

    # Extract code lines from diff hunk
    diff_lines = []
    for dl in diff_hunk.splitlines():
        if dl.startswith(" ") or (dl.startswith("+") and not dl.startswith("++")):
            diff_lines.append(dl[1:] if dl else "")

    if not diff_lines:
        return True

    content_lines = re.split(r"\r\n|\r|\n", content)
    if not content_lines:
        return False

    zero_based = line - 1
    start = max(0, zero_based - 3)
    end = min(len(content_lines) - 1, zero_based + 3)

    if start >= len(content_lines) or end < 0 or start > end:
        return False

    context_lines = content_lines[start : end + 1]

    # Fuzzy match: at least 50% of non-empty diff lines found in context
    match_count = 0
    non_empty = [dl for dl in diff_lines if dl.strip()]
    if not non_empty:
        return True

    for dl in non_empty:
        trimmed = dl.strip()
        for cl in context_lines:
            if cl.strip() == trimmed:
                match_count += 1
                break

    return (match_count / len(non_empty)) >= 0.5


def get_staleness(
    comment: dict[str, Any],
    owner: str,
    repo: str,
    file_tree: list[str],
    content_cache: dict[str, str | None],
    head_sha: str | None,
) -> dict[str, Any]:
    """Determine if a comment is stale."""
    comment_type = comment.get("CommentType", "")
    path = comment.get("Path")

    if comment_type == "Issue" or not path:
        return {"Stale": False, "StaleReason": None}

    if path not in file_tree:
        return {"Stale": True, "StaleReason": "FileDeleted"}

    file_content = get_file_content(owner, repo, path, head_sha, content_cache)
    if file_content is None:
        return {"Stale": False, "StaleReason": None}

    line = comment.get("Line")
    if line and not test_line_exists(line, file_content):
        return {"Stale": True, "StaleReason": "LineOutOfRange"}

    diff_hunk = comment.get("DiffHunk")
    if diff_hunk and line:
        if not test_diff_hunk_match(line, diff_hunk, file_content):
            return {"Stale": True, "StaleReason": "CodeChanged"}

    return {"Stale": False, "StaleReason": None}


# ---------------------------------------------------------------------------
# Core logic
# ---------------------------------------------------------------------------


class _StaleDetectionState(NamedTuple):
    file_tree: list[str]
    content_cache: dict[str, str | None]
    head_sha: str | None


def _initialize_stale_detection(
    owner: str,
    repo: str,
    pr_number: int,
    enabled: bool,
) -> _StaleDetectionState | None:
    """Initialize stale detection caches and warning behavior when enabled."""
    if not enabled:
        return None

    head_sha = get_pr_head_sha(owner, repo, pr_number)
    file_tree = get_pr_file_tree(owner, repo, head_sha)
    if not file_tree:
        print(
            "WARNING: File tree is empty. Stale detection disabled.",
            file=sys.stderr,
        )

    return _StaleDetectionState(
        file_tree=file_tree,
        content_cache={},
        head_sha=head_sha,
    )


def _fetch_paginated_comments(endpoint: str, error_prefix: str) -> list[dict[str, Any]]:
    """Fetch one paginated comment collection with the script's exit contract."""
    try:
        comments: list[dict[str, Any]] = gh_api_paginated(endpoint)
    except SystemExit:
        raise
    except Exception as exc:
        error_and_exit(f"{error_prefix}: {exc}", 3)
    return comments


def _stale_info_for_review_comment(
    comment: dict[str, Any],
    line: int | None,
    diff_hunk: str,
    stale_state: _StaleDetectionState | None,
    owner: str,
    repo: str,
) -> dict[str, Any]:
    """Return stale detection fields for one review comment."""
    if stale_state is None:
        return {"Stale": None, "StaleReason": None}

    return get_staleness(
        {
            "CommentType": "Review",
            "Path": comment.get("path"),
            "Line": line,
            "DiffHunk": diff_hunk,
        },
        owner,
        repo,
        stale_state.file_tree,
        stale_state.content_cache,
        stale_state.head_sha,
    )


def _process_review_comment(
    comment: dict[str, Any],
    user: dict[str, Any],
    login: str,
    include_diff_hunk: bool,
    stale_state: _StaleDetectionState | None,
    owner: str,
    repo: str,
) -> dict[str, Any]:
    """Project one GitHub review comment into the output shape."""
    line = comment.get("line") or comment.get("original_line")
    diff_hunk = comment.get("diff_hunk", "")
    stale_info = _stale_info_for_review_comment(
        comment,
        line,
        diff_hunk,
        stale_state,
        owner,
        repo,
    )

    return {
        "Id": comment.get("id"),
        "CommentType": "Review",
        "Author": login,
        "AuthorType": user.get("type", ""),
        "Path": comment.get("path"),
        "Line": line,
        "Side": comment.get("side"),
        "Body": comment.get("body", ""),
        "Domain": classify_domain(comment.get("body", "")),
        "CreatedAt": comment.get("created_at"),
        "UpdatedAt": comment.get("updated_at"),
        "InReplyToId": comment.get("in_reply_to_id"),
        "IsReply": comment.get("in_reply_to_id") is not None,
        "DiffHunk": diff_hunk if include_diff_hunk else None,
        "HtmlUrl": comment.get("html_url"),
        "CommitId": comment.get("commit_id"),
        "Stale": stale_info["Stale"],
        "StaleReason": stale_info["StaleReason"],
        "EyesCount": comment.get("reactions", {}).get("eyes", 0) or 0,
    }


def _process_review_comments(
    review_comments: list[dict[str, Any]],
    author: str,
    include_diff_hunk: bool,
    stale_state: _StaleDetectionState | None,
    owner: str,
    repo: str,
) -> list[dict[str, Any]]:
    """Filter and project review comments in API order."""
    processed: list[dict[str, Any]] = []
    for comment in review_comments:
        user = _comment_user(comment)
        login = user.get("login", "")
        if author and login != author:
            continue
        processed.append(
            _process_review_comment(
                comment,
                user,
                login,
                include_diff_hunk,
                stale_state,
                owner,
                repo,
            ),
        )
    return processed


def _process_issue_comment(
    comment: dict[str, Any],
    user: dict[str, Any],
    login: str,
    detect_stale: bool,
) -> dict[str, Any]:
    """Project one GitHub issue comment into the output shape."""
    return {
        "Id": comment.get("id"),
        "CommentType": "Issue",
        "Author": login,
        "AuthorType": user.get("type", ""),
        "Path": None,
        "Line": None,
        "Side": None,
        "Body": comment.get("body", ""),
        "Domain": classify_domain(comment.get("body", "")),
        "CreatedAt": comment.get("created_at"),
        "UpdatedAt": comment.get("updated_at"),
        "InReplyToId": None,
        "IsReply": False,
        "DiffHunk": None,
        "HtmlUrl": comment.get("html_url"),
        "CommitId": None,
        "Stale": False if detect_stale else None,
        "StaleReason": None,
        "EyesCount": comment.get("reactions", {}).get("eyes", 0) or 0,
    }


def _process_issue_comments(
    issue_comments: list[dict[str, Any]],
    author: str,
    detect_stale: bool,
) -> list[dict[str, Any]]:
    """Filter and project issue comments in API order."""
    processed: list[dict[str, Any]] = []
    for comment in issue_comments:
        user = _comment_user(comment)
        login = user.get("login", "")
        if author and login != author:
            continue
        processed.append(_process_issue_comment(comment, user, login, detect_stale))
    return processed


def _apply_stale_filters(
    all_comments: list[dict[str, Any]],
    detect_stale: bool,
    exclude_stale: bool,
    only_stale: bool,
) -> list[dict[str, Any]]:
    """Apply the mutually exclusive stale filters in their established order."""
    if not detect_stale:
        return all_comments
    if exclude_stale:
        return [c for c in all_comments if not c.get("Stale")]
    if only_stale:
        return [c for c in all_comments if c.get("Stale") is True]
    return all_comments


def _unresolved_root_comment_ids(owner: str, repo: str, pr_number: int) -> set[int]:
    """Return database ids for the first comment in each unresolved thread."""
    unresolved_threads = get_unresolved_review_threads(owner, repo, pr_number)
    unresolved_ids: set[int] = set()
    for thread in unresolved_threads:
        nodes = thread.get("comments", {}).get("nodes", [])
        if nodes and nodes[0] and nodes[0].get("databaseId"):
            unresolved_ids.add(nodes[0]["databaseId"])
    return unresolved_ids


def _filter_unaddressed_comments(
    all_comments: list[dict[str, Any]],
    owner: str,
    repo: str,
    pr_number: int,
    bot_only: bool,
) -> list[dict[str, Any]]:
    """Filter comments that are unacknowledged or unresolved."""
    unresolved_ids = _unresolved_root_comment_ids(owner, repo, pr_number)

    filtered: list[dict[str, Any]] = []
    for comment in all_comments:
        if bot_only and comment.get("AuthorType") != "Bot":
            continue
        is_unacknowledged = comment.get("EyesCount", 0) == 0
        is_unresolved = comment.get("Id") in unresolved_ids
        if is_unacknowledged or is_unresolved:
            lifecycle = "NEW" if comment.get("EyesCount", 0) == 0 else "ACKNOWLEDGED"
            comment["LifecycleState"] = lifecycle
            filtered.append(comment)
    return filtered


def _calculate_domain_counts(all_comments: list[dict[str, Any]]) -> dict[str, int]:
    """Calculate fixed-key lowercase domain counts."""
    domain_counter: Counter[str] = Counter()
    for comment in all_comments:
        domain_counter[comment.get("Domain", "general")] += 1
    return {
        "security": domain_counter.get("security", 0),
        "bug": domain_counter.get("bug", 0),
        "style": domain_counter.get("style", 0),
        "summary": domain_counter.get("summary", 0),
        "general": domain_counter.get("general", 0),
    }


def _build_author_summary(all_comments: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Build the insertion-ordered author summary."""
    author_counter: Counter[str] = Counter()
    for comment in all_comments:
        if comment.get("Author"):
            author_counter[comment["Author"]] += 1
    return [{"Author": author, "Count": count} for author, count in author_counter.items()]


def _reviewer_priority_output(
    all_comments: list[dict[str, Any]],
    group_by_domain: bool,
    domain_counts: dict[str, int],
    stale_count: int,
    pr_number: int,
) -> dict[str, Any]:
    """Build reviewer-priority grouped output and print its console summary."""
    reviewer_grouped = _group_comments_by_reviewer_priority(all_comments, group_by_domain)
    reviewer_counts: dict[str, int] = {}
    for tier in _REVIEWER_TIERS:
        value = reviewer_grouped[tier]
        reviewer_counts[tier] = (
            sum(len(v) for v in value.values()) if group_by_domain else len(value)
        )

    reviewer_grouped["TotalComments"] = len(all_comments)
    reviewer_grouped["ReviewerPriorityCounts"] = reviewer_counts
    if group_by_domain:
        reviewer_grouped["DomainCounts"] = {k.capitalize(): v for k, v in domain_counts.items()}
    reviewer_grouped["StaleCount"] = stale_count

    tiers_summary = ", ".join(f"{t}({reviewer_counts[t]})" for t in _REVIEWER_TIERS)
    print(
        f"PR #{pr_number}: Grouped by reviewer priority: {tiers_summary}",
        file=sys.stderr,
    )
    return reviewer_grouped


def _domain_group_output(
    all_comments: list[dict[str, Any]],
    domain_counts: dict[str, int],
    stale_count: int,
    pr_number: int,
) -> dict[str, Any]:
    """Build domain grouped output and print its console summary."""
    grouped: dict[str, Any] = {
        "Security": [],
        "Bug": [],
        "Style": [],
        "Summary": [],
        "General": [],
    }
    for comment in all_comments:
        domain = comment.get("Domain", "general")
        cap = domain.capitalize()
        if cap in grouped:
            grouped[cap].append(comment)

    cap_domain_counts = {k.capitalize(): v for k, v in domain_counts.items()}

    grouped["TotalComments"] = len(all_comments)
    grouped["DomainCounts"] = cap_domain_counts
    grouped["StaleCount"] = stale_count

    domains = ("Security", "Bug", "Style", "Summary", "General")
    parts = [f"{d}({cap_domain_counts.get(d, 0)})" for d in domains]
    print(
        f"PR #{pr_number}: Grouped by domain: {', '.join(parts)}",
        file=sys.stderr,
    )

    return grouped


def _standard_output(
    all_comments: list[dict[str, Any]],
    pr_number: int,
    owner: str,
    repo: str,
    review_count: int,
    issue_count: int,
    stale_count: int,
    domain_counts: dict[str, int],
    author_summary: list[dict[str, Any]],
    include_issue_comments: bool,
    detect_stale: bool,
) -> dict[str, Any]:
    """Build standard output and print its console summary."""
    top_level_count = sum(1 for c in all_comments if not c.get("IsReply"))
    reply_count = sum(1 for c in all_comments if c.get("IsReply"))

    output = {
        "Success": True,
        "PullRequest": pr_number,
        "Owner": owner,
        "Repo": repo,
        "TotalComments": len(all_comments),
        "ReviewCommentCount": review_count,
        "IssueCommentCount": issue_count,
        "TopLevelCount": top_level_count,
        "ReplyCount": reply_count,
        "StaleCount": stale_count,
        "DomainCounts": domain_counts,
        "AuthorSummary": author_summary,
        "Comments": all_comments,
    }

    review_text = "review comment" if review_count == 1 else "review comments"
    summary = f"PR #{pr_number}: {review_count} {review_text}"
    if include_issue_comments:
        issue_text = "issue comment" if issue_count == 1 else "issue comments"
        summary += f" + {issue_count} {issue_text}"
    if detect_stale and stale_count > 0:
        stale_text = "stale comment" if stale_count == 1 else "stale comments"
        summary += f" ({stale_count} {stale_text})"

    domain_parts = []
    for domain in ("security", "bug", "style", "summary", "general"):
        count = domain_counts.get(domain, 0)
        if count > 0:
            domain_parts.append(f"{domain.capitalize()}({count})")
    if domain_parts:
        summary += f" | Domains: {', '.join(domain_parts)}"

    print(summary, file=sys.stderr)

    return output


def get_pr_review_comments(
    owner: str,
    repo: str,
    pr_number: int,
    author: str = "",
    include_diff_hunk: bool = False,
    include_issue_comments: bool = False,
    detect_stale: bool = False,
    exclude_stale: bool = False,
    only_stale: bool = False,
    group_by_domain: bool = False,
    group_by_reviewer_priority: bool = False,
    only_unaddressed: bool = False,
    bot_only: bool = False,
) -> dict[str, Any]:
    """Get all comments for a PR with optional filtering and classification."""
    stale_state = _initialize_stale_detection(owner, repo, pr_number, detect_stale)

    review_comments = _fetch_paginated_comments(
        f"repos/{owner}/{repo}/pulls/{pr_number}/comments",
        f"Failed to fetch PR review comments for PR #{pr_number}",
    )
    processed_review = _process_review_comments(
        review_comments,
        author,
        include_diff_hunk,
        stale_state,
        owner,
        repo,
    )

    processed_issue: list[dict[str, Any]] = []
    if include_issue_comments:
        issue_comments = _fetch_paginated_comments(
            f"repos/{owner}/{repo}/issues/{pr_number}/comments",
            f"Failed to fetch issue comments for PR #{pr_number}",
        )
        processed_issue = _process_issue_comments(issue_comments, author, detect_stale)

    all_comments = processed_review + processed_issue
    all_comments = _apply_stale_filters(
        all_comments,
        detect_stale,
        exclude_stale,
        only_stale,
    )

    if only_unaddressed:
        all_comments = _filter_unaddressed_comments(
            all_comments,
            owner,
            repo,
            pr_number,
            bot_only,
        )

    all_comments.sort(key=lambda c: c.get("CreatedAt") or "")

    stale_count = sum(1 for c in all_comments if c.get("Stale") is True) if detect_stale else 0
    review_count = sum(1 for c in all_comments if c.get("CommentType") == "Review")
    issue_count = sum(1 for c in all_comments if c.get("CommentType") == "Issue")
    domain_counts = _calculate_domain_counts(all_comments)
    author_summary = _build_author_summary(all_comments)

    # Reviewer priority composes with domain: reviewer priority is the outer key,
    # domain the inner tiebreaker.
    if group_by_reviewer_priority:
        return _reviewer_priority_output(
            all_comments,
            group_by_domain,
            domain_counts,
            stale_count,
            pr_number,
        )

    if group_by_domain:
        return _domain_group_output(
            all_comments,
            domain_counts,
            stale_count,
            pr_number,
        )

    return _standard_output(
        all_comments,
        pr_number,
        owner,
        repo,
        review_count,
        issue_count,
        stale_count,
        domain_counts,
        author_summary,
        include_issue_comments=include_issue_comments,
        detect_stale=detect_stale,
    )


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


_HELP_EPILOG = """\
examples:
  %(prog)s --pull-request 123
  %(prog)s --pull-request 123 --author octocat --include-diff-hunk

exit codes:
  0  success
  1  invalid parameters
  2  config or usage error
  3  external error (API failure, or PR not found)
  4  auth error
"""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Get all comments for a GitHub PR with domain classification.",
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
        "--author",
        default="",
        help="Filter by author login name",
    )
    parser.add_argument(
        "--include-diff-hunk",
        action="store_true",
        help="Include diff context for each review comment",
    )
    parser.add_argument(
        "--include-issue-comments",
        action="store_true",
        help="Also fetch issue comments (top-level PR comments)",
    )
    parser.add_argument(
        "--detect-stale",
        action="store_true",
        help="Analyze comments for staleness (deleted files, changed code)",
    )
    parser.add_argument(
        "--exclude-stale",
        action="store_true",
        help="Filter out stale comments (requires --detect-stale)",
    )
    parser.add_argument(
        "--only-stale",
        action="store_true",
        help="Return only stale comments (requires --detect-stale)",
    )
    parser.add_argument(
        "--group-by-domain",
        action="store_true",
        help="Group comments by domain instead of flat array",
    )
    parser.add_argument(
        "--group-by-reviewer-priority",
        action="store_true",
        help=(
            "Group comments by reviewer priority (P0 cursor[bot], P1 human, "
            "P2 CodeRabbit/Copilot, then Unknown); composes with "
            "--group-by-domain as the inner tiebreaker"
        ),
    )
    parser.add_argument(
        "--only-unaddressed",
        action="store_true",
        help="Filter to comments needing attention",
    )
    parser.add_argument(
        "--bot-only",
        action="store_true",
        help="With --only-unaddressed, filter to bot comments only",
    )
    parser.add_argument(
        "--output-format",
        choices=("json", "human", "auto"),
        default="auto",
        help="Output format for parity with sibling scripts (#3092). "
        "json and auto emit the classified JSON; human emits a one-line count.",
    )
    return parser


def _flag_conflict(args: argparse.Namespace) -> str | None:
    """Find a flag pair that cannot run together.

    Returns:
        The message for the first such pair, or None.
    """
    message = None
    if args.exclude_stale and not args.detect_stale:
        message = "--exclude-stale requires --detect-stale"
    elif args.only_stale and not args.detect_stale:
        message = "--only-stale requires --detect-stale"
    elif args.exclude_stale and args.only_stale:
        message = "--exclude-stale and --only-stale are mutually exclusive"
    elif args.bot_only and not args.only_unaddressed:
        message = "--bot-only requires --only-unaddressed"
    return message


# The exit codes `error_and_exit` uses here, per ADR-035.
_ERROR_TYPE_BY_EXIT_CODE = {1: "InvalidParams", 3: "ApiError", 4: "AuthError"}


def _emit_error(args: argparse.Namespace, message: str, exit_code: int) -> None:
    """Print the error envelope on stdout. Human output keeps stderr only."""
    if args.output_format == "human":
        return
    write_skill_error(
        message,
        exit_code,
        error_type=_ERROR_TYPE_BY_EXIT_CODE.get(exit_code, "General"),
        output_format="json",
        script_name=_SCRIPT_NAME,
        extra={"pull_request": args.pull_request},
    )


def _fetch(args: argparse.Namespace) -> dict:
    """Resolve the repository and read the comments the flags select.

    Returns:
        The document that ``get_pr_review_comments`` builds.
    """
    assert_gh_authenticated()

    resolved = resolve_repo_params(args.owner, args.repo)
    owner = resolved.owner
    repo = resolved.repo

    return get_pr_review_comments(
        owner,
        repo,
        args.pull_request,
        author=args.author,
        include_diff_hunk=args.include_diff_hunk,
        include_issue_comments=args.include_issue_comments,
        detect_stale=args.detect_stale,
        exclude_stale=args.exclude_stale,
        only_stale=args.only_stale,
        group_by_domain=args.group_by_domain,
        group_by_reviewer_priority=args.group_by_reviewer_priority,
        only_unaddressed=args.only_unaddressed,
        bot_only=args.bot_only,
    )


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    problem = _flag_conflict(args)
    if problem:
        print(problem, file=sys.stderr)
        _emit_error(args, problem, 1)
        return 1

    try:
        result = _fetch(args)
    except SystemExit as exc:
        code = exc.code if isinstance(exc.code, int) else 1
        _emit_error(
            args,
            f"Could not read the comments of PR #{args.pull_request}. The cause is on stderr.",
            code,
        )
        raise
    except subprocess.TimeoutExpired as exc:
        message = f"A gh call for PR #{args.pull_request} passed its {exc.timeout:g} second limit."
        print(message, file=sys.stderr)
        _emit_error(args, message, 3)
        return 3

    if args.output_format == "human":
        if isinstance(result, list):
            count = len(result)
            print(f"PR #{args.pull_request}: {count} comment(s)")
        elif isinstance(result, dict):
            review_count = result.get("ReviewCommentCount", 0)
            issue_count = result.get("IssueCommentCount", 0)
            if issue_count > 0:
                review_text = "review comment" if review_count == 1 else "review comments"
                issue_text = "issue comment" if issue_count == 1 else "issue comments"
                print(
                    f"PR #{args.pull_request}: {review_count} {review_text}"
                    f" + {issue_count} {issue_text}"
                )
            else:
                review_text = "review comment" if review_count == 1 else "review comments"
                print(f"PR #{args.pull_request}: {review_count} {review_text}")
        else:
            print(f"PR #{args.pull_request}: ? comment(s)")
    else:
        write_skill_output(result, output_format="json", script_name=_SCRIPT_NAME)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
