#!/usr/bin/env python3
# taste-lint: ignore complexity -- pre-existing debt, unlinted before the ADR-119 source classification
"""List GitHub Pull Requests with optional filters.

Enumerates PRs in a repository with filtering capabilities:
- State (open, closed, merged, all)
- Labels (comma-separated or single label)
- Author
- Base branch
- Head branch
- Result limit

Returns the standardized skill output envelope (ADR-056) with PR metadata
under Data.PullRequests for downstream processing.

--current-branch returns the one PR of the checked-out branch, or an empty list.
Use it instead of --head with the branch name: --head compares the name alone,
so it also returns a fork's PR that reuses the name. gh resolves the branch's own
PR, and finds it when the head is a fork.

Exit codes follow ADR-035:
    0 - Success
    2 - Config / invalid params
    3 - External error (API failure)
    4 - Auth error
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from skill_bootstrap import ensure_plugin_paths

ensure_plugin_paths(__file__, (".claude", "lib"))

from github_core import (
    add_output_format_arg,
    check_gh_auth,
    describe_gh_auth_failure,
    get_output_format,
    resolve_repo_params,
    write_skill_error,
    write_skill_output,
)

_HELP_EPILOG = """\
examples:
  %(prog)s --state open --label bug --limit 20
  %(prog)s --author octocat --base main
  %(prog)s --current-branch

exit codes:
  0  success
  2  config / invalid params
  3  external error (API failure)
  4  auth error
"""

_JSON_FIELDS = "number,title,headRefName,baseRefName,state"

# `gh pr view` exits 1 for both "this branch has no PR" and a real failure.
_NO_PR_SIGNAL = "no pull requests found"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="List GitHub Pull Requests with optional filters.",
        epilog=_HELP_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--owner", default="", help="Repository owner")
    parser.add_argument("--repo", default="", help="Repository name")
    parser.add_argument(
        "--state",
        choices=["open", "closed", "merged", "all"],
        default="open",
        help="PR state filter (default: open)",
    )
    parser.add_argument(
        "--label",
        default="",
        help="Filter by label(s). Comma-separated for multiple.",
    )
    parser.add_argument("--author", default="", help="Filter by PR author username")
    parser.add_argument("--base", default="", help="Filter by base (target) branch")
    parser.add_argument(
        "--head",
        default="",
        help="Filter by head (source) branch. Format: OWNER:branch or branch.",
    )
    parser.add_argument(
        "--search",
        default="",
        help="GitHub search query (e.g. 'fix auth is:open'). "
        "--state closed or merged combines with an is: qualifier in the query. "
        "--state open (the default) and all let the query's is: qualifier decide. "
        "--label/--author/--base/--head are ignored.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=30,
        help="Max number of PRs to return (1-1000, default: 30)",
    )
    parser.add_argument(
        "--current-branch",
        action="store_true",
        help="Return only the PR of the checked-out branch, in any state, or an "
        "empty list. Takes no other filter.",
    )
    add_output_format_arg(parser)
    return parser


def _list_command(args: argparse.Namespace) -> list[str]:
    """Build the gh command for a filtered list.

    Returns:
        The gh argv.
    """
    resolved = resolve_repo_params(args.owner, args.repo)
    list_args = [
        "gh",
        "pr",
        "list",
        "--repo",
        f"{resolved.owner}/{resolved.repo}",
        "--limit",
        str(args.limit),
        "--json",
        _JSON_FIELDS,
    ]

    # Always forward --state. Omitting it makes gh fall back to its open-only
    # default, which silently drops merged and closed PRs for --state all and
    # --state merged (issue #6670). Under --search, gh combines closed and merged
    # with an is: qualifier in the query (closed plus is:open returns nothing).
    # With open or all, the query's is: qualifier decides, so a caller whose
    # query carries is: should pass --state all.
    list_args.extend(["--state", args.state])

    if args.search:
        # Pass only --search; --label, --author, --base, --head are not forwarded.
        list_args.extend(["--search", args.search])
    else:
        if args.label:
            labels = [lbl.strip() for lbl in args.label.split(",") if lbl.strip()]
            for lbl in labels:
                list_args.extend(["--label", lbl])

        if args.author:
            list_args.extend(["--author", args.author])

        if args.base:
            list_args.extend(["--base", args.base])

        if args.head:
            list_args.extend(["--head", args.head])

    return list_args


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    fmt = get_output_format(args.output_format)

    if not 1 <= args.limit <= 1000:
        write_skill_error(
            "Limit must be between 1 and 1000.",
            2,
            error_type="InvalidParams",
            output_format=fmt,
            script_name="get_pull_requests.py",
        )
        return 2

    filters = (args.owner, args.repo, args.label, args.author, args.base, args.head, args.search)
    if args.current_branch and (any(filters) or args.state != "open"):
        write_skill_error(
            "--current-branch takes no other filter.",
            2,
            error_type="InvalidParams",
            output_format=fmt,
            script_name="get_pull_requests.py",
        )
        return 2

    # Report the condition gh actually hit. The boolean wrapper collapses a
    # quota refusal and a 5xx into "not authenticated", which made this script
    # answer a rate-limit window with "run gh auth login" (issue #4344).
    auth = check_gh_auth()
    if not auth.is_authenticated:
        message, code, error_type = describe_gh_auth_failure(auth)
        write_skill_error(
            message,
            code,
            error_type=error_type,
            output_format=fmt,
            script_name="get_pull_requests.py",
        )
        return code

    # Without a repo or a number, `gh pr view` finds the checked-out branch's own PR.
    result = subprocess.run(
        ["gh", "pr", "view", "--json", _JSON_FIELDS]
        if args.current_branch
        else _list_command(args),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
        check=False,
    )

    no_pr = args.current_branch and _NO_PR_SIGNAL in result.stderr.lower()
    if result.returncode != 0 and not no_pr:
        action = "find the branch's PR" if args.current_branch else "list PRs"
        write_skill_error(
            f"Failed to {action}: {result.stderr or result.stdout}",
            3,
            error_type="ApiError",
            output_format=fmt,
            script_name="get_pull_requests.py",
        )
        return 3

    prs = [] if no_pr else json.loads(result.stdout)
    if args.current_branch and not no_pr:
        prs = [prs]

    pull_requests = [
        {
            "number": p.get("number"),
            "title": p.get("title"),
            "head": p.get("headRefName"),
            "base": p.get("baseRefName"),
            "state": p.get("state"),
        }
        for p in prs
    ]

    write_skill_output(
        {"PullRequests": pull_requests},
        output_format=fmt,
        human_summary=f"Found {len(pull_requests)} pull request(s)",
        status="PASS",
        script_name="get_pull_requests.py",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
