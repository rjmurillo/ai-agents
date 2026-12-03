#!/usr/bin/env python3
# taste-lint: ignore file-size -- pre-existing debt, unlinted before the ADR-119 source classification
"""Add a reply to a GitHub PR review thread using GraphQL.

Posts a reply to a review thread using the thread ID (PRRT_...) rather than
comment ID. Required for proper thread management with branch protection rules.

Optionally resolves after posting, or resolves an existing reply without reposting.

With --dry-run, it reads the thread and previews the selected operation.
It does not post, resolve, or disarm auto-merge.

Exit codes follow ADR-035:
    0 - Success (including a --dry-run preview)
    1 - Pull request identity moved, or the resolve was not confirmed
    2 - Config/usage error (invalid parameters, file not found)
    3 - External error (API failure)
    4 - Auth error
"""

from __future__ import annotations

import argparse
import os
import sys
from typing import Any, cast

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from skill_bootstrap import ensure_plugin_paths

_script_dir = os.path.dirname(__file__)
if _script_dir not in sys.path:
    sys.path.insert(0, _script_dir)
ensure_plugin_paths(__file__, (".claude", "lib"))

from auto_merge_guard import (
    guard_auto_merge_before_final_thread_resolution,
    identity_mismatches,
)
from github_core.api import (
    assert_gh_authenticated,
    error_and_exit,
    gh_graphql,
)
from github_core.output import (
    add_output_format_arg,
    get_output_format,
    write_skill_error,
    write_skill_output,
)
from github_core.validation import resolved_body_error

_REPLY_MUTATION = """\
mutation($threadId: ID!, $body: String!) {
    addPullRequestReviewThreadReply(input: {pullRequestReviewThreadId: $threadId, body: $body}) {
        comment {
            id
            databaseId
            url
            createdAt
            author {
                login
            }
        }
    }
}"""

_RESOLVE_MUTATION = """\
mutation($threadId: ID!) {
    resolveReviewThread(input: {threadId: $threadId}) {
        thread {
            id
            isResolved
        }
    }
}"""

_THREAD_QUERY = """\
query($threadId: ID!) {
    node(id: $threadId) {
        ... on PullRequestReviewThread {
            id
            isResolved
            comments(last: 1) {
                nodes { id updatedAt }
            }
            pullRequest {
                number
                state
                headRefOid
                baseRefName
                baseRefOid
                autoMergeRequest { enabledAt }
            }
        }
    }
}"""


_HELP_EPILOG = """\
examples:
  %(prog)s --thread-id PRRT_kwDOQoWRls5m3L76 --pull-request 123 --body "Fixed in abc1234"
  %(prog)s --thread-id PRRT_kwDOQoWRls5m3L76 --pull-request 123 --body-file reply.md --resolve --expected-head-sha 0123456789abcdef
  %(prog)s --thread-id PRRT_kwDOQoWRls5m3L76 --pull-request 123 --body "Fixed in abc1234" --dry-run

--dry-run reads the thread, runs the same pull request and identity guards as a
real run, and posts nothing. The result carries dryRun true and action
would_post (or would_skip where a real run skips the thread). With --resolve it
also reports resolve_action would_resolve. With --resolve-existing-reply it
reports would_resolve or SKIP, without posting. Dry runs never call the
auto-merge guard, which can change the pull request.

exit codes:
  0  success (replied, previewed with --dry-run, or skipped)
  1  the pull request identity moved, or the resolve was not confirmed
  2  config/usage error (invalid parameters, file not found)
  3  external error (API failure)
  4  auth error
"""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Add a reply to a PR review thread via GraphQL.",
        epilog=_HELP_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--thread-id",
        required=True,
        help="GraphQL thread ID (e.g., PRRT_kwDOQoWRls5m3L76)",
    )
    parser.add_argument(
        "--resolve",
        action="store_true",
        help="Resolve the thread after posting the reply",
    )
    parser.add_argument(
        "--pull-request",
        type=int,
        help="Expected PR number. Threads from another PR are skipped.",
    )
    parser.add_argument(
        "--expected-head-sha",
        default="",
        help="Head SHA the readiness cycle captured. A moved head stops all mutation.",
    )
    parser.add_argument(
        "--expected-base-ref",
        default="",
        help="Base ref the readiness cycle captured. A retargeted PR stops all mutation.",
    )
    parser.add_argument(
        "--expected-base-sha",
        default="",
        help="Base SHA the readiness cycle captured. A moved base stops all mutation.",
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Read the thread, apply the guards, and report the reply and resolve; mutate nothing",
    )

    body_group = parser.add_mutually_exclusive_group(required=True)
    body_group.add_argument("--body", help="Reply text (inline)")
    body_group.add_argument("--body-file", help="Path to file containing reply")
    body_group.add_argument(
        "--resolve-existing-reply",
        nargs=2,
        metavar=("COMMENT_NODE_ID", "UPDATED_AT"),
        help="Resolve without posting, only if the verified reply is still latest and unchanged",
    )
    add_output_format_arg(parser)
    return parser


def _resolve_body(args: argparse.Namespace) -> str:
    if args.body_file:
        from github_core.validation import assert_valid_body_file, read_body_file_text

        assert_valid_body_file(args.body_file)
        try:
            # The strict shared reader (issue #6919), keeping the git-dir reply flow.
            return read_body_file_text(args.body_file, allow_git_dir=True)
        except (OSError, ValueError) as exc:
            error_and_exit(f"Failed to read body file {args.body_file}: {exc}", 2)
    return str(args.body)


def query_thread_state(thread_id: str) -> dict[str, Any] | None:
    data = gh_graphql(_THREAD_QUERY, {"threadId": thread_id})
    node = data.get("node")
    return node if isinstance(node, dict) else None


def _expected_identity(args: argparse.Namespace) -> dict[str, str] | None:
    identity = {
        "head_sha": args.expected_head_sha,
        "base_ref": args.expected_base_ref,
        "base_sha": args.expected_base_sha,
    }
    return identity if any(identity.values()) else None


def _expected_reply_decision(
    thread: dict,
    thread_id: str,
    pull_request: dict | None,
    expected_reply: list[str],
    *,
    require_unarmed: bool,
) -> tuple[str, str]:
    is_resolved = thread.get("isResolved")
    if thread.get("id") != thread_id or is_resolved is None or is_resolved:
        return "SKIP", "thread_state_unavailable"
    if not isinstance(pull_request, dict) or pull_request.get("state") != "OPEN":
        return "SKIP", "pull_request_not_open"
    if require_unarmed and (
        "autoMergeRequest" not in pull_request or pull_request["autoMergeRequest"] is not None
    ):
        return "SKIP", "auto_merge_armed_or_unavailable"
    comments = thread.get("comments")
    reply_id, updated_at = expected_reply
    if not isinstance(comments, dict) or comments.get("nodes") != [
        {"id": reply_id, "updatedAt": updated_at}
    ]:
        return "SKIP", "latest_reply_changed_or_unavailable"
    return "ACT", "thread_unresolved"


def _thread_decision(
    thread_id: str,
    expected_pull_request: int | None,
    expected_identity: dict[str, str] | None = None,
    expected_reply: list[str] | None = None,
    *,
    require_unarmed: bool = False,
) -> tuple[str, str]:
    thread = query_thread_state(thread_id)
    if thread is None:
        return "SKIP", "not_found"
    pull_request = thread.get("pullRequest")
    actual_pull_request = pull_request.get("number") if isinstance(pull_request, dict) else None
    if expected_pull_request is not None and actual_pull_request != expected_pull_request:
        return "SKIP", "wrong_pull_request"
    if thread.get("isResolved"):
        return "SKIP", "thread_resolved"
    mismatches = identity_mismatches(
        pull_request if isinstance(pull_request, dict) else {},
        expected_identity,
    )
    if mismatches:
        return "STALE", f"pull_request_identity_changed: {', '.join(mismatches)}"
    if expected_reply is not None:
        return _expected_reply_decision(
            thread,
            thread_id,
            pull_request,
            expected_reply,
            require_unarmed=require_unarmed,
        )
    return "ACT", "thread_unresolved"


def _guard_auto_merge_before_resolution(
    args: argparse.Namespace,
    comment: dict[str, Any] | None,
    fmt: str,
    expected_identity: dict[str, str] | None,
) -> dict[str, Any]:
    """Disarm auto-merge before the resolve, then read the state once more.

    Auto-merge armed after the guard's read would merge the PR when the final
    thread resolves, so a PR left unarmed is read again and guarded again.
    """
    guard = guard_auto_merge_before_final_thread_resolution
    try:
        result = guard(args.thread_id, expected_identity)
        unarmed = (
            result.get("action") == "DISABLED" or result.get("reason") == "auto_merge_not_armed"
        )
        if unarmed and _auto_merge_armed_now(args.thread_id):
            result = {**guard(args.thread_id, expected_identity), "armed_after_first_guard": True}
        return result
    except RuntimeError as exc:
        _resolve_reply_error(
            f"Auto-merge guard failed; thread left unresolved: {exc}",
            3,
            "ApiError",
            "auto_merge_guard_failed",
            args,
            comment,
            fmt,
        )
        raise SystemExit(3) from exc


def _auto_merge_armed_now(thread_id: str) -> bool:
    """True when the thread's pull request has an auto-merge request; raises when unreadable."""
    pull_request = (query_thread_state(thread_id) or {}).get("pullRequest")
    if not isinstance(pull_request, dict):
        raise RuntimeError(f"cannot re-read the pull request of thread {thread_id}")
    return pull_request.get("autoMergeRequest") is not None


def _resolve_thread_after_reply(thread_id: str) -> bool:
    resolve_data = gh_graphql(_RESOLVE_MUTATION, {"threadId": thread_id})
    return bool(
        resolve_data.get("resolveReviewThread", {}).get("thread", {}).get("isResolved", False)
    )


def _reply_posted_state(args: argparse.Namespace, comment: dict[str, Any]) -> dict[str, object]:
    """Fields a caller needs after the reply posted but a later step failed.

    A caller that sees reply_posted true must not post the reply again.
    """
    return {
        "reply_posted": True,
        "thread_resolved": False,
        "thread_id": args.thread_id,
        "comment_id": comment.get("databaseId"),
        "comment_node_id": comment.get("id"),
        "html_url": comment.get("url"),
    }


def _stale_identity_error(
    reason: str,
    args: argparse.Namespace,
    fmt: str,
    *,
    comment: dict[str, Any] | None = None,
) -> int:
    """Refuse to mutate a PR whose identity moved since the readiness cycle."""
    outcome = "Reply posted but thread left unresolved" if comment else "No mutation made"
    extra: dict[str, object] = (
        _reply_posted_state(args, comment)
        if comment
        else {"reply_posted": False, "thread_id": args.thread_id}
    )
    write_skill_error(
        f"{outcome}: {reason}",
        1,
        error_type="VerificationFailed",
        output_format=fmt,
        script_name="add_pr_review_thread_reply.py",
        extra={"action": "SKIP", "reason": "pull_request_identity_changed", **extra},
    )
    return 1


def _initial_thread_gate(args: argparse.Namespace, fmt: str) -> int | None:
    try:
        action, reason = _thread_decision(
            args.thread_id, args.pull_request, _expected_identity(args)
        )
    except RuntimeError as exc:
        write_skill_error(
            f"Failed to query thread state: {exc}",
            3,
            error_type="ApiError",
            output_format=fmt,
            script_name="add_pr_review_thread_reply.py",
            extra={
                "action": "SKIP",
                "reason": "thread_state_query_failed",
                "reply_posted": False,
                "thread_id": args.thread_id,
            },
        )
        return 3
    if action == "ACT":
        return None
    if action == "STALE":
        return _stale_identity_error(reason, args, fmt)
    write_skill_output(
        {
            "action": "would_skip" if args.dry_run else action,
            "reason": reason,
            "reply_posted": False,
            "thread_id": args.thread_id,
            **({"dryRun": True} if args.dry_run else {}),
        },
        output_format=fmt,
        human_summary=(
            f"Dry run: would skip thread {args.thread_id}: {reason}"
            if args.dry_run
            else f"Skipped thread {args.thread_id}: {reason}"
        ),
        status="INFO",
        script_name="add_pr_review_thread_reply.py",
    )
    return 0


def _write_dry_run(args: argparse.Namespace, body: str, fmt: str) -> int:
    """Report the reply and resolve a real run would make. Nothing is mutated."""
    output: dict[str, object] = {
        "action": "would_post",
        "dryRun": True,
        "reply_posted": False,
        "thread_id": args.thread_id,
        "body_length": len(body),
        "thread_resolved": False,
        "resolve_action": "would_resolve" if args.resolve else "SKIP",
        "resolve_reason": "thread_unresolved" if args.resolve else "not_requested",
    }
    outcome = "reply and resolve" if args.resolve else "reply"
    write_skill_output(
        output,
        output_format=fmt,
        human_summary=f"Dry run: would post {outcome} on thread {args.thread_id}; nothing changed",
        script_name="add_pr_review_thread_reply.py",
    )
    return 0


def _post_reply(
    thread_id: str,
    body: str,
    fmt: str,
) -> tuple[dict[str, Any] | None, int]:
    try:
        reply_data = gh_graphql(
            _REPLY_MUTATION,
            {"threadId": thread_id, "body": body},
        )
    except RuntimeError as exc:
        write_skill_error(
            f"Failed to post thread reply: {exc}",
            3,
            error_type="ApiError",
            output_format=fmt,
            script_name="add_pr_review_thread_reply.py",
            extra={
                "action": "ACT",
                "reason": "reply_failed",
                "thread_id": thread_id,
            },
        )
        return None, 3

    comment_value = (reply_data.get("addPullRequestReviewThreadReply") or {}).get("comment")
    if isinstance(comment_value, dict):
        return cast(dict[str, Any], comment_value), 0
    write_skill_error(
        "Reply may not have been posted successfully",
        3,
        error_type="ApiError",
        output_format=fmt,
        script_name="add_pr_review_thread_reply.py",
        extra={
            "action": "ACT",
            "reason": "reply_result_missing",
            "thread_id": thread_id,
        },
    )
    return None, 3


def _resolve_after_reply(
    args: argparse.Namespace,
    comment: dict[str, Any] | None,
    fmt: str,
) -> tuple[dict[str, object], int]:
    expected_reply = args.resolve_existing_reply
    if not args.resolve and expected_reply is None:
        return {
            "thread_resolved": False,
            "resolve_action": "SKIP",
            "resolve_reason": "not_requested",
        }, 0
    expected_identity = _expected_identity(args)
    try:
        action, reason = _thread_decision(
            args.thread_id, args.pull_request, expected_identity, expected_reply
        )
    except RuntimeError as exc:
        return _resolve_reply_error(
            f"Failed to requery thread before resolve: {exc}",
            3,
            "ApiError",
            "resolve_state_query_failed",
            args,
            comment,
            fmt,
        )
    if action == "STALE":
        return {}, _stale_identity_error(reason, args, fmt, comment=comment)
    if action == "SKIP":
        return {
            "thread_resolved": reason == "thread_resolved",
            "resolve_action": action,
            "resolve_reason": reason,
        }, 0
    if args.dry_run:
        return {
            "thread_resolved": False,
            "resolve_action": "would_resolve",
            "resolve_reason": reason,
        }, 0

    auto_merge_guard = _guard_auto_merge_before_resolution(args, comment, fmt, expected_identity)
    try:
        if expected_reply is not None:
            action, reason = _thread_decision(
                args.thread_id,
                args.pull_request,
                expected_identity,
                expected_reply,
                require_unarmed=True,
            )
            if action != "ACT":
                return {
                    "thread_resolved": reason == "thread_resolved",
                    "resolve_action": "SKIP",
                    "resolve_reason": reason,
                    "auto_merge_guard": auto_merge_guard,
                }, 0
        thread_resolved = _resolve_thread_after_reply(args.thread_id)
    except RuntimeError as exc:
        return _resolve_reply_error(
            f"Failed to resolve thread: {exc}",
            3,
            "ApiError",
            "resolve_failed",
            args,
            comment,
            fmt,
        )
    if thread_resolved:
        return {
            "thread_resolved": True,
            "resolve_action": "ACT",
            "resolve_reason": "thread_resolved",
            "auto_merge_guard": auto_merge_guard,
        }, 0
    return _resolve_reply_error(
        "The thread remains unresolved",
        1,
        "VerificationFailed",
        "resolve_not_confirmed",
        args,
        comment,
        fmt,
    )


def _resolve_reply_error(
    message: str,
    code: int,
    error_type: str,
    reason: str,
    args: argparse.Namespace,
    comment: dict[str, Any] | None,
    fmt: str,
) -> tuple[dict[str, object], int]:
    state = (
        _reply_posted_state(args, comment)
        if comment is not None
        else {"reply_posted": False, "thread_resolved": False, "thread_id": args.thread_id}
    )
    write_skill_error(
        message,
        code,
        error_type=error_type,
        output_format=fmt,
        script_name="add_pr_review_thread_reply.py",
        extra={"action": "ACT" if comment is not None else "SKIP", "reason": reason, **state},
    )
    return {}, code


def _validate_args(args: argparse.Namespace) -> str:
    if not args.thread_id.startswith("PRRT_"):
        error_and_exit("Invalid ThreadId format. Expected PRRT_... format.", 2)
    if args.pull_request is not None and args.pull_request <= 0:
        error_and_exit("Pull request number must be positive.", 2)
    if args.resolve_existing_reply is not None:
        if not all(value.strip() for value in args.resolve_existing_reply) or not all(
            (
                args.pull_request,
                args.expected_head_sha,
                args.expected_base_ref,
                args.expected_base_sha,
            )
        ):
            error_and_exit(
                "--resolve-existing-reply requires a comment node ID and update time, --pull-request, "
                "--expected-head-sha, --expected-base-ref, and --expected-base-sha.",
                2,
            )
        return ""
    if args.resolve and _expected_identity(args) is None:
        error_and_exit(
            "--resolve requires at least one of --expected-head-sha, "
            "--expected-base-ref, --expected-base-sha.",
            2,
        )
    body = _resolve_body(args)
    body_error = resolved_body_error(body, from_file=bool(args.body_file))
    if body_error:
        error_and_exit(body_error, 2)
    return body


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    fmt = get_output_format(args.output_format)
    body = _validate_args(args)
    assert_gh_authenticated()

    if args.resolve_existing_reply is not None:
        resolution, code = _resolve_after_reply(args, None, fmt)
        if not code:
            write_skill_output(
                {
                    "action": resolution["resolve_action"],
                    "thread_id": args.thread_id,
                    "reply_posted": False,
                    **({"dryRun": True} if args.dry_run else {}),
                    **resolution,
                },
                output_format=fmt,
                human_summary=f"{resolution['resolve_action']}: {resolution['resolve_reason']}",
                script_name="add_pr_review_thread_reply.py",
            )
        return code

    gate_code = _initial_thread_gate(args, fmt)
    if gate_code is not None:
        return gate_code
    if args.dry_run:
        return _write_dry_run(args, body, fmt)
    comment, post_code = _post_reply(args.thread_id, body, fmt)
    if comment is None:
        return post_code
    resolution, resolution_code = _resolve_after_reply(args, comment, fmt)
    if resolution_code != 0:
        return resolution_code
    author = comment.get("author")
    output = {
        "action": "ACT",
        "success": True,
        "reply_posted": True,
        "thread_id": args.thread_id,
        "comment_id": comment.get("databaseId"),
        "comment_node_id": comment.get("id"),
        "html_url": comment.get("url"),
        "created_at": comment.get("createdAt"),
        "author": author.get("login") if author else None,
        **resolution,
    }
    write_skill_output(
        output,
        output_format=fmt,
        human_summary=f"Replied to thread {args.thread_id}",
        script_name="add_pr_review_thread_reply.py",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
