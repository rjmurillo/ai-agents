#!/usr/bin/env python3
# taste-lint: ignore file-size -- pre-existing debt, unlinted before the ADR-119 source classification
"""Close a GitHub Issue with an optional closing comment.

Closes the issue via ``gh issue close --reason`` and posts an optional comment
from ``--comment`` or ``--comment-file``. On retry, an already-closed issue can
still receive a missing closing comment without duplicating an existing one.
``--duplicate-of`` closes the issue as a duplicate and records the canonical
issue on GitHub. It also marks an issue that is already closed.
Emits the standard ADR-056 skill output envelope ({Success, Data, Error,
Metadata}).

Exit codes follow ADR-035:
    0 - Success (issue closed, or already closed)
    1 - Invalid parameters / logic error (for example, --duplicate-of names
        the issue itself or a pull request)
    2 - Config or usage error (for example, the comment file is missing)
    3 - External error (API failure, or an issue was not found;
        Error.Type is NotFound for a missing issue, ApiError otherwise)
    4 - Auth error (not authenticated)

``--verify-claims`` splits those last three deliberately (issue #4951). A
cited artifact that the remote *reports* as bad (a commit GitHub answers 404
for, a PR GitHub reports as unmerged) is a logic failure: exit 1. A cited
artifact the remote never answered about (transport error, timeout, malformed
payload) is exit 3, and a credential fault is exit 4. Both abort the close,
neither is allowed to say "not merged", because a probe that did not run
proves nothing about a pull request.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from skill_bootstrap import ensure_plugin_paths

ensure_plugin_paths(__file__, (".claude", "lib"))
_script_dir = str(Path(__file__).resolve().parent)
if _script_dir not in sys.path:
    sys.path.insert(0, _script_dir)

from get_issue_relationships import IssueNotFoundError, query_or_not_found
from github_core.api import (
    assert_gh_authenticated,
    gh_graphql,
    is_auth_failure_text,
    resolve_repo_params,
    sanitize_failure_detail,
)
from github_core.output import (
    add_output_format_arg,
    get_output_format,
    write_skill_error,
    write_skill_output,
)
from github_core.pr_merge_state import (
    PrMergeState,
    PrMergeStatus,
    read_pr_merge_state,
)
from github_core.validation import is_allowed_body_file_path, read_body_file_text
from set_issue_relationship import Target, UsageError, parse_target, resolve_target

# gh issue close --reason accepts exactly these two values. "not planned" is the
# spelling gh expects (with a space), so we pass the value through verbatim.
_VALID_REASONS = ("completed", "not planned")


_HELP_EPILOG = """\
examples:
  %(prog)s --issue 123
  %(prog)s --issue 123 --reason "not planned" --comment "Superseded by #130"
  %(prog)s --issue 123 --duplicate-of 100 --dry-run

exit codes:
  0  success (issue closed, or already closed)
  1  invalid parameters / logic error (for example, a pull request as --duplicate-of)
  2  config or usage error (for example, the comment file is missing)
  3  external error (API failure, or an issue was not found; see Error.Type)
  4  auth error (not authenticated)
"""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Close a GitHub Issue with an optional closing comment.",
        epilog=_HELP_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--owner", default="", help="Repository owner")
    parser.add_argument("--repo", default="", help="Repository name")
    parser.add_argument("--issue", type=int, required=True, help="Issue number")
    reason_group = parser.add_mutually_exclusive_group()
    reason_group.add_argument(
        "--reason",
        choices=list(_VALID_REASONS),
        default="completed",
        help="Close reason: 'completed' (default) or 'not planned'.",
    )
    reason_group.add_argument(
        "--duplicate-of",
        default=None,
        metavar="ISSUE",
        help=(
            "Close as a duplicate of this issue: 123, #123, or owner/repo#123. "
            "GitHub records the link. Also marks an issue that is already closed."
        ),
    )

    comment_group = parser.add_mutually_exclusive_group()
    comment_group.add_argument(
        "--comment",
        default="",
        help="Closing comment body text",
    )
    comment_group.add_argument(
        "--comment-file",
        default="",
        help="Path to a file containing the comment body",
    )

    parser.add_argument(
        "--verify-claims",
        action="store_true",
        help=(
            "Before closing, scan the closing comment for cited commit SHAs "
            "and PR numbers and abort the close when a cited artifact is "
            "verifiably bad (exit code 1) or cannot be verified at all "
            "(exit code 3 external, 4 auth). "
            "Prevents 'resolved by commit X' close comments that name a "
            "phantom commit or an unmerged PR (issue #2481), without turning "
            "a failed probe into a not-merged finding (issue #4951)."
        ),
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
        help=(
            "Read the issue state, verify claims, and report what would "
            "happen; close and comment nothing"
        ),
    )

    add_output_format_arg(parser)
    return parser


# ---------------------------------------------------------------------------
# Claim extraction + verification (issue #2481 gate)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Claims:
    """Commit SHAs and PR numbers cited in a closing comment.

    A "claim" is an artifact the comment says resolves the issue. The
    verifier asserts each claim exists on the remote before we let the
    close go through.
    """

    commits: tuple[str, ...]
    prs: tuple[int, ...]


@dataclass(frozen=True)
class ClaimCheck:
    """One claim's probe outcome, in exactly one of three shapes.

    - Verified good: both message fields empty.
    - Verified bad: ``failure`` set. The remote answered and the answer
      condemns the claim (ADR-035 exit 1, a logic failure).
    - Unverifiable: ``probe_error`` set with ``exit_code`` 3 (external) or 4
      (auth). The remote did not answer, so the claim is neither confirmed nor
      condemned.

    The third shape is the one issue #4951 added. Folding it into the second
    is what let a failed REST probe be published as "cited PR #N is not
    merged" for two pull requests that were merged weeks earlier.
    """

    failure: str = ""
    probe_error: str = ""
    exit_code: int = 0


# A claim whose probe answered and cleared it.
_CLAIM_VERIFIED = ClaimCheck()


@dataclass(frozen=True)
class VerificationResult:
    """Outcome of probing each cited claim. Empty failures = clean.

    ``failures`` holds verified-bad claims (exit 1). ``probe_errors`` holds
    claims whose evidence could not be obtained (exit 3 or 4, carried in
    ``probe_exit_code``). Both abort the close.
    """

    failures: tuple[str, ...] = ()
    probe_errors: tuple[str, ...] = ()
    probe_exit_code: int = 0

    @property
    def blocked(self) -> bool:
        """True when the close must not proceed."""
        return bool(self.failures or self.probe_errors)

    @property
    def exit_code(self) -> int:
        """ADR-035 code for the whole verification pass.

        A probe failure outranks a verified-bad claim, and auth (4) outranks
        external (3). Rationale: an incomplete pass cannot be reported as a
        finished judgment, and a credential fault is the operator-actionable
        root cause when both appear. No detail is lost by the precedence: the
        error envelope carries ``failures`` and ``probeErrors`` in full.
        """
        if self.probe_errors:
            return self.probe_exit_code
        return 1 if self.failures else 0


# A 7-to-40 char hex token after a "commit" mention is treated as a SHA.
# Anchored to "commit\s+" so unrelated 7-char hex words are ignored.
_COMMIT_PATTERN = re.compile(
    r"\bcommit\s+([0-9a-f]{7,40})\b",
    re.IGNORECASE,
)

# A PR claim is any "PR #N" token in the comment body. Closing comments are
# already scoped to a resolution context, so any cited PR is implicitly being
# claimed as the resolver. This intentionally ignores bare "#N" tokens (which
# also reference unrelated context like the issue's own number or sibling
# issues) and "Closes #N" trailers (which point at the issue being closed,
# not at the fix source).
_PR_PATTERN = re.compile(
    r"\bPR\s*#(\d+)\b",
    re.IGNORECASE,
)


def extract_claims(comment_body: str) -> Claims:
    """Pull commit SHAs and PR numbers cited as resolving the issue.

    Returns a Claims tuple preserving first-seen order with duplicates
    removed. The matcher is intentionally narrow: it only recognizes the
    "resolved by commit X" / "fixed in PR #N" shape the bot's prior close
    comments used (issue #2481 audit). Comments that name no artifact
    return empty tuples and pass the gate trivially.
    """
    if not comment_body:
        return Claims(commits=(), prs=())

    seen_commits: list[str] = []
    for match in _COMMIT_PATTERN.finditer(comment_body):
        sha = match.group(1).lower()
        if sha not in seen_commits:
            seen_commits.append(sha)

    seen_prs: list[int] = []
    for match in _PR_PATTERN.finditer(comment_body):
        number = int(match.group(1))
        if number not in seen_prs:
            seen_prs.append(number)

    return Claims(commits=tuple(seen_commits), prs=tuple(seen_prs))


def _probe_detail(result: subprocess.CompletedProcess[str]) -> str:
    """Return a sanitized, bounded reason from a failed gh invocation."""
    raw = result.stderr.strip() or result.stdout.strip()
    return sanitize_failure_detail(raw) or "gh produced no error output"


def _unverifiable(artifact: str, owner: str, repo: str, detail: str) -> ClaimCheck:
    """Build the "evidence not obtained" outcome for one claim."""
    return ClaimCheck(
        probe_error=(f"could not verify {artifact} on {owner}/{repo}: {detail}"),
        exit_code=4 if is_auth_failure_text(detail) else 3,
    )


# gh renders a missing commit as "gh: Not Found (HTTP 404)" and the REST body
# for an unknown SHA as {"message": "No commit found for SHA: ..."}. Only these
# shapes prove the commit is absent; every other nonzero exit (5xx, timeout,
# refused connection, revoked token) proves nothing and must not be published
# as "does not exist" (issue #4951).
_COMMIT_ABSENT_SIGNATURE = re.compile(
    r"HTTP 404|not found|no commit found",
    re.IGNORECASE,
)


def _check_commit(owner: str, repo: str, sha: str) -> ClaimCheck:
    """Probe ``gh api repos/<o>/<r>/commits/<sha>`` for one cited commit."""
    try:
        result = subprocess.run(
            [
                "gh",
                "api",
                f"repos/{owner}/{repo}/commits/{sha}",
            ],
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        # Uncaught this would end the process with Python's exit 1, the code
        # ADR-035 reserves for a verified logic failure.
        return _unverifiable(f"cited commit {sha}", owner, repo, sanitize_failure_detail(exc))
    if result.returncode == 0:
        # Validate response body: gh exits 0 for any 2xx, so an empty,
        # non-JSON, or wrong-object payload must not silently verify the
        # commit (issue #4951, PR #5011).
        body = result.stdout.strip()
        try:
            payload = json.loads(body) if body else None
        except (json.JSONDecodeError, ValueError):
            payload = None
        returned_sha = payload.get("sha") if isinstance(payload, dict) else None
        if not isinstance(returned_sha, str) or not returned_sha:
            return _unverifiable(
                f"cited commit {sha}",
                owner,
                repo,
                "gh returned 2xx but response body has no valid sha field",
            )
        if not returned_sha.startswith(sha):
            return _unverifiable(
                f"cited commit {sha}",
                owner,
                repo,
                f"gh returned sha {returned_sha!r} which does not match cited prefix",
            )
        return _CLAIM_VERIFIED

    detail = _probe_detail(result)
    if _COMMIT_ABSENT_SIGNATURE.search(detail):
        return ClaimCheck(failure=f"cited commit {sha} does not exist on {owner}/{repo}")
    return _unverifiable(f"cited commit {sha}", owner, repo, detail)


def _check_pr(owner: str, repo: str, number: int) -> ClaimCheck:
    """Probe one cited PR through the shared tri-state merge-state reader."""
    state: PrMergeState = read_pr_merge_state(owner, repo, number)
    if state.status is PrMergeStatus.MERGED:
        return _CLAIM_VERIFIED
    if state.status is PrMergeStatus.UNMERGED:
        observed = f" (state {state.state})" if state.state else ""
        return ClaimCheck(failure=f"cited PR #{number} is not merged on {owner}/{repo}{observed}")
    if state.status is PrMergeStatus.NOT_FOUND:
        return ClaimCheck(failure=f"cited PR #{number} does not exist on {owner}/{repo}")
    return ClaimCheck(
        probe_error=(f"could not verify cited PR #{number} on {owner}/{repo}: {state.detail}"),
        exit_code=state.exit_code,
    )


def verify_claims(claims: Claims, *, owner: str, repo: str) -> VerificationResult:
    """Probe each claim against the remote and return what it found.

    Each cited commit must resolve via the GitHub commits API; each cited PR
    must be merged. Results split three ways per claim (see
    :class:`ClaimCheck`), and both failure lists collect every claim rather
    than stopping at the first, so one close attempt surfaces every problem.
    """
    failures: list[str] = []
    probe_errors: list[str] = []
    probe_exit_code = 0

    checks = [_check_commit(owner, repo, sha) for sha in claims.commits]
    checks.extend(_check_pr(owner, repo, number) for number in claims.prs)
    for check in checks:
        if check.failure:
            failures.append(check.failure)
        if check.probe_error:
            probe_errors.append(check.probe_error)
            # Auth (4) outranks external (3); see VerificationResult.exit_code.
            probe_exit_code = max(probe_exit_code, check.exit_code)

    return VerificationResult(
        failures=tuple(failures),
        probe_errors=tuple(probe_errors),
        probe_exit_code=probe_exit_code,
    )


def _comment_base_dir() -> Path:
    """Return the base that relative comment paths resolve against.

    It only resolves relative paths. It is not an approved root: containment
    is the shared rule in ``is_allowed_body_file_path`` (issue #6667).
    """
    workspace = os.environ.get("GITHUB_WORKSPACE", "").strip()
    if workspace:
        return Path(workspace).expanduser().resolve()
    for parent in Path(__file__).resolve().parents:
        if (parent / ".git").exists():
            return parent
    return Path(__file__).resolve().parent


def _resolve_comment_file(comment_file: str, fmt: str) -> Path:
    base_dir = _comment_base_dir()
    raw_path = Path(comment_file)
    path = raw_path if raw_path.is_absolute() else base_dir / raw_path
    resolved = path.resolve()
    if not is_allowed_body_file_path(str(resolved)):
        write_skill_error(
            "Comment file must be under the repo root, a temp directory, "
            f"or the git dir: {comment_file}",
            2,
            error_type="InvalidParams",
            output_format=fmt,
            script_name="close_issue.py",
            extra={"issue": None},
        )
        raise SystemExit(2)
    if not resolved.is_file():
        write_skill_error(
            f"Comment file not found: {comment_file}",
            2,
            error_type="NotFound",
            output_format=fmt,
            script_name="close_issue.py",
            extra={"issue": None},
        )
        raise SystemExit(2)
    # The unresolved path goes to the reader, so a symlinked file is refused.
    return path


def _resolve_comment(comment: str, comment_file: str, fmt: str) -> str:
    """Return the closing comment body, reading the file when one is given.

    Exits with code 2 (config error) when the comment file is missing. Returns
    an empty string when no comment was requested.
    """
    if comment_file:
        path = _resolve_comment_file(comment_file, fmt)
        try:
            # The issue scripts keep the documented git-dir reply flow.
            return read_body_file_text(str(path), allow_git_dir=True)
        except (OSError, ValueError) as exc:
            write_skill_error(
                f"Failed to read comment file {comment_file}: {exc}",
                2,
                error_type="InvalidParams",
                output_format=fmt,
                script_name="close_issue.py",
                extra={"issue": None},
            )
            raise SystemExit(2) from exc
    return comment


def _write_subprocess_error(
    message: str, issue: int, fmt: str, *, not_found: bool = False, context: str = ""
) -> int:
    """Write the error envelope and pick the exit code from ``message``.

    ``context`` goes before the message and does not affect the code. Put
    repository names there: ``o/authentication-service`` reads like an auth
    failure.

    Returns:
        3 for a missing issue or an API failure, 4 for an auth failure.
    """
    if not_found:
        code = 3
        error_type = "NotFound"
    elif is_auth_failure_text(message):
        code = 4
        error_type = "AuthError"
    else:
        code = 3
        error_type = "ApiError"
    write_skill_error(
        context + message,
        code,
        error_type=error_type,
        output_format=fmt,
        script_name="close_issue.py",
        extra={"issue": issue},
    )
    return code


def _get_issue_state(owner: str, repo: str, issue: int, fmt: str) -> str:
    """Return the issue state from GitHub, lowercased."""
    result = subprocess.run(
        [
            "gh",
            "issue",
            "view",
            str(issue),
            "--repo",
            f"{owner}/{repo}",
            "--json",
            "state",
        ],
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
        check=False,
    )
    if result.returncode != 0:
        error_str = result.stderr.strip() or result.stdout.strip()
        code = _write_subprocess_error(
            f"Failed to get issue #{issue}: {error_str}",
            issue,
            fmt,
            not_found=("Could not resolve" in error_str or "not found" in error_str.lower()),
        )
        raise SystemExit(code)
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        write_skill_error(
            f"Failed to parse issue #{issue} state: {exc}",
            3,
            error_type="ApiError",
            output_format=fmt,
            script_name="close_issue.py",
            extra={"issue": issue},
        )
        raise SystemExit(3) from exc
    if not isinstance(payload, dict):
        return ""
    state = payload.get("state")
    return "" if state is None else str(state).lower()


def _post_comment(owner: str, repo: str, issue: int, body: str) -> str:
    """Post a closing comment via gh api.

    Returns:
        The error text, or "" on success.
    """
    payload = json.dumps({"body": body})
    try:
        result = subprocess.run(
            [
                "gh",
                "api",
                f"repos/{owner}/{repo}/issues/{issue}/comments",
                "-X",
                "POST",
                "--input",
                "-",
            ],
            input=payload,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        return f"Failed to post closing comment: {_failure_text(exc)}"
    if result.returncode == 0:
        return ""
    return f"Failed to post closing comment: {result.stderr.strip() or result.stdout.strip()}"


def comment_bodies(payload: object) -> list[str]:
    """Collect the comment texts from a paginated API reply.

    Returns:
        Every comment body, in reply order.
    """
    if isinstance(payload, dict):
        return comment_bodies(payload.get("comments"))
    if not isinstance(payload, list):
        return []
    bodies: list[str] = []
    for item in payload:
        if isinstance(item, list):
            bodies.extend(comment_bodies(item))
        elif isinstance(item, dict) and isinstance(item.get("body"), str):
            bodies.append(item["body"])
    return bodies


def _comment_exists(owner: str, repo: str, issue: int, body: str, fmt: str) -> bool:
    result = subprocess.run(
        [
            "gh",
            "api",
            f"repos/{owner}/{repo}/issues/{issue}/comments?per_page=100",
            "--paginate",
            "--slurp",
        ],
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
        check=False,
    )
    if result.returncode != 0:
        error_str = result.stderr.strip() or result.stdout.strip()
        code = _write_subprocess_error(
            f"Failed to inspect issue #{issue} comments: {error_str}",
            issue,
            fmt,
        )
        raise SystemExit(code)
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        write_skill_error(
            f"Failed to parse issue #{issue} comments: {exc}",
            3,
            error_type="ApiError",
            output_format=fmt,
            script_name="close_issue.py",
            extra={"issue": issue},
        )
        raise SystemExit(3) from exc
    return body in comment_bodies(payload)


def _close_issue(owner: str, repo: str, issue: int, reason: str) -> str:
    """Run gh issue close with the given reason.

    Returns:
        The error text, or "" on success.
    """
    result = subprocess.run(
        [
            "gh",
            "issue",
            "close",
            str(issue),
            "--repo",
            f"{owner}/{repo}",
            "--reason",
            reason,
        ],
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
        check=False,
    )
    if result.returncode == 0:
        return ""
    return result.stderr.strip() or result.stdout.strip() or f"gh exited {result.returncode}"


def _write_verification_error(
    claims: Claims, verification: VerificationResult, issue: int, fmt: str
) -> int:
    """Emit the claim-verification error envelope and return its exit code.

    Two headlines, because the two outcomes are different facts. The exit-1
    headline is kept verbatim from the original #2481 gate so anything that
    greps for it (and the operator note in
    `.serena/memories/github-skill/issue-comment-file-must-live-inside-the-repo.md`)
    keeps matching. The exit-3/4 headline is deliberately unlike it: it must
    never be mistaken for a statement about an artifact's state.
    """
    code = verification.exit_code
    if verification.probe_errors:
        headline = (
            "Could not verify closing comment claim(s) against GitHub; "
            "aborting close without judging them."
        )
        error_type = "AuthError" if code == 4 else "ApiError"
    else:
        headline = "Closing comment cites unverifiable artifact(s); aborting close."
        error_type = "VerificationFailed"

    details = "; ".join((*verification.probe_errors, *verification.failures))
    write_skill_error(
        f"{headline} {details}",
        code,
        error_type=error_type,
        output_format=fmt,
        script_name="close_issue.py",
        extra={
            "issue": issue,
            "claims": {
                "commits": list(claims.commits),
                "prs": list(claims.prs),
            },
            "failures": list(verification.failures),
            "probeErrors": list(verification.probe_errors),
        },
    )
    return code


# Native "duplicate of" link (issue #8277). It needs the GraphQL closeIssue
# mutation: gh 2.80.0 rejects "gh issue close --duplicate-of", and gh 2.108.0
# skips a closed issue.
_DUPLICATE_OF = "stateReason duplicateOf { id number repository { nameWithOwner } }"

_SOURCE_QUERY = f"""
query($owner: String!, $repo: String!, $number: Int!) {{
  repository(owner: $owner, name: $repo) {{
    issueOrPullRequest(number: $number) {{
      __typename
      ... on Issue {{ id {_DUPLICATE_OF} }}
    }}
  }}
}}
"""

_CLOSE_AS_DUPLICATE = f"""
mutation($issue: ID!, $duplicateOf: ID!) {{
  closeIssue(input: {{issueId: $issue, stateReason: DUPLICATE, duplicateIssueId: $duplicateOf}}) {{
    issue {{ state {_DUPLICATE_OF} }}
  }}
}}
"""


class Failure(NamedTuple):
    """A failed write: our own words, then the text that decides the exit code."""

    context: str
    message: str


class DuplicatePlan(NamedTuple):
    """The issue to mark, the canonical issue, and what GitHub holds now."""

    source_id: str
    target: Target
    current: str
    current_reason: str
    already_marked: bool


def _recorded_link(issue: dict) -> str:
    """Name the canonical issue GitHub recorded.

    Returns:
        ``owner/repo#N``, or "" when the issue has no duplicate link.
    """
    canonical = issue.get("duplicateOf")
    if not canonical:
        return ""
    return f"{canonical['repository']['nameWithOwner']}#{canonical['number']}"


def _is_duplicate_of(issue: dict, node_id: str) -> bool:
    """Check the close reason and the link that GitHub recorded.

    It compares node ids and not names, because the old name of a renamed
    repository still resolves to the same issue.

    Returns:
        True when both say the issue duplicates ``node_id``.
    """
    canonical = issue.get("duplicateOf") or {}
    return issue.get("stateReason") == "DUPLICATE" and canonical.get("id") == node_id


def _failure_text(exc: Exception) -> str:
    """Describe a failed ``gh`` call without the command text a timeout carries.

    Returns:
        One line for the error envelope.
    """
    if isinstance(exc, subprocess.TimeoutExpired):
        return f"gh timed out after {exc.timeout}s, so the result is unknown; it is safe to rerun"
    return str(exc)


def _resolve_duplicate(owner: str, repo: str, issue: int, duplicate_of: str) -> DuplicatePlan:
    """Resolve both issues without changing either.

    Returns:
        The plan for this close.

    Raises:
        UsageError: The target is malformed or the issue itself, or either
                number is a pull request.
        RuntimeError: GitHub did not answer, or an issue does not exist.
    """
    target = parse_target(duplicate_of, owner, repo)
    source_label = f"{owner}/{repo}#{issue}"
    data = query_or_not_found(
        _SOURCE_QUERY, {"owner": owner, "repo": repo, "number": issue}, source_label
    )
    source = (data.get("repository") or {}).get("issueOrPullRequest")
    if not source:
        message = f"GitHub returned no data for issue #{issue}"
        raise RuntimeError(message)
    if source["__typename"] != "Issue":
        message = f"{source_label} is a pull request, and only an issue can be a duplicate"
        raise UsageError(message)
    target = resolve_target(target)
    if target.node_id == source["id"]:
        message = "An issue cannot be a duplicate of itself"
        raise UsageError(message)
    return DuplicatePlan(
        source_id=source["id"],
        target=target,
        current=_recorded_link(source),
        current_reason=(source.get("stateReason") or "").replace("_", " ").lower(),
        already_marked=_is_duplicate_of(source, target.node_id),
    )


def _plan_duplicate(args: argparse.Namespace, owner: str, repo: str, fmt: str) -> DuplicatePlan:
    """Resolve ``--duplicate-of``, or write the error envelope and exit.

    Returns:
        The plan for this close.

    Raises:
        SystemExit: Code 1 for a bad target, 3 for a missing issue or an API
            failure, 4 for an auth failure.
    """
    issue: int = args.issue
    try:
        return _resolve_duplicate(owner, repo, issue, args.duplicate_of)
    except UsageError as exc:
        write_skill_error(
            str(exc),
            1,
            error_type="InvalidParams",
            output_format=fmt,
            script_name="close_issue.py",
            extra={"issue": issue},
        )
        raise SystemExit(1) from exc
    except (RuntimeError, subprocess.TimeoutExpired) as exc:
        not_found = isinstance(exc, IssueNotFoundError)
        message = str(exc) if not_found else f"Failed to read the issues: {_failure_text(exc)}"
        code = _write_subprocess_error(message, issue, fmt, not_found=not_found)
        raise SystemExit(code) from exc


def _close_as_duplicate(plan: DuplicatePlan) -> Failure | None:
    """Close the issue as a duplicate and check that GitHub recorded the link.

    Returns:
        The failure, or None on success.
    """
    variables = {"issue": plan.source_id, "duplicateOf": plan.target.node_id}
    try:
        data = gh_graphql(_CLOSE_AS_DUPLICATE, variables)
    except (RuntimeError, subprocess.TimeoutExpired) as exc:
        return Failure("", _failure_text(exc))
    issue = (data.get("closeIssue") or {}).get("issue") or {}
    if issue.get("state") == "CLOSED" and _is_duplicate_of(issue, plan.target.node_id):
        return None
    context = (
        f"GitHub did not record it (state {issue.get('state')}, "
        f"reason {issue.get('stateReason')}, duplicateOf {_recorded_link(issue) or 'none'})"
    )
    return Failure(context, "")


def _reason_data(
    args: argparse.Namespace, duplicate: DuplicatePlan | None
) -> dict[str, str | None]:
    """Build the close-reason fields of a success envelope.

    Returns:
        ``reason``, plus the duplicate link fields when there is a plan.
    """
    if duplicate is None:
        return {"reason": args.reason}
    return {
        "reason": "duplicate",
        "duplicateOf": duplicate.target.label,
        "previousDuplicateOf": duplicate.current or None,
        "previousReason": duplicate.current_reason or None,
    }


def _close_and_comment(
    args: argparse.Namespace,
    owner: str,
    repo: str,
    comment: str,
    duplicate: DuplicatePlan | None,
) -> Failure | None:
    """Close or mark the issue, then post ``comment`` unless it is empty.

    A failure names the reason and link that the mark replaces, because a
    rerun reads only the new ones.

    Returns:
        The failure, or None on success.
    """
    landed = ""
    if duplicate:
        link = (
            f"as a duplicate of {duplicate.target.label} "
            f"(previousReason {duplicate.current_reason or 'none'}, "
            f"previousDuplicateOf {duplicate.current or 'none'})"
        )
        failure = _close_as_duplicate(duplicate)
        if failure:
            attempt = f"Failed to mark {owner}/{repo}#{args.issue} {link}: "
            return failure._replace(context=attempt + failure.context)
        landed = f"Marked {link}. "
    else:
        error_str = _close_issue(owner, repo, args.issue, args.reason)
        if error_str:
            return Failure(f"Failed to close issue #{args.issue}: ", error_str)
    error_str = _post_comment(owner, repo, args.issue, comment) if comment else ""
    return Failure(landed, error_str) if error_str else None


def _report_already_closed(
    args: argparse.Namespace,
    owner: str,
    repo: str,
    body: str,
    duplicate: DuplicatePlan | None,
) -> int:
    """Handle an already closed issue: post a missing comment, or plan it under --dry-run."""
    fmt = get_output_format(args.output_format)
    issue: int = args.issue
    commented = False
    comment_already_present = False
    would_comment = False
    if body and body.strip():
        comment_already_present = _comment_exists(owner, repo, issue, body, fmt)
        if not comment_already_present and args.dry_run:
            would_comment = True
        elif not comment_already_present:
            error_str = _post_comment(owner, repo, issue, body)
            if error_str:
                return _write_subprocess_error(error_str, issue, fmt)
            commented = True
    data = {
        "issue": issue,
        "owner": owner,
        "repo": repo,
        "state": "closed",
        **_reason_data(args, duplicate),
        "commented": commented,
        "commentAlreadyPresent": comment_already_present,
        "action": "already_closed",
    }
    if args.dry_run:
        data["dryRun"] = True
        data["wouldComment"] = would_comment
    write_skill_output(
        data,
        output_format=fmt,
        human_summary=f"Issue #{issue} is already closed",
        status="PASS",
        script_name="close_issue.py",
    )
    return 0


def _report_dry_run_close(
    args: argparse.Namespace,
    owner: str,
    repo: str,
    state: str,
    *,
    would_comment: bool,
    duplicate: DuplicatePlan | None,
) -> int:
    """Report the close that would happen; nothing is closed or commented."""
    already_closed = state == "closed"
    verb = "mark" if already_closed else "close"
    write_skill_output(
        {
            "issue": args.issue,
            "owner": owner,
            "repo": repo,
            "state": state,
            **_reason_data(args, duplicate),
            "commented": False,
            "wouldComment": would_comment,
            "dryRun": True,
            "action": "would_mark_duplicate" if already_closed else "would_close",
        },
        output_format=get_output_format(args.output_format),
        human_summary=f"Dry run: would {verb} issue #{args.issue}; nothing changed",
        status="PASS",
        script_name="close_issue.py",
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    fmt = get_output_format(args.output_format)
    body = _resolve_comment(args.comment, args.comment_file, fmt)

    assert_gh_authenticated()
    resolved = resolve_repo_params(args.owner, args.repo)
    owner, repo = resolved.owner, resolved.repo
    issue: int = args.issue

    state = _get_issue_state(owner, repo, issue, fmt)
    duplicate = _plan_duplicate(args, owner, repo, fmt) if args.duplicate_of is not None else None
    if state == "closed" and (duplicate is None or duplicate.already_marked):
        return _report_already_closed(args, owner, repo, body, duplicate)

    # A closed issue that gets a new duplicate link often has the closing
    # comment already, so look before posting it again.
    needs_comment = bool(body and body.strip()) and not (
        state == "closed" and _comment_exists(owner, repo, issue, body, fmt)
    )

    # Verify any cited commit / PR claims BEFORE we run the close; a bad
    # claim aborts the entire operation so the bot cannot post "resolved by
    # commit X" when X does not exist (issue #2481). An unverifiable claim
    # aborts it too, under a different exit code and a message that does not
    # pretend to know the artifact's state (issue #4951).
    if args.verify_claims and body and body.strip():
        claims = extract_claims(body)
        verification = verify_claims(claims, owner=owner, repo=repo)
        if verification.blocked:
            return _write_verification_error(claims, verification, issue, fmt)

    if args.dry_run:
        return _report_dry_run_close(
            args, owner, repo, state, would_comment=needs_comment, duplicate=duplicate
        )

    failure = _close_and_comment(args, owner, repo, body if needs_comment else "", duplicate)
    if failure:
        return _write_subprocess_error(failure.message, issue, fmt, context=failure.context)

    data = {
        "issue": issue,
        "owner": owner,
        "repo": repo,
        "state": "closed",
        **_reason_data(args, duplicate),
        "commented": needs_comment,
        "action": "marked_duplicate" if state == "closed" else "closed",
    }
    write_skill_output(
        data,
        output_format=fmt,
        human_summary=(
            f"Marked closed issue #{issue} as '{data['reason']}'"
            if state == "closed"
            else f"Closed issue #{issue} as '{data['reason']}'"
        ),
        status="PASS",
        script_name="close_issue.py",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
