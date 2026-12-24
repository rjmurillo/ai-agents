#!/usr/bin/env python3
"""Get the full conversation history of a PR review thread.

Retrieves all comments in a review thread with detailed metadata.
Supports pagination for threads with many comments.

Exit codes follow ADR-035:
    0 - Success
    2 - Config/usage error (invalid parameters)
    3 - External error (API failure, or the thread was not found)
    4 - Auth error
"""

import argparse
import json
import os
import subprocess
import sys
from typing import TextIO

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from skill_bootstrap import ensure_plugin_paths

ensure_plugin_paths(__file__, (".claude", "lib"))

from github_core.api import (
    assert_gh_authenticated,
    error_and_exit,
    resolve_repo_params,
)
from github_core.output import add_output_format_arg, get_output_format

# ---------------------------------------------------------------------------
# GraphQL query
# ---------------------------------------------------------------------------

_THREAD_QUERY = """\
query($threadId: ID!, $first: Int!, $after: String) {
    node(id: $threadId) {
        ... on PullRequestReviewThread {
            id
            isResolved
            isOutdated
            path
            line
            startLine
            diffSide
            comments(first: $first, after: $after) {
                totalCount
                pageInfo {
                    hasNextPage
                    endCursor
                }
                nodes {
                    id
                    databaseId
                    body
                    author { login }
                    createdAt
                    updatedAt
                    isMinimized
                    minimizedReason
                    replyTo { databaseId }
                }
            }
        }
    }
}"""


# ---------------------------------------------------------------------------
# Core logic
# ---------------------------------------------------------------------------


def fetch_thread_comments(thread_id: str) -> tuple[dict, list[dict]]:
    """Fetch all comments for a thread with pagination.

    Returns (thread_info, all_comments).
    """
    all_comments: list[dict] = []
    page_size = 100
    cursor: str | None = None
    thread_info: dict | None = None

    while True:
        # Build gh api graphql command
        gh_args = [
            "gh",
            "api",
            "graphql",
            "-f",
            f"query={_THREAD_QUERY}",
            "-f",
            f"threadId={thread_id}",
            "-F",
            f"first={page_size}",
        ]
        if cursor:
            gh_args.extend(["-f", f"after={cursor}"])

        result = subprocess.run(
            gh_args,
            capture_output=True,
            text=True,
            timeout=30,
        )

        if result.returncode != 0:
            error_text = result.stderr.strip() or result.stdout.strip()
            if "could not resolve to a node" in error_text.lower() or "not found" in error_text:
                error_and_exit(f"Thread {thread_id} not found.", 3)
            error_and_exit(f"Failed to query thread: {error_text}", 3)

        try:
            parsed = json.loads(result.stdout)
        except json.JSONDecodeError:
            error_and_exit(f"Failed to parse GraphQL response: {result.stdout}", 3)

        node = parsed.get("data", {}).get("node")
        if node is None or node.get("id") is None:
            error_and_exit(
                f"Thread {thread_id} not found or is not a review thread.",
                3,
            )

        # Store thread info from first page
        if thread_info is None:
            thread_info = {
                "ThreadId": node["id"],
                "IsResolved": node.get("isResolved", False),
                "IsOutdated": node.get("isOutdated", False),
                "Path": node.get("path"),
                "Line": node.get("line"),
                "StartLine": node.get("startLine"),
                "DiffSide": node.get("diffSide"),
                "TotalComments": node.get("comments", {}).get("totalCount", 0),
            }

        # Add comments from this page
        comments = node.get("comments", {})
        for comment in comments.get("nodes", []):
            all_comments.append(comment)

        page_info = comments.get("pageInfo", {})
        if not page_info.get("hasNextPage"):
            break
        cursor = page_info.get("endCursor")

    return thread_info or {}, all_comments


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


_HELP_EPILOG = """\
examples:
  %(prog)s --thread-id PRRT_kwDOExample
  %(prog)s --thread-id PRRT_kwDOExample --include-minimized

exit codes:
  0  success
  2  config/usage error (invalid parameters)
  3  external error (API failure, or the thread was not found)
  4  auth error
"""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Get the full conversation history of a PR review thread.",
        epilog=_HELP_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--owner", default="", help="Repository owner")
    parser.add_argument("--repo", default="", help="Repository name")
    parser.add_argument(
        "--thread-id",
        required=True,
        help="GraphQL node ID of the review thread (PRRT_... format)",
    )
    parser.add_argument(
        "--include-minimized",
        action="store_true",
        help="Include minimized (hidden) comments in output",
    )
    add_output_format_arg(parser)
    return parser


_Fields = dict[str, str | int | bool | None]


def _print_summary(
    thread_info: _Fields, comments: list[_Fields], *, hidden: int, stream: TextIO
) -> None:
    """Print the thread's state and its first five comments to ``stream``."""
    status = "Resolved" if thread_info.get("IsResolved") else "Unresolved"
    outdated = " (Outdated)" if thread_info.get("IsOutdated") else ""
    lines = [
        f"Thread Conversation: {thread_info.get('ThreadId')}",
        f"  Status: {status}{outdated}",
        f"  Path: {thread_info.get('Path')}",
        f"  Line: {thread_info.get('Line')}",
        f"  Total Comments: {thread_info.get('TotalComments')}",
    ]
    if hidden > 0:
        lines.append(f"  Hidden (minimized): {hidden} (use --include-minimized to show)")
    lines.extend(["", "Conversation:"])
    for c in comments[:5]:
        body = str(c["Body"] or "")
        preview = body[:60] + "..." if len(body) > 60 else body
        preview = preview.replace("\n", " ").replace("\r", "")
        lines.append(f"  [{c['Sequence']}] @{c['Author']}: {preview}")
    if len(comments) > 5:
        lines.append(f"  ... and {len(comments) - 5} more comment(s)")
    print("\n".join(lines), file=stream)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    # Validate thread ID format
    if not args.thread_id or not args.thread_id.strip():
        error_and_exit("ThreadId parameter is required.", 2)
    if not args.thread_id.startswith("PRRT_"):
        error_and_exit("Invalid ThreadId format. Expected PRRT_... format.", 2)

    assert_gh_authenticated()

    # Resolve repo (for consistency, though not used by the thread query)
    resolve_repo_params(args.owner, args.repo)

    thread_info, all_comments = fetch_thread_comments(args.thread_id)

    # Filter minimized comments
    if not args.include_minimized:
        filtered = [c for c in all_comments if not c.get("isMinimized", False)]
    else:
        filtered = list(all_comments)

    # Transform to output format with sequence numbers
    output_comments: list[dict] = []
    for seq, comment in enumerate(filtered, 1):
        output_comments.append(
            {
                "Sequence": seq,
                "Id": comment.get("databaseId"),
                "NodeId": comment.get("id"),
                "Author": comment.get("author", {}).get("login") if comment.get("author") else None,
                "Body": comment.get("body", ""),
                "CreatedAt": comment.get("createdAt"),
                "UpdatedAt": comment.get("updatedAt"),
                "IsMinimized": comment.get("isMinimized", False),
                "MinimizedReason": comment.get("minimizedReason"),
                "ReplyToId": (
                    comment.get("replyTo", {}).get("databaseId") if comment.get("replyTo") else None
                ),
            }
        )

    as_json = get_output_format(args.output_format) == "json"
    if not as_json:
        # A character outside stdout's encoding is replaced, so it cannot change the exit code.
        reconfigure = getattr(sys.stdout, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(errors="replace")
    # The summary is the whole answer in human output, and a side note to the JSON otherwise.
    _print_summary(
        thread_info,
        output_comments,
        hidden=len(all_comments) - len(output_comments),
        stream=sys.stderr if as_json else sys.stdout,
    )
    if not as_json:
        return 0

    # Structured output
    output = {
        "Success": True,
        "ThreadId": thread_info.get("ThreadId"),
        "IsResolved": thread_info.get("IsResolved", False),
        "IsOutdated": thread_info.get("IsOutdated", False),
        "Path": thread_info.get("Path"),
        "Line": thread_info.get("Line"),
        "StartLine": thread_info.get("StartLine"),
        "DiffSide": thread_info.get("DiffSide"),
        "TotalComments": thread_info.get("TotalComments", 0),
        "ReturnedComments": len(output_comments),
        "MinimizedExcluded": (
            len(all_comments) - len(output_comments) if not args.include_minimized else 0
        ),
        "Comments": output_comments,
    }

    print(json.dumps(output, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
