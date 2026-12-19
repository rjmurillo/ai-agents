#!/usr/bin/env python3
"""Dismiss one code-scanning alert after a maintainer reviews the evidence.

Exit codes (ADR-035): 0 success, 1 invalid input or alert state, 2 usage or
configuration, 3 service or verification failure, 4 authentication or permission.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import TypeGuard

# Resolve standalone links before locating the plugin's scripts and libraries.
__file__ = str(Path(__file__).resolve())
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, str(Path(__file__).parent))
from skill_bootstrap import ensure_plugin_paths

ensure_plugin_paths(__file__)

from code_scanning_transport import run_gh
from github_core.api import (
    GhAuthResult,
    GhAuthStatus,
    classify_gh_failure_text,
    describe_gh_auth_failure,
    is_auth_failure_text,
    is_rate_limit_refusal,
    resolve_repo_params,
    sanitize_failure_detail,
)
from github_core.output import add_output_format_arg, write_skill_error, write_skill_output

REASONS = ("false positive", "won't fix", "used in tests", "mitigated")
HOSTNAME = "github.com"
MAX_COMMENT_LENGTH = 280
INVALID_TARGET = "GitHub returned a different or invalid alert number."
UNVERIFIED_DISMISSAL = (
    "GitHub did not confirm the requested dismissal. Read the alert before retrying."
)
INVALID_STATE = "The alert must be open unless the requested dismissal is already recorded."


def host_status_ok() -> bool:
    try:
        status = run_gh(["gh", "auth", "status", "--hostname", HOSTNAME], errors="replace")
    except TimeoutError:
        return False
    return status.returncode == 0


def check_host_auth() -> GhAuthResult:
    """Check credentials using GitHub.com for both probes.

    Returns:
        The credential preflight result for the pinned host.
    """
    try:
        if host_status_ok():
            return GhAuthResult(GhAuthStatus.AUTHENTICATED)
        result = run_gh(["gh", "api", "user", "--hostname", HOSTNAME], errors="replace")
    except FileNotFoundError:
        return GhAuthResult(GhAuthStatus.MISSING_GH)
    except TimeoutError:
        return GhAuthResult(GhAuthStatus.TRANSIENT_ERROR)

    if result.returncode == 0:
        return GhAuthResult(GhAuthStatus.AUTHENTICATED)
    detail = f"{result.stdout}\n{result.stderr}"
    return GhAuthResult(classify_gh_failure_text(detail), sanitize_failure_detail(detail))


def request_alert(endpoint: str, payload: dict[str, str] | None = None) -> dict | list:
    """Read or update the exact alert on GitHub.com.

    Returns:
        The parsed response body for validation by the caller.

    Raises:
        RuntimeError: GitHub refused the requested operation.
    """
    args = ["gh", "api", "--hostname", HOSTNAME, endpoint]
    if payload is None:
        result = run_gh(args)
    else:
        result = run_gh([*args, "-X", "PATCH", "--input", "-"], input_text=json.dumps(payload))
    if result.returncode != 0:
        message = (
            f"{result.stderr}\n{result.stdout}".strip()
            or "GitHub request failed without an error message."
        )
        raise RuntimeError(message)
    return json.loads(result.stdout)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--owner", required=True, help="GitHub repository owner")
    parser.add_argument("--repo", required=True, help="GitHub repository name")
    parser.add_argument("--alert-number", type=int, required=True, help="Repository alert number")
    parser.add_argument("--reason", choices=REASONS, required=True, help="GitHub dismissal reason")
    parser.add_argument(
        "--comment", required=True, help="Evidence for the decision, up to 280 characters"
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="Read the alert and preview the dismissal"
    )
    add_output_format_arg(parser)
    return parser


def is_target_alert(response: dict | list, number: int) -> TypeGuard[dict]:
    match response:
        case {"number": bool()}:
            return False
        case {"number": int() as actual_number}:
            return actual_number == number
        case _:
            return False


def dismiss_alert(endpoint: str, number: int, payload: dict[str, str], *, dry_run: bool) -> str:
    alert = request_alert(endpoint)
    if not is_target_alert(alert, number):
        raise ValueError(INVALID_TARGET)
    if all(alert.get(key) == value for key, value in payload.items()):
        return "already_dismissed"
    if alert.get("state") != "open":
        return "state_conflict"
    if dry_run:
        return "would_dismiss"

    updated = request_alert(endpoint, payload)
    if not is_target_alert(updated, number) or any(
        updated.get(key) != value for key, value in payload.items()
    ):
        raise ValueError(UNVERIFIED_DISMISSAL)
    return "dismissed"


def report_request_failure(detail: str, output_format: str) -> int:
    """Report the failure on the repository request after credential preflight.

    Returns:
        The command's exit status for the observed failure.
    """
    if classify_gh_failure_text(detail) is GhAuthStatus.TRANSPORT_BLOCKED:
        write_skill_error(
            "This session refuses GitHub repository requests through gh. Run the dismissal in a session with repository access.",
            2,
            error_type="ApiError",
            output_format=output_format,
        )
        return 2

    auth_failure = not is_rate_limit_refusal(detail) and (
        is_auth_failure_text(detail) or "HTTP 401" in detail or "HTTP 403" in detail
    )
    code = 4 if auth_failure else 3
    write_skill_error(
        f"Code-scanning request failed. {sanitize_failure_detail(detail)}",
        code,
        error_type="AuthError" if auth_failure else "ApiError",
        output_format=output_format,
    )
    return code


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    number = args.alert_number
    comment = args.comment.strip()
    output_format = args.output_format
    if (
        not args.owner
        or not args.repo
        or number <= 0
        or not 1 <= len(comment) <= MAX_COMMENT_LENGTH
    ):
        write_skill_error(
            "Provide a repository owner and name, a positive alert number, and a nonblank comment of at most 280 characters.",
            1,
            error_type="InvalidParams",
            output_format=output_format,
        )
        return 1

    repo = resolve_repo_params(args.owner, args.repo)
    auth = check_host_auth()
    if not auth.is_authenticated:
        message, code, category = describe_gh_auth_failure(auth)
        write_skill_error(message, code, error_type=category, output_format=output_format)
        return code
    endpoint = f"repos/{repo.owner}/{repo.repo}/code-scanning/alerts/{number}"
    payload = {"state": "dismissed", "dismissed_reason": args.reason, "dismissed_comment": comment}
    try:
        outcome = dismiss_alert(endpoint, number, payload, dry_run=args.dry_run)
    except (OSError, RuntimeError, ValueError) as exc:
        return report_request_failure(str(exc), output_format)

    if outcome == "state_conflict":
        write_skill_error(INVALID_STATE, 1, error_type="InvalidParams", output_format=output_format)
        return 1

    summary_action = {
        "would_dismiss": "Would dismiss",
        "dismissed": "Dismissed",
        "already_dismissed": "Already dismissed",
    }
    repository = f"{repo.owner}/{repo.repo}"
    write_skill_output(
        {
            "hostname": HOSTNAME,
            "repository": repository,
            "alert_number": number,
            "outcome": outcome,
            "state": "open" if outcome == "would_dismiss" else "dismissed",
            "dismissed_reason": args.reason,
        },
        human_summary=f"{summary_action[outcome]} {HOSTNAME}/{repository} alert {number} ({args.reason}).",
        output_format=output_format,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
