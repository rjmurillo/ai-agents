#!/usr/bin/env python3
"""Get all review threads for a GitHub Pull Request.

Retrieves review threads with their resolution status, comments,
and thread IDs needed for resolve/reply operations.

Complements get_unresolved_review_threads by providing thread-level
context rather than just unresolved threads.

Exit codes follow ADR-035:
    0 - Success
    1 - Invalid parameters / logic error
    2 - Config or usage error
    3 - External error (API failure, or the PR was not found)
    4 - Auth error
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
import warnings
from typing import Any

logger = logging.getLogger(__name__)

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from skill_bootstrap import ensure_plugin_paths

ensure_plugin_paths(__file__, (".claude", "lib"))

from github_core.api import (
    assert_gh_authenticated,
    count_unresolved_threads,
    filter_unresolved_threads,
    gh_graphql,
    resolve_repo_params,
    transform_review_thread,
)
from github_core.not_found import is_pr_not_found
from github_core.output import (
    add_output_format_arg,
    get_output_format,
    write_skill_error,
    write_skill_output,
)

# Page size for the reviewThreads connection. GitHub GraphQL caps connection
# pages at 100; the query below asks for `first: 100` and iterates until
# pageInfo.hasNextPage is false. Hardcoded in the query string (GraphQL
# does not support arithmetic on constants); kept as a comment so a future
# editor can see the intended ceiling. Earlier in this codebase, a single-
# page first:100 query silently truncated PRs whose thread count crossed
# the page boundary; the loop closes that cliff.

# Safety bound: a PR with more than 5000 review threads is almost certainly
# either a runaway state or a query targeting the wrong PR. We exit the loop
# rather than spin forever. When the loop exits by cap, we emit a
# warnings.warn and surface a `pagination_truncated: true` field in the JSON
# output so a caller cannot mistake "5000 threads" for "complete result".
# The PR #1887 retrospective records that a silent first:100 truncation hid
# 6+ unresolved threads; a silent at-cap truncation would reproduce the same
# false-zero failure class.
_MAX_THREAD_PAGES = 50

_THREADS_QUERY = """\
query($owner: String!, $repo: String!, $prNumber: Int!, $commentsLimit: Int!, $cursor: String) {
    repository(owner: $owner, name: $repo) {
        pullRequest(number: $prNumber) {
            reviewThreads(first: 100, after: $cursor) {
                totalCount
                pageInfo {
                    hasNextPage
                    endCursor
                }
                nodes {
                    id
                    isResolved
                    isOutdated
                    path
                    line
                    startLine
                    diffSide
                    comments(first: $commentsLimit) {
                        totalCount
                        nodes {
                            id
                            databaseId
                            body
                            author { login }
                            createdAt
                            updatedAt
                        }
                    }
                }
            }
        }
    }
}"""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Get all review threads for a GitHub PR.",
    )
    parser.add_argument("--owner", default="", help="Repository owner")
    parser.add_argument("--repo", default="", help="Repository name")
    parser.add_argument(
        "--pull-request",
        type=int,
        required=True,
        help="Pull request number",
    )
    parser.add_argument(
        "--unresolved-only",
        action="store_true",
        help="List only unresolved threads; the counts still cover every thread",
    )
    parser.add_argument(
        "--include-comments",
        action="store_true",
        help="Include all comments in each thread (not just first)",
    )
    add_output_format_arg(parser)
    return parser


def _run_threads_query(
    owner: str,
    repo: str,
    pr: int,
    comments_limit: int,
    cursor: str | None = None,
) -> dict:
    """Execute the parameterized GraphQL query for one page of review threads.

    The `cursor` argument is the GraphQL cursor returned by the previous page's
    `pageInfo.endCursor`. On the first call it is None; the query treats a None
    `$cursor` as "from the start". Callers iterate via `_collect_all_threads`.
    """
    variables = {
        "owner": owner,
        "repo": repo,
        "prNumber": pr,
        "commentsLimit": comments_limit,
    }
    if cursor is not None:
        variables["cursor"] = cursor
    return gh_graphql(_THREADS_QUERY, variables)


def _extract_review_threads(
    data: dict[str, Any],
    owner: str,
    repo: str,
    pr: int,
    pages_seen: int,
    failure_reason: list[str] | None = None,
) -> dict | None:
    """Pull the reviewThreads dict from a GraphQL response, defensively.

    Returns the reviewThreads object on success, ``None`` when any of the
    intermediate fields is missing. Each missing-field branch logs a
    distinct ``op=review_threads_failed reason=...`` line so an operator
    grepping the failure surface can distinguish the failure mode without
    reading source. When ``failure_reason`` is given, the same reason string
    is appended to it so the caller can tell a missing PR from a malformed
    response without parsing logs.
    """
    repository = data.get("repository") or {}
    pull_request_obj = repository.get("pullRequest")
    if pull_request_obj is None:
        if failure_reason is not None:
            failure_reason.append("pr_not_found")
        logger.warning(
            "op=review_threads_failed pr=%d owner=%s repo=%s page=%d reason=pr_not_found",
            pr,
            owner,
            repo,
            pages_seen,
        )
        return None
    review_threads = pull_request_obj.get("reviewThreads")
    if review_threads is None:
        if failure_reason is not None:
            failure_reason.append("field_missing")
        logger.warning(
            "op=review_threads_failed pr=%d owner=%s repo=%s page=%d reason=field_missing",
            pr,
            owner,
            repo,
            pages_seen,
        )
        return None
    if review_threads.get("nodes") is None:
        if failure_reason is not None:
            failure_reason.append("nodes_missing")
        logger.warning(
            "op=review_threads_failed pr=%d owner=%s repo=%s page=%d reason=nodes_missing",
            pr,
            owner,
            repo,
            pages_seen,
        )
        return None
    return review_threads


def _log_pagination_progress(
    pr: int,
    pages_seen: int,
    cursor_in: str | None,
    page_info: dict[str, Any],
    page_nodes: list[Any],
    aggregated_count: int,
) -> None:
    """Emit the per-page DEBUG line. Full cursor is logged so adjacent
    pages with shared 8-char prefixes can be distinguished by an operator
    inspecting DEBUG output.
    """
    logger.debug(
        "op=review_threads_page pr=%d page=%d cursor_in=%s end_cursor=%s "
        "nodes=%d cumulative=%d has_next=%s",
        pr,
        pages_seen,
        cursor_in if cursor_in else "<start>",
        page_info.get("endCursor"),
        len(page_nodes),
        aggregated_count,
        bool(page_info.get("hasNextPage")),
    )


def _collect_all_threads(
    owner: str,
    repo: str,
    pr: int,
    comments_limit: int,
    failure_reason: list[str] | None = None,
) -> tuple[list[dict] | None, int, bool]:
    """Page through all reviewThreads for a PR.

    Returns a tuple ``(nodes, total_count, truncated)``.

    Return contract:
    - ``nodes is None`` means the PR was not found, or its reviewThreads
      connection was missing from the GraphQL response. Distinguish via
      the ``op=review_threads_failed reason=...`` log line.
    - ``nodes == []`` means the PR exists and has zero review threads.
    - ``truncated is True`` means the loop exited at ``_MAX_THREAD_PAGES``
      (5000-thread ceiling) while ``hasNextPage`` was still true; triggers
      ``warnings.warn``.

    ``failure_reason``, when given, receives ``pr_not_found``, ``field_missing``,
    or ``nodes_missing`` on a first-page ``None`` return.

    Raises RuntimeError on transport failures, propagated from gh_graphql.
    """
    aggregated: list[dict] = []
    total_count = 0
    cursor: str | None = None
    pages_seen = 0

    while pages_seen < _MAX_THREAD_PAGES:
        pages_seen += 1
        data = _run_threads_query(owner, repo, pr, comments_limit, cursor)
        review_threads = _extract_review_threads(data, owner, repo, pr, pages_seen, failure_reason)
        if review_threads is None:
            if pages_seen == 1:
                return None, 0, False
            warnings.warn(
                f"Mid-pagination structural failure for PR #{pr} "
                f"on page {pages_seen}; result truncated at "
                f"{len(aggregated)} threads. Reason: structural_failure.",
                stacklevel=2,
            )
            return aggregated, total_count, True

        page_nodes = review_threads.get("nodes", [])
        aggregated.extend(page_nodes)
        total_count = review_threads.get("totalCount", total_count)

        page_info = review_threads.get("pageInfo") or {}
        _log_pagination_progress(
            pr,
            pages_seen,
            cursor,
            page_info,
            page_nodes,
            len(aggregated),
        )

        if not page_info.get("hasNextPage"):
            break
        cursor = page_info.get("endCursor")
        if not cursor:
            # hasNextPage was true but endCursor is empty/null. Cannot
            # advance, so surface as truncation rather than a clean exit,
            # since callers would otherwise see a "complete"-looking
            # result that silently dropped pages 2+. Returns the same
            # truncated=True signal as the cap-hit path below.
            warnings.warn(
                f"hasNextPage=true but endCursor empty for PR #{pr} "
                f"on page {pages_seen}; result truncated at "
                f"{len(aggregated)} threads. Reason: cursor_missing.",
                stacklevel=2,
            )
            logger.warning(
                "op=review_threads_failed pr=%d page=%d aggregated=%d reason=cursor_missing",
                pr,
                pages_seen,
                len(aggregated),
            )
            return aggregated, total_count, True
    else:
        # while-else fires when pages_seen reaches the cap without a break.
        # The last-seen page reported hasNextPage=true; surface it.
        warnings.warn(
            f"Hit _MAX_THREAD_PAGES={_MAX_THREAD_PAGES} for PR #{pr}; "
            f"result truncated at {len(aggregated)} threads "
            f"(reported total_count={total_count}). "
            f"Re-run with a higher cap or paginate caller-side.",
            stacklevel=2,
        )
        return aggregated, total_count, True

    return aggregated, total_count, False


def _transform_thread(thread: dict, include_comments: bool) -> dict:
    """Transform a raw GraphQL thread node into the canonical flat shape.

    Thin wrapper over ``github_core.api.transform_review_thread`` (DRY). The
    shape lives in one place so this script and ``get_unresolved_review_threads.py``
    cannot drift. Kept as a named function because the test suite imports it
    directly.
    """
    return transform_review_thread(thread, include_comments)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    fmt = get_output_format(args.output_format)

    assert_gh_authenticated()
    resolved = resolve_repo_params(args.owner, args.repo)
    owner, repo = resolved.owner, resolved.repo
    pr = args.pull_request

    comments_limit = 50 if args.include_comments else 1

    failure_reason: list[str] = []
    try:
        threads, _total_count, truncated = _collect_all_threads(
            owner,
            repo,
            pr,
            comments_limit,
            failure_reason,
        )
    except RuntimeError as exc:
        msg = str(exc)
        if is_pr_not_found(msg):
            write_skill_error(
                f"PR #{pr} not found in {owner}/{repo}",
                3,
                error_type="NotFound",
                output_format=fmt,
                script_name="get_pr_review_threads.py",
            )
            return 3
        write_skill_error(
            f"Failed to query review threads: {msg}",
            3,
            error_type="ApiError",
            output_format=fmt,
            script_name="get_pr_review_threads.py",
        )
        return 3

    if threads is None:
        if failure_reason and failure_reason[0] == "pr_not_found":
            message, error_type = f"PR #{pr} not found in {owner}/{repo}", "NotFound"
        else:
            message = f"PR #{pr} review threads missing from the GraphQL response"
            error_type = "ApiError"
        write_skill_error(
            message,
            3,
            error_type=error_type,
            output_format=fmt,
            script_name="get_pr_review_threads.py",
        )
        return 3

    # Count before filtering: --unresolved-only narrows the Threads list, not
    # the counts, so a fully resolved PR does not read as never reviewed.
    total = len(threads)
    unresolved = count_unresolved_threads(threads)

    listed = filter_unresolved_threads(threads) if args.unresolved_only else threads
    transformed = [_transform_thread(t, args.include_comments) for t in listed]

    data = {
        "PullRequest": pr,
        "Owner": owner,
        "Repo": repo,
        "TotalThreads": total,
        "ResolvedCount": total - unresolved,
        "UnresolvedCount": unresolved,
        "PaginationTruncated": truncated,
        "Threads": transformed,
    }
    # Truncation is signaled to consumers via two channels:
    # - `Data.PaginationTruncated: bool` field in JSON output (machine-readable)
    # - `warnings.warn` emitted by `_collect_all_threads` (human-readable on
    #   stderr). Python's default warnings filter prints UserWarning to
    #   stderr at most once per call site; CI pipelines reading stderr for
    #   diagnostics see the warning without our adding a second print line.
    # No second `print(WARNING ...)` here: duplicate stderr output would
    # confuse callers parsing for a single signal.

    write_skill_output(
        data,
        output_format=fmt,
        human_summary=(f"PR #{pr}: {total} thread(s), {unresolved} unresolved"),
        status="PASS",
        script_name="get_pr_review_threads.py",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
