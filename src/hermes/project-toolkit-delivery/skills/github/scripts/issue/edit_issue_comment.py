#!/usr/bin/env python3
"""Replace the body of an issue comment by comment id.

Reads the new body from --body or --body-file and replaces the whole body of
one comment. The script keeps no copy of the old body: read the comment with
``get_issue_comments.py`` first and send the full intended text. The id is the
REST id that script prints as ``id``, for an issue or pull request conversation
comment, not a review thread comment. ``post_issue_comment.py --marker ...
--update-if-exists`` edits only a comment first posted with a marker; this
script edits any comment you can edit.

``--dry-run`` reads the comment, so a missing comment fails like a real edit,
and reports ``would_update``. It changes nothing and does not check that you
may edit the comment: a refusal for lack of permission shows only on a real run.
The read exits 4 only when the error text names a credential or permission
fault. A bare HTTP 403 or a rate limit on the read exits 3, as a retryable
failure, where the edit itself would exit 4 on any 403.
A failure prints a message on stderr and exits with the code below, with no
JSON envelope, as ``edit_issue_body.py`` does.

Exit codes (per ADR-035):
    0 - Success
    1 - Invalid parameters / logic error
    2 - Config/environment error (body-file not found or rejected, blank,
        escaped-newline, or oversized body, invalid owner or repo, gh CLI
        timeout on the edit itself, argument usage error)
    3 - External error (API failure, or the comment was not found)
    4 - Auth error (not authenticated, gh CLI missing, or no permission to
        edit the comment)
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from skill_bootstrap import ensure_plugin_paths

ensure_plugin_paths(__file__)

from github_core import (
    add_output_format_arg,
    assert_gh_authenticated,
    assert_valid_body_file,
    error_and_exit,
    get_output_format,
    read_body_file_text,
    resolve_repo_params,
    resolved_body_error,
    update_issue_comment,
    write_skill_output,
)
from github_core.api import gh_api_get, is_auth_failure_text
from github_core.body_file import MAX_BODY_CHARS

SCRIPT_NAME = "edit_issue_comment.py"

_HELP_EPILOG = """\
examples:
  %(prog)s --comment-id 456789 --body "Corrected status"
  %(prog)s --comment-id 456789 --body-file new-body.md --dry-run

exit codes:
  0  success
  1  invalid parameters / logic error
  2  config/environment error
  3  external error (API failure, or the comment was not found)
  4  auth error (not authenticated, or no permission to edit the comment)
"""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Replace the body of an issue comment by id.",
        epilog=_HELP_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--owner", default="", help="Repository owner")
    parser.add_argument("--repo", default="", help="Repository name")
    parser.add_argument(
        "--comment-id",
        required=True,
        type=int,
        help="REST id of an issue or PR conversation comment (not a review thread comment)",
    )
    parser.add_argument(
        "--body",
        default=None,
        help="New body text (mutually exclusive with --body-file)",
    )
    parser.add_argument(
        "--body-file",
        default=None,
        help="Path to file containing new body text",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Read the comment and report the edit that would happen; edit nothing",
    )
    add_output_format_arg(parser)
    return parser


def _read_body(args: argparse.Namespace) -> str:
    """Return the validated new body, or exit 1 or 2."""
    if args.body is None and args.body_file is None:
        error_and_exit("Must provide --body or --body-file", 1)
    if args.body is not None and args.body_file is not None:
        error_and_exit("--body and --body-file are mutually exclusive", 1)
    if args.body == "" or args.body_file == "":
        error_and_exit("--body and --body-file must not be empty strings", 1)
    if args.body is not None:
        body = str(args.body)
    else:
        # CWE-22: assert_valid_body_file rejects symlinks and paths outside the repo.
        assert_valid_body_file(args.body_file)
        try:
            body = read_body_file_text(args.body_file, allow_git_dir=True)
        except (OSError, ValueError) as exc:
            error_and_exit(f"Failed to read body file {args.body_file}: {exc}", 2)
    # A blank body would erase the comment, and this script keeps no copy of the old one.
    body_error = resolved_body_error(body, from_file=args.body is None)
    if body_error:
        error_and_exit(body_error, 2)
    if len(body) > MAX_BODY_CHARS:
        error_and_exit(f"Body has {len(body)} characters, over GitHub's {MAX_BODY_CHARS} limit.", 2)
    return body


def _check_comment_exists(owner: str, repo: str, comment_id: int) -> None:
    """Read the comment so a dry run fails like a real edit on a missing comment."""
    payload, error = gh_api_get(f"repos/{owner}/{repo}/issues/comments/{comment_id}")
    if payload is not None:
        return
    if is_auth_failure_text(error) or "by personal access token" in error.lower():
        error_and_exit(f"Auth error: {error}", 4)
    error_and_exit(f"Failed to read comment {comment_id} in {owner}/{repo}: {error}", 3)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    fmt = get_output_format(args.output_format)
    if args.comment_id <= 0:
        error_and_exit("Comment id must be positive.", 1)
    body = _read_body(args)

    assert_gh_authenticated(rest_only=True)
    resolved = resolve_repo_params(args.owner, args.repo)
    owner, repo = resolved.owner, resolved.repo

    if args.dry_run:
        _check_comment_exists(owner, repo, args.comment_id)
        write_skill_output(
            {
                "comment_id": args.comment_id,
                "status": "would_update",
                "repo": f"{owner}/{repo}",
                "dryRun": True,
            },
            output_format=fmt,
            human_summary=f"Dry run: would update comment {args.comment_id}; nothing changed",
            script_name=SCRIPT_NAME,
        )
        return 0

    try:
        response = update_issue_comment(owner, repo, args.comment_id, body)
    except FileNotFoundError:
        error_and_exit("gh CLI not found on PATH", 2)
    except subprocess.TimeoutExpired:
        error_and_exit(
            "gh api timed out after 30s; the comment may be updated, so re-run is safe", 2
        )
    except RuntimeError as exc:
        error_and_exit(str(exc), 3)

    write_skill_output(
        {
            "comment_id": args.comment_id,
            "status": "updated",
            "repo": f"{owner}/{repo}",
            "url": response.get("html_url", ""),
            "updated_at": response.get("updated_at", ""),
        },
        output_format=fmt,
        human_summary=f"Updated comment {args.comment_id} in {owner}/{repo}",
        script_name=SCRIPT_NAME,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
