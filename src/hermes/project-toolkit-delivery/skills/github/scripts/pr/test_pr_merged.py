#!/usr/bin/env python3
"""Check if a GitHub Pull Request has been merged.

Queries GitHub GraphQL API to determine PR merge state.
Use this before starting PR review work to prevent wasted effort on merged PRs.
Per Skill-PR-Review-007: gh pr view may return stale data.

Exit codes follow ADR-035:
    0   - Query succeeded; merge state reported in JSON ``"merged"`` field
    2   - Config error (invalid arguments)
    3   - External error (API failure, timeout, unusable payload), or the
          remote answered "no such PR". The not-found case prints a JSON error
          envelope on stdout with ``Error.Type`` ``NotFound``, so a caller that
          retries on 3 can tell a missing PR from an outage and not retry it.
    4   - Auth error
    100 - Legacy skip-review sentinel, only with ``--exit-100-on-merged``

The script exits 0 on a successful query regardless of merge state. Callers
should branch on the JSON ``"merged"`` field. This makes the script behave
like every other shell-friendly probe ("exit 0 means I answered your
question") and stops a successful merge verification from looking like a
failed call. See issue #2308.

The merge state comes from ``github_core.pr_merge_state.read_pr_merge_state``,
which owns the GraphQL query this script used to hold itself. One reader means
this script and ``close_issue.py --verify-claims`` cannot drift into
disagreeing about whether a PR is merged, which is the failure issue #4951
recorded: on 2026-08-13 the REST probe in ``close_issue.py`` called PR #4729
and PR #3076 unmerged and this script proved both merged.

Two behaviors changed with that move (issue #4951):

- An auth failure during the query now exits 4 instead of 3. The table above
  always documented 4 as the auth code; previously only the ``gh auth status``
  preflight could produce it.
- A payload with no boolean ``merged`` field now exits 3 instead of printing
  ``"merged": false``. A missing field is missing evidence, not a No.

The legacy exit-100 sentinel from Skill-PR-Review-007 remains available via
``--exit-100-on-merged`` for scripts that already encoded the "100 = skip
review" convention. The opposite-named flag ``--exit-zero-on-merged`` from
issue #2277 still parses (as a no-op) for backward compatibility.

The JSON also carries ``head_ref``, ``head_sha``, and ``merge_commit_sha``.
Post-merge cleanup reads them to find the PR's worktree, confirm its head is
the merged one, and check the merge commit is on the base branch. GitHub
leaves ``merge_commit_sha`` null until the PR merges.

``--output-format`` is the shared ADR-056 flag every sibling ``pr/`` script
accepts. ``json`` (and ``auto`` when stdout is not a terminal) prints the flat
JSON object callers read as ``.merged``. ``human`` prints one summary line. The
flat object is kept, not wrapped in the ADR-056 envelope, because ``pr-comment-responder``
and ``pr-autofix`` already branch on a top-level ``merged`` key.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from typing import Any

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from skill_bootstrap import ensure_plugin_paths

ensure_plugin_paths(__file__, (".claude", "lib"))

from github_core.api import (
    assert_gh_authenticated,
    error_and_exit,
    resolve_repo_params,
)
from github_core.output import add_output_format_arg, get_output_format
from github_core.pr_merge_state import PrMergeStatus, read_pr_merge_state


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Check if a GitHub PR has been merged.",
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
        "--exit-zero-on-merged",
        action="store_true",
        help=(
            "Deprecated no-op (issue #2308 made exit 0 the default for merged "
            "PRs). Kept for backward compatibility with callers that already "
            "pass this flag. Use --exit-100-on-merged to restore the legacy "
            "sentinel."
        ),
    )
    parser.add_argument(
        "--exit-100-on-merged",
        action="store_true",
        help=(
            "Restore the legacy Skill-PR-Review-007 skip-review sentinel: "
            "return exit code 100 (instead of 0) when the PR is merged. JSON "
            "output is unchanged. Use this only for scripts that already "
            "branch on the 100 sentinel."
        ),
    )
    add_output_format_arg(parser)
    return parser


def _human_summary(output: dict[str, Any]) -> str:
    """Return the one-line ``--output-format human`` rendering."""
    verdict = "merged" if output["merged"] else "not merged"
    return f"PR #{output['pull_request']} in {output['owner']}/{output['repo']}: {verdict}"


def _exit_not_found(pull_request: int, owner: str, repo: str, fmt: str = "json") -> int:
    """Report a missing PR: stderr message, JSON envelope on stdout, exit 3.

    Human mode prints the stderr message and nothing on stdout.

    Exit 3 also covers API failures, so ``Error.Type`` ``NotFound`` is the
    signal that tells a deleted PR from an outage. The envelope is built
    inline, not through ``write_skill_error``: the success output is a flat
    object, and a ``write_skill_*`` call makes the pr-autofix field-contract
    parser read this script as ``Data``-wrapped. The shape matches
    ``write_skill_error`` in ``github_core/output.py``.
    """
    message = f"PR #{pull_request} not found in {owner}/{repo}."
    print(message, file=sys.stderr)
    if fmt != "json":
        return 3
    print(
        json.dumps(
            {
                "Success": False,
                "Data": {"pull_request": pull_request, "owner": owner, "repo": repo},
                "Error": {"Message": message, "Code": 3, "Type": "NotFound"},
                "Metadata": {
                    "Script": "test_pr_merged.py",
                    "Version": "1.0.0",
                    "Timestamp": datetime.now(timezone.utc).isoformat(),
                },
            },
            separators=(",", ":"),
        )
    )
    return 3


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    assert_gh_authenticated()
    resolved = resolve_repo_params(args.owner, args.repo)
    owner, repo = resolved.owner, resolved.repo

    state = read_pr_merge_state(owner, repo, args.pull_request)

    if state.status is PrMergeStatus.PROBE_FAILED:
        error_and_exit(f"GraphQL query failed: {state.detail}", state.exit_code)
    if state.status is PrMergeStatus.NOT_FOUND:
        return _exit_not_found(
            args.pull_request, owner, repo, get_output_format(args.output_format)
        )

    output = {
        "success": True,
        "pull_request": args.pull_request,
        "owner": owner,
        "repo": repo,
        "state": state.state,
        "merged": state.is_merged,
        "merged_at": state.merged_at,
        "merged_by": state.merged_by,
        "head_ref": state.head_ref,
        "head_sha": state.head_sha,
        "head_repo": state.head_repo,
        "merge_commit_sha": state.merge_commit_sha,
    }

    if get_output_format(args.output_format) == "json":
        print(json.dumps(output, indent=2))
    else:
        print(_human_summary(output))

    if state.is_merged:
        return 100 if args.exit_100_on_merged else 0

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
