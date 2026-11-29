#!/usr/bin/env python3
"""Minimize (hide) or restore one or more issue comments by id.

Minimizing collapses a comment behind a reason such as OUTDATED. The comment
stays on the issue and a reader can expand it. ``--restore`` expands it again.
The ids are the REST ids that ``get_issue_comments.py`` prints as ``id``. They
cover issue comments and pull request conversation comments, not review thread
comments.

Each id is read first (REST), so a missing comment is reported for that id and
the batch goes on. ``--dry-run`` stops after that read and changes nothing. It
checks that the comment exists, not that you may minimize it: a refusal for
lack of permission shows only on a real run.

Exit codes follow ADR-035:
    0 - Every comment succeeded (or, with --dry-run, every comment exists)
    1 - Invalid parameters (reason missing, reason with --restore, id not positive)
    2 - Config/environment error (invalid owner or repo, argument usage error, GraphQL blocked,
        or a session policy refused the mutation after the read worked)
    3 - Any comment failed: not found, API error, or the mutation did not apply
    4 - Any comment failed on authorization or the session is not authenticated.
        Exit 4 wins over exit 2, and exit 2 wins over exit 3, when a batch has several.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from typing import Any

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from skill_bootstrap import ensure_plugin_paths

ensure_plugin_paths(__file__)

from github_core.api import (
    assert_gh_authenticated,
    gh_api_get,
    gh_graphql,
    is_auth_failure_text,
    resolve_repo_params,
)
from github_core.output import (
    add_output_format_arg,
    get_output_format,
    write_skill_error,
    write_skill_output,
)

SCRIPT_NAME = "minimize_issue_comment.py"

# GitHub GraphQL ReportedContentClassifiers, from the public schema.
REASONS = (
    "ABUSE",
    "DUPLICATE",
    "LOW_QUALITY",
    "OFF_TOPIC",
    "OUTDATED",
    "RESOLVED",
    "SPAM",
)

_MINIMIZE_MUTATION = """\
mutation($id: ID!, $classifier: ReportedContentClassifiers!) {
  minimizeComment(input: {subjectId: $id, classifier: $classifier}) {
    minimizedComment { isMinimized }
  }
}"""

_RESTORE_MUTATION = """\
mutation($id: ID!) {
  unminimizeComment(input: {subjectId: $id}) {
    unminimizedComment { isMinimized }
  }
}"""

# GraphQL permission refusal wording. Not verified against a live mutation.
_PERMISSION_MARKERS = ("does not have the correct permissions", "by personal access token")
# A session policy that serves REST but refuses the mutation. A retry cannot fix it.
_POLICY_MARKER = "not enabled for this session"

_HELP_EPILOG = """\
examples:
  %(prog)s --comment-id 456789 --reason OUTDATED
  %(prog)s --comment-id 456789 457000 --reason RESOLVED --dry-run
  %(prog)s --comment-id 456789 --restore

exit codes:
  0  every comment succeeded
  1  invalid parameters
  2  invalid owner or repo, usage error, GraphQL blocked or mutation refused by session policy
  3  any comment failed (not found, API error, mutation did not apply)
  4  any comment failed on authorization, or not authenticated (wins over 2 and 3)
"""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Minimize or restore issue comments by id.",
        epilog=_HELP_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--owner", default="", help="Repository owner")
    parser.add_argument("--repo", default="", help="Repository name")
    parser.add_argument(
        "--comment-id",
        nargs="+",
        type=int,
        required=True,
        help="REST ids of issue or PR conversation comments (not review thread comments)",
    )
    parser.add_argument(
        "--reason",
        type=str.upper,
        choices=REASONS,
        help="Why the comment is minimized. Required unless --restore.",
    )
    parser.add_argument(
        "--restore",
        action="store_true",
        help="Expand minimized comments instead of minimizing them",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Read each comment and report what would change; change nothing",
    )
    add_output_format_arg(parser)
    return parser


def _result(
    comment_id: int,
    status: str,
    *,
    error: str | None = None,
    error_type: str | None = None,
    **extra: object,
) -> dict[str, object]:
    result: dict[str, object] = {
        "comment_id": comment_id,
        "status": status,
        "success": error is None,
        "error": error,
        "error_type": error_type,
    }
    result.update(extra)
    return result


def _failure(comment_id: int, error: str) -> dict[str, object]:
    """Classify a failed read or mutation by its error text."""
    if "HTTP 404" in error or "Not Found" in error:
        return _result(comment_id, "not_found", error=error, error_type="NotFound")
    if "timed out" in error:
        return _result(comment_id, "failed", error=error, error_type="Timeout")
    if _POLICY_MARKER in error.lower():
        return _result(comment_id, "failed", error=error, error_type="PolicyRefused")
    if is_auth_failure_text(error) or any(m in error.lower() for m in _PERMISSION_MARKERS):
        return _result(comment_id, "auth_error", error=error, error_type="AuthError")
    return _result(comment_id, "failed", error=error, error_type="ApiError")


def _mutate(comment_id: int, node_id: str, restore: bool, reason: str | None) -> dict[str, object]:
    if restore:
        query, variables = _RESTORE_MUTATION, {"id": node_id}
        field, comment_key, expected = "unminimizeComment", "unminimizedComment", False
    else:
        query = _MINIMIZE_MUTATION
        variables = {"id": node_id, "classifier": reason}
        field, comment_key, expected = "minimizeComment", "minimizedComment", True
    try:
        data = gh_graphql(query, variables)
    except subprocess.TimeoutExpired:
        return _failure(comment_id, "timed out after 30s; may have applied, re-run is safe")
    except RuntimeError as exc:
        return _failure(comment_id, str(exc))
    payload = data.get(field) if isinstance(data, dict) else None
    comment = payload.get(comment_key) if isinstance(payload, dict) else None
    if not isinstance(comment, dict) or comment.get("isMinimized") is not expected:
        return _result(
            comment_id,
            "failed",
            error=f"{field} returned no isMinimized={str(expected).lower()} state",
            error_type="VerificationFailed",
        )
    return _result(
        comment_id,
        "minimized" if expected else "restored",
        node_id=node_id,
        reason=reason if expected else None,
    )


def _process(
    owner: str,
    repo: str,
    comment_id: int,
    restore: bool,
    reason: str | None,
    dry_run: bool,
) -> dict[str, object]:
    payload, error = gh_api_get(f"repos/{owner}/{repo}/issues/comments/{comment_id}")
    if payload is None:
        return _failure(comment_id, error)
    node_id = payload.get("node_id") if isinstance(payload, dict) else None
    if not isinstance(node_id, str) or not node_id:
        return _result(
            comment_id, "failed", error="Comment response omitted node_id", error_type="ApiError"
        )
    if dry_run:
        return _result(
            comment_id,
            "would_restore" if restore else "would_minimize",
            node_id=node_id,
            reason=None if restore else reason,
        )
    return _mutate(comment_id, node_id, restore, reason)


def _summary(
    args: argparse.Namespace, results: list[dict[str, object]], owner: str, repo: str
) -> dict[str, Any]:
    failed = [r for r in results if not r["success"]]
    summary: dict[str, Any] = {
        "action": "restore" if args.restore else "minimize",
        "repo": f"{owner}/{repo}",
        "total_count": len(results),
        "succeeded": len(results) - len(failed),
        "failed": len(failed),
        "reason": None if args.restore else args.reason,
        "results": results,
    }
    if args.dry_run:
        summary["dry_run"] = True
    return summary


def _validate(args: argparse.Namespace) -> str | None:
    if any(comment_id <= 0 for comment_id in args.comment_id):
        return "Comment ids must be positive."
    if args.restore and args.reason:
        return "--reason cannot be combined with --restore."
    if not args.restore and not args.reason:
        return "--reason is required unless --restore is given."
    return None


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    fmt = get_output_format(args.output_format)
    problem = _validate(args)
    if problem:
        write_skill_error(
            problem, 1, error_type="InvalidParams", output_format=fmt, script_name=SCRIPT_NAME
        )
        return 1

    assert_gh_authenticated()
    resolved = resolve_repo_params(args.owner, args.repo)
    owner, repo = resolved.owner, resolved.repo

    # dict.fromkeys drops a repeated id and keeps the order given.
    ids = list(dict.fromkeys(args.comment_id))
    results = [_process(owner, repo, i, args.restore, args.reason, args.dry_run) for i in ids]
    summary = _summary(args, results, owner, repo)

    if summary["failed"]:
        kinds = [r["error_type"] for r in results if not r["success"]]
        code = 4 if "AuthError" in kinds else 2 if "PolicyRefused" in kinds else 3
        names = ", ".join(f"{r['comment_id']} {r['error_type']}" for r in results if r["error"])
        write_skill_error(
            f"{summary['failed']} of {summary['total_count']} comment(s) failed: {names}",
            code,
            error_type={4: "AuthError", 2: "General"}.get(code, "ApiError"),
            output_format=fmt,
            script_name=SCRIPT_NAME,
            extra=summary,
        )
        return code

    if args.dry_run:
        verb = "would restore" if args.restore else "would minimize"
        human = (
            f"Dry run: {verb} {summary['succeeded']} comment(s) in {owner}/{repo}; nothing changed"
        )
    else:
        verb = "Restored" if args.restore else "Minimized"
        human = f"{verb} {summary['succeeded']} comment(s) in {owner}/{repo}"
    write_skill_output(summary, output_format=fmt, human_summary=human, script_name=SCRIPT_NAME)
    return 0


if __name__ == "__main__":
    sys.exit(main())
