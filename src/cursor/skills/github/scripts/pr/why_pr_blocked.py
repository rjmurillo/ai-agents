#!/usr/bin/env python3
# mypy: disable-error-code="no-any-return,type-arg", follow-imports=skip
# taste-lint: ignore file-size, standalone plugin script keeps one portable entry point.
# taste-lint: ignore complexity, main maps independent gate states to exit classes.
"""Diagnose why a PR is blocked from merging.

Cross-references the base branch ruleset against the PR's actual status check
rollup and unresolved review threads to produce a discriminated cause list:
MISSING checks, FAILING checks, unresolved threads, and a review requesting
changes. A CHANGES_REQUESTED review decision counts only when the base branch
has a ruleset rule of type pull_request. That is this script's policy: it
does not assert what GitHub enforces without such a rule. Classic branch
protection is not visible to the rules endpoint, so it is not read.

When nothing is missing, nothing is failing, no thread is unresolved, and no
enforced review requests changes, the script says so explicitly, because that
is the signal that the PR is actually mergeable regardless of mergeStateStatus.
(GitHub reports BLOCKED even for PRs that merge cleanly on the first call --
refs issue #4393.)

Exit codes (ADR-035):
    0 - No blocking cause found (PR may be mergeable)
    1 - Blocking cause found (missing, failing, pending, unresolved threads, or an
        enforced review requesting changes)
    2 - Config or usage error (such as an unsafe --base-branch)
    3 - API error, or the PR was not found (``Error.Type`` NotFound)
"""

from __future__ import annotations

import argparse
import os
import sys
from typing import NamedTuple

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from skill_bootstrap import ensure_plugin_paths

ensure_plugin_paths(__file__)

from github_core.api import (
    assert_gh_authenticated,
    gh_graphql,
    resolve_repo_params,
)
from github_core.bot_config import get_bot_authors
from github_core.branch_rules import (
    branch_rules_endpoint,
    fetch_branch_rules,
    required_contexts_from_rules,
    rules_require_pull_request,
)
from github_core.checks_rollup import (
    MISSING_GRACE_SECONDS,
    current_run_keys,
    extract_workflow_run_number,
    find_missing_required,
    missing_checks_queued,
    partition_rows_by_run,
)
from github_core.not_found import is_pr_not_found
from github_core.output import (
    add_output_format_arg,
    get_output_format,
    write_skill_error,
    write_skill_output,
)

# ---------------------------------------------------------------------------
# GraphQL query: PR status + unresolved threads
# ---------------------------------------------------------------------------

_PR_QUERY = """\
query($owner: String!, $repo: String!, $number: Int!) {
    repository(owner: $owner, name: $repo) {
        pullRequest(number: $number) {
            number
            baseRefName
            mergeStateStatus
            reviewDecision
            headRefOid
            latestOpinionatedReviews(first: 100) {
                nodes {
                    fullDatabaseId
                    state
                    author {
                        __typename
                        login
                    }
                    commit {
                        oid
                    }
                }
            }
            commits(last: 1) {
                nodes {
                    commit {
                        oid
                        committedDate
                        statusCheckRollup {
                            state
                            contexts(first: 100) {
                                pageInfo {
                                    hasNextPage
                                    endCursor
                                }
                                nodes {
                                    ... on CheckRun {
                                        __typename
                                        name
                                        status
                                        conclusion
                                        detailsUrl
                                        checkSuite {
                                            workflowRun {
                                                databaseId
                                                runAttempt
                                                event
                                            }
                                        }
                                        isRequired(pullRequestNumber: $number)
                                    }
                                    ... on StatusContext {
                                        __typename
                                        context
                                        state
                                        isRequired(pullRequestNumber: $number)
                                    }
                                }
                            }
                        }
                    }
                }
            }
            reviewThreads(first: 100) {
                pageInfo {
                    hasNextPage
                    endCursor
                }
                nodes {
                    isResolved
                    isOutdated
                }
            }
        }
    }
}"""

_CONTEXTS_PAGE_QUERY = """\
query(
    $owner: String!,
    $repo: String!,
    $oid: GitObjectID!,
    $number: Int!,
    $cursor: String!
) {
    repository(owner: $owner, name: $repo) {
        object(oid: $oid) {
            ... on Commit {
                statusCheckRollup {
                    contexts(first: 100, after: $cursor) {
                        pageInfo {
                            hasNextPage
                            endCursor
                        }
                        nodes {
                            ... on CheckRun {
                                __typename
                                name
                                status
                                conclusion
                                detailsUrl
                                checkSuite {
                                    workflowRun {
                                        databaseId
                                        runAttempt
                                        event
                                    }
                                }
                                isRequired(pullRequestNumber: $number)
                            }
                            ... on StatusContext {
                                __typename
                                context
                                state
                                isRequired(pullRequestNumber: $number)
                            }
                        }
                    }
                }
            }
        }
    }
}"""

_THREADS_PAGE_QUERY = """\
query($owner: String!, $repo: String!, $number: Int!, $cursor: String!) {
    repository(owner: $owner, name: $repo) {
        pullRequest(number: $number) {
            reviewThreads(first: 100, after: $cursor) {
                pageInfo {
                    hasNextPage
                    endCursor
                }
                nodes {
                    isResolved
                    isOutdated
                }
            }
        }
    }
}"""

_MAX_PAGES = 100

_CHANGES_REQUESTED = "CHANGES_REQUESTED"

# Passing conclusions per get_pr_checks.py semantics.
_PASSING_CONCLUSIONS = {"SUCCESS", "NEUTRAL", "SKIPPED"}
_PASSING_STATES = {"SUCCESS"}


def _is_passing_check(node: dict) -> bool:
    typename = node.get("__typename")
    if typename == "CheckRun":
        return node.get("conclusion", "") in _PASSING_CONCLUSIONS
    if typename == "StatusContext":
        return node.get("state", "") in _PASSING_STATES
    return False


def _is_failing_check(node: dict) -> bool:
    typename = node.get("__typename")
    if typename == "CheckRun":
        status = node.get("status", "")
        conclusion = node.get("conclusion", "")
        if status in {"QUEUED", "IN_PROGRESS", "WAITING", "PENDING", "REQUESTED"}:
            return False
        return conclusion not in _PASSING_CONCLUSIONS and bool(conclusion)
    if typename == "StatusContext":
        return node.get("state", "") in {"FAILURE", "ERROR"}
    return False


def _is_pending_check(node: dict) -> bool:
    typename = node.get("__typename")
    if typename == "CheckRun":
        return node.get("status", "") in {
            "QUEUED",
            "IN_PROGRESS",
            "WAITING",
            "PENDING",
            "REQUESTED",
        }
    if typename == "StatusContext":
        return node.get("state", "") in {"PENDING", "EXPECTED"}
    return False


def _check_name(node: dict) -> str:
    if node.get("__typename") == "CheckRun":
        return node.get("name", "")
    return node.get("context", "")


def _workflow_key(node: dict) -> tuple[int, int] | None:
    if node.get("__typename") != "CheckRun":
        return None
    workflow_run = (node.get("checkSuite") or {}).get("workflowRun") or {}
    run_number = workflow_run.get("databaseId")
    if run_number is None:
        run_number = extract_workflow_run_number(node.get("detailsUrl"))
    if run_number is None:
        return None
    attempt = workflow_run.get("runAttempt")
    return int(run_number), int(attempt) if attempt is not None else 1


def _classify_rows(nodes: list[dict]) -> str:
    if any(_is_failing_check(node) for node in nodes):
        return "failing"
    if any(_is_pending_check(node) for node in nodes):
        return "pending"
    if nodes and all(_is_passing_check(node) for node in nodes):
        return "passing"
    return "unknown"


def _most_blocking_state(states: list[str]) -> str:
    for state in ("failing", "pending", "unknown", "passing"):
        if state in states:
            return state
    return "unknown"


def _workflow_event(node: dict) -> str | None:
    workflow_run = (node.get("checkSuite") or {}).get("workflowRun") or {}
    return workflow_run.get("event")


class _RunCandidate(NamedTuple):
    """One workflow attempt's verdict for a check name."""

    key: tuple[int, int] | None
    event: str | None
    state: str
    required: bool


def _same_name_verdict(nodes: list[dict]) -> tuple[str, list[dict]]:
    """Return the current state for one required-check name and its blockers.

    The newest run of each triggering event is current, because the ruleset
    evaluates the ``pull_request`` and ``push`` runs of one head SHA. The
    worst state across current runs decides. The second value lists the
    current runs that are not passing, so a caller can name which run to rerun.
    """
    check_runs = [node for node in nodes if node.get("__typename") == "CheckRun"]
    if not check_runs:
        return _classify_rows(nodes), []

    prepared = []
    for node in check_runs:
        run_key = _workflow_key(node)
        prepared.append(
            {
                **node,
                "_workflow_run_id": run_key[0] if run_key else None,
                "_workflow_run_attempt": run_key[1] if run_key else None,
            }
        )

    candidates = [
        _RunCandidate(
            key=_workflow_key(group[0]),
            event=_workflow_event(group[0]),
            state=_classify_rows(group),
            required=any(node.get("isRequired") for node in group),
        )
        for group in partition_rows_by_run(
            prepared,
            "detailsUrl",
            "_workflow_run_id",
            "_workflow_run_attempt",
        )
    ]
    if any(candidate.required for candidate in candidates):
        candidates = [candidate for candidate in candidates if candidate.required]
    unknown_states = [candidate.state for candidate in candidates if candidate.key is None]
    known = [(candidate.key, candidate) for candidate in candidates if candidate.key is not None]
    if not known:
        return _most_blocking_state(unknown_states), []

    current_keys = current_run_keys([(key, candidate.event) for key, candidate in known])
    current = [(key, candidate) for key, candidate in known if key in current_keys]
    state = _most_blocking_state([candidate.state for _, candidate in current] + unknown_states)
    blocking_runs = [
        {
            "RunId": key[0],
            "Attempt": key[1],
            "Event": candidate.event,
            "State": candidate.state,
        }
        for key, candidate in current
        if candidate.state != "passing"
    ]
    return state, blocking_runs


def _fetch_remaining_contexts(
    owner: str,
    repo: str,
    pr_number: int,
    oid: str,
    page_info: dict,
) -> tuple[list[dict], bool]:
    nodes: list[dict] = []
    seen_cursors: set[str] = set()
    for _ in range(_MAX_PAGES):
        if not page_info.get("hasNextPage"):
            return nodes, True
        cursor = page_info.get("endCursor")
        if not cursor or cursor in seen_cursors or not oid:
            return nodes, False
        seen_cursors.add(cursor)
        data = gh_graphql(
            _CONTEXTS_PAGE_QUERY,
            {
                "owner": owner,
                "repo": repo,
                "oid": oid,
                "number": pr_number,
                "cursor": cursor,
            },
        )
        repository = data.get("repository")
        commit_obj = repository.get("object") if isinstance(repository, dict) else None
        rollup = commit_obj.get("statusCheckRollup") if isinstance(commit_obj, dict) else None
        contexts = rollup.get("contexts") if isinstance(rollup, dict) else None
        if not isinstance(contexts, dict) or "pageInfo" not in contexts:
            return nodes, False
        nodes.extend(contexts.get("nodes") or [])
        page_info = contexts.get("pageInfo") or {}
    return nodes, not page_info.get("hasNextPage")


def _fetch_remaining_threads(
    owner: str,
    repo: str,
    pr_number: int,
    page_info: dict,
) -> tuple[list[dict], bool]:
    nodes: list[dict] = []
    seen_cursors: set[str] = set()
    for _ in range(_MAX_PAGES):
        if not page_info.get("hasNextPage"):
            return nodes, True
        cursor = page_info.get("endCursor")
        if not cursor or cursor in seen_cursors:
            return nodes, False
        seen_cursors.add(cursor)
        data = gh_graphql(
            _THREADS_PAGE_QUERY,
            {
                "owner": owner,
                "repo": repo,
                "number": pr_number,
                "cursor": cursor,
            },
        )
        repository = data.get("repository")
        pr = repository.get("pullRequest") if isinstance(repository, dict) else None
        threads = pr.get("reviewThreads") if isinstance(pr, dict) else None
        if not isinstance(threads, dict) or "pageInfo" not in threads:
            return nodes, False
        nodes.extend(threads.get("nodes") or [])
        page_info = threads.get("pageInfo") or {}
    return nodes, not page_info.get("hasNextPage")


_SHORT_SHA = 10


def change_request_reviews(pr: dict) -> list[dict]:
    """Return each review in a pull request payload that still requests changes.

    ``latestOpinionatedReviews`` holds the latest approving, change-requesting or
    dismissed review of each reviewer. A later ``COMMENTED`` review does not
    replace a change request, because on GitHub it does not clear one.
    ``IsStale`` is None when the payload lacks the head or the review commit.
    ``Author`` carries the ``[bot]`` suffix that the REST API gives a bot.
    ``IsBot`` is also true for a machine account that ``bot-authors.yml`` lists,
    the rule ``detect_stale_bot_review.py`` applies.

    Returns:
        One entry per review, in the order GitHub lists them.
    """
    head = pr.get("headRefOid")
    nodes = (pr.get("latestOpinionatedReviews") or {}).get("nodes") or []
    machine_accounts = {name.lower() for name in get_bot_authors()}
    reviews = []
    for node in nodes:
        if not node or node.get("state") != "CHANGES_REQUESTED":
            continue
        author = node.get("author") or {}
        is_app = author.get("__typename") == "Bot"
        login = author.get("login") or "ghost"
        commit = (node.get("commit") or {}).get("oid")
        review_id = node.get("fullDatabaseId")
        reviews.append(
            {
                "Author": f"{login}[bot]" if is_app else login,
                "IsBot": is_app or login.lower() in machine_accounts,
                "ReviewId": int(review_id) if review_id else None,
                "Commit": commit,
                "IsStale": commit != head if commit and head else None,
            }
        )
    return reviews


_STALENESS = {
    True: "stale: head moved past it",
    False: "fresh: on the current head",
    None: "stale or fresh unknown",
}


def describe_change_requests(reviews: list[dict]) -> str:
    """Name each review by author, id, commit and staleness.

    Returns:
        One clause per review, joined by semicolons. Empty when there is none.
    """
    return "; ".join(
        f"{review['Author']} review {review['ReviewId'] or '<no id>'} "
        f"on {(review['Commit'] or '')[:_SHORT_SHA] or '<no commit>'} "
        f"({_STALENESS[review['IsStale']]})"
        for review in reviews
    )


def fetch_pr_data(owner: str, repo: str, pr_number: int) -> dict:
    """Fetch PR status checks and review threads via GraphQL."""
    try:
        data = gh_graphql(
            _PR_QUERY,
            {"owner": owner, "repo": repo, "number": pr_number},
        )
    except RuntimeError as exc:
        msg = str(exc)
        if is_pr_not_found(msg):
            return {"Error": "NotFound", "Message": f"PR #{pr_number} not found"}
        return {"Error": "ApiError", "Message": f"GraphQL failed: {msg}"}

    pr = (data.get("repository") or {}).get("pullRequest")
    if pr is None:
        return {"Error": "NotFound", "Message": "PR not found in response"}

    commits = (pr.get("commits") or {}).get("nodes") or []
    rollup_nodes: list[dict] = []
    overall_state = "UNKNOWN"
    head_committed_at = None
    if commits:
        commit_obj = commits[0].get("commit") or {}
        head_committed_at = commit_obj.get("committedDate")
        rollup = commit_obj.get("statusCheckRollup") or {}
        overall_state = rollup.get("state", "UNKNOWN")
        contexts = rollup.get("contexts") or {}
        rollup_nodes = list(contexts.get("nodes") or [])
        try:
            extra_nodes, complete = _fetch_remaining_contexts(
                owner,
                repo,
                pr_number,
                commit_obj.get("oid", ""),
                contexts.get("pageInfo") or {},
            )
        except RuntimeError as exc:
            return {"Error": "ApiError", "Message": f"GraphQL failed: {exc}"}
        if not complete:
            return {
                "Error": "ApiError",
                "Message": "Status-check pagination did not complete",
            }
        rollup_nodes.extend(extra_nodes)

    threads = pr.get("reviewThreads") or {}
    thread_nodes = list(threads.get("nodes") or [])
    try:
        extra_threads, complete = _fetch_remaining_threads(
            owner,
            repo,
            pr_number,
            threads.get("pageInfo") or {},
        )
    except RuntimeError as exc:
        return {"Error": "ApiError", "Message": f"GraphQL failed: {exc}"}
    if not complete:
        return {
            "Error": "ApiError",
            "Message": "Review-thread pagination did not complete",
        }
    thread_nodes.extend(extra_threads)

    return {
        "BaseBranch": pr.get("baseRefName"),
        "MergeStateStatus": pr.get("mergeStateStatus"),
        "ReviewDecision": pr.get("reviewDecision"),
        "ChangesRequestedReviews": change_request_reviews(pr),
        "OverallState": overall_state,
        "HeadCommittedAt": head_committed_at,
        "CheckNodes": rollup_nodes,
        "ThreadNodes": thread_nodes,
    }


def diagnose(
    pr_data: dict,
    ruleset_contexts: list[str] | None,
    missing_grace_seconds: int = MISSING_GRACE_SECONDS,
    pull_request_rule: bool | None = None,
) -> dict:
    """Compute the blocker diagnosis dict from raw PR data.

    Groups check nodes by name and workflow run. Same-run failures win. The
    latest identified workflow run of each triggering event is current, and
    the worst state across current runs determines the result.

    ``MissingRequired`` lists every required check absent from the rollup.
    Inside the grace window after the head commit they also appear under
    ``QueuedRequired`` (the workflow may not have created them yet); past it,
    or when the head age is unknown, they appear under ``AbsentRequired``.
    Refs issue #6389.

    ``ChangesRequestedBlocking`` is True only when the review decision is
    ``CHANGES_REQUESTED`` and ``pull_request_rule`` is True. The decision
    alone proves no enforced review rule, so by policy None (unknown)
    and False never count it. ``ChangesRequestedBlocking`` is therefore False
    both when no ``pull_request`` rule exists and when the rules were not read.
    ``RulesetContextsAvailable`` tells the two apart: False means the rules were
    not read, so a False ``ChangesRequestedBlocking`` is unknown, not a verdict.
    ``main`` also passes None when ``--base-branch`` names a branch other than
    the PR base: those rules feed the required checks only. ``main`` reports
    the branch it read as ``RulesBranch``, so a caller compares it with
    ``BaseBranch`` to learn that the review rule is unknown.
    """
    nodes = pr_data.get("CheckNodes") or []

    nodes_by_name: dict[str, list[dict]] = {}
    required_names: set[str] = set()

    for node in nodes:
        name = _check_name(node)
        nodes_by_name.setdefault(name, []).append(node)
        if node.get("isRequired"):
            required_names.add(name)

    verdicts_by_name = {
        name: _same_name_verdict(name_nodes)
        for name, name_nodes in nodes_by_name.items()
        if name in required_names
    }
    states_by_name = {name: state for name, (state, _) in verdicts_by_name.items()}
    blocking_runs = {
        name: runs
        for name, (state, runs) in verdicts_by_name.items()
        if runs and state in {"failing", "pending", "unknown"}
    }
    failing_required = sorted(name for name, state in states_by_name.items() if state == "failing")
    pending_required = sorted(name for name, state in states_by_name.items() if state == "pending")
    indeterminate_required = sorted(
        name for name, state in states_by_name.items() if state == "unknown"
    )

    reported_names = required_names
    missing_required: list[str] = []
    if ruleset_contexts is not None:
        missing_required = find_missing_required(ruleset_contexts, reported_names)

    head_committed_at = pr_data.get("HeadCommittedAt")
    is_queued = bool(missing_required) and missing_checks_queued(
        head_committed_at, missing_grace_seconds
    )
    queued_required = list(missing_required) if is_queued else []
    absent_required = [] if is_queued else list(missing_required)

    thread_nodes = pr_data.get("ThreadNodes") or []
    unresolved_count = sum(
        1 for t in thread_nodes if not t.get("isResolved") and not t.get("isOutdated")
    )

    review_decision = pr_data.get("ReviewDecision") or None

    return {
        "MissingRequired": missing_required,
        "QueuedRequired": queued_required,
        "AbsentRequired": absent_required,
        "HeadCommittedAt": head_committed_at,
        "FailingRequired": failing_required,
        "PendingRequired": pending_required,
        "IndeterminateRequired": indeterminate_required,
        "BlockingRuns": blocking_runs,
        "UnresolvedThreads": unresolved_count,
        "BaseBranch": pr_data.get("BaseBranch"),
        "OverallState": pr_data.get("OverallState", "UNKNOWN"),
        "MergeStateStatus": pr_data.get("MergeStateStatus"),
        "RulesetContextsAvailable": ruleset_contexts is not None,
        "ReviewDecision": review_decision,
        "ChangesRequestedReviews": pr_data.get("ChangesRequestedReviews") or [],
        "ChangesRequestedBlocking": (
            review_decision == _CHANGES_REQUESTED and pull_request_rule is True
        ),
    }


def _rerun_hint(blocking_runs: dict[str, list[dict]]) -> str:
    """Name each blocking run and its event so the caller knows what to rerun."""
    targets = [
        f"{name} (run {run['RunId']}, {run['Event'] or 'unknown event'})"
        for name, runs in sorted(blocking_runs.items())
        for run in runs
    ]
    return f"Rerun: {'; '.join(targets)}" if targets else ""


_HELP_EPILOG = """\
examples:
  %(prog)s --pull-request 123
  %(prog)s --pull-request 123 --base-branch main --output-format json

exit codes:
  0  no blocking cause found (PR may be mergeable)
  1  blocking cause found (missing, failing, pending, unresolved threads, or an
     enforced review requesting changes)
  2  config or usage error (such as an unsafe --base-branch)
  3  API error, or the PR was not found (Error.Type NotFound)
  4  not authenticated with gh
"""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Diagnose why a PR is blocked from merging.",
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
        "--base-branch",
        default=None,
        help="Base branch to read the ruleset from (default: PR base branch). "
        "Pass empty string to skip ruleset fetch. The review decision is judged "
        "only against the PR base branch: a different branch here leaves the "
        "review rule unknown.",
    )
    parser.add_argument(
        "--missing-grace-seconds",
        type=int,
        default=MISSING_GRACE_SECONDS,
        help="Seconds after the head commit during which a required check absent "
        "from the rollup is reported as queued, not never reported "
        f"(default: {MISSING_GRACE_SECONDS}). 0 reports every absent check as never reported.",
    )
    add_output_format_arg(parser)
    return parser


def _missing_summary_parts(absent: list[str], queued: list[str]) -> list[str]:
    """Return summary fragments that keep queued and absent checks apart."""
    parts = []
    if absent:
        parts.append(
            f"{len(absent)} missing required check(s) "
            "(recovery: close and reopen the PR; see fix-ci.md, "
            "'Required check never reported')"
        )
    if queued:
        parts.append(
            f"{len(queued)} queued required check(s) not yet reported "
            "(the head commit is inside the grace window; wait before closing and reopening)"
        )
    return parts


def _unblocked_review_note(
    result: dict, pull_request_rule: bool | None, rules_branch: str = ""
) -> str:
    """Explain a CHANGES_REQUESTED decision that was not counted as a blocker.

    ``rules_branch`` is the branch whose rules were read, or "" when none were.
    """
    if result["ReviewDecision"] != _CHANGES_REQUESTED or result["ChangesRequestedBlocking"]:
        return ""
    prefix = f" Review decision is {_CHANGES_REQUESTED} but not counted: "
    if pull_request_rule is False:
        return (
            f"{prefix}no pull_request ruleset rule on the base branch "
            "(classic branch protection is not read)."
        )
    pr_base = result["BaseBranch"] or ""
    if rules_branch and rules_branch != pr_base:
        return (
            f"{prefix}rules were read from {rules_branch!r} (--base-branch), not the "
            f"PR base branch {pr_base or 'unknown'!r}, so the review rule is unknown."
        )
    # Otherwise pull_request_rule is None because no rules were read.
    return f"{prefix}base branch rules were not read."


def _review_rule(rules: list, rules_branch: str, pr_base: str) -> bool | None:
    """Return whether the PR base branch enforces reviews, or None when unknown.

    The review decision belongs to the PR base branch. Rules read from another
    branch (``--base-branch``) say nothing about it, so the answer is unknown.
    """
    if rules_branch != pr_base:
        return None
    return rules_require_pull_request(rules)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    assert_gh_authenticated()

    resolved = resolve_repo_params(args.owner, args.repo)
    owner = resolved.owner
    repo = resolved.repo

    fmt = get_output_format(args.output_format)

    pr_data = fetch_pr_data(owner, repo, args.pull_request)

    if pr_data.get("Error") == "NotFound":
        write_skill_error(
            pr_data["Message"],
            3,
            error_type="NotFound",
            output_format=fmt,
            script_name="why_pr_blocked.py",
            extra={"Number": args.pull_request},
        )
        return 3

    if pr_data.get("Error") == "ApiError":
        write_skill_error(
            pr_data["Message"],
            3,
            error_type="ApiError",
            output_format=fmt,
            script_name="why_pr_blocked.py",
            extra={"Number": args.pull_request},
        )
        return 3

    pr_base = str(pr_data.get("BaseBranch") or "")
    base_branch = args.base_branch.strip() if args.base_branch is not None else pr_base
    if base_branch and branch_rules_endpoint(owner, repo, base_branch) is None:
        write_skill_error(
            f"Invalid base branch {base_branch!r}: empty, '.' or '..' path segment",
            2,
            error_type="InvalidParams",
            output_format=fmt,
            script_name="why_pr_blocked.py",
            extra={"Number": args.pull_request},
        )
        return 2

    rules = fetch_branch_rules(owner, repo, base_branch) if base_branch else None

    if base_branch and rules is None:
        write_skill_error(
            f"Failed to read required checks for base branch {base_branch!r}",
            3,
            error_type="ApiError",
            output_format=fmt,
            script_name="why_pr_blocked.py",
            extra={"Number": args.pull_request},
        )
        return 3

    ruleset_contexts: list[str] | None = None
    pull_request_rule: bool | None = None
    if rules is not None:
        ruleset_contexts = required_contexts_from_rules(rules)
        pull_request_rule = _review_rule(rules, base_branch, pr_base)

    result = diagnose(pr_data, ruleset_contexts, args.missing_grace_seconds, pull_request_rule)

    missing = result["MissingRequired"]
    failing = result["FailingRequired"]
    pending = result["PendingRequired"]
    indeterminate = result["IndeterminateRequired"]
    blocking_runs = result["BlockingRuns"]
    unresolved = result["UnresolvedThreads"]

    has_hard_blocker = bool(
        missing
        or failing
        or indeterminate
        or unresolved
        or result["ChangesRequestedBlocking"]
        or result["MergeStateStatus"] == "DIRTY"
    )
    has_blocker = has_hard_blocker or bool(pending)
    number = args.pull_request

    if not has_blocker:
        summary = (
            f"PR #{number}: no blocking cause found "
            "(no missing, failing, pending, or indeterminate required checks; "
            "no unresolved threads; no review requesting changes under a pull_request "
            "ruleset rule). "
            "PR may be mergeable regardless of mergeStateStatus."
            f"{_unblocked_review_note(result, pull_request_rule, base_branch)}"
        )
        status = "PASS"
    else:
        parts = []
        parts.extend(_missing_summary_parts(result["AbsentRequired"], result["QueuedRequired"]))
        if failing:
            parts.append(f"{len(failing)} failing required check(s)")
        if pending:
            parts.append(f"{len(pending)} pending required check(s)")
        if indeterminate:
            parts.append(f"{len(indeterminate)} indeterminate required check(s)")
        if unresolved:
            parts.append(f"{unresolved} unresolved review thread(s)")
        if result["ChangesRequestedBlocking"]:
            named = describe_change_requests(result["ChangesRequestedReviews"])
            parts.append(
                f"a review requesting changes{': ' if named else ''}{named} (it clears when that reviewer approves "
                "or a human dismisses it; detect_stale_bot_review.py classifies a bot "
                "review and never dismisses)"
            )
        if result["MergeStateStatus"] == "DIRTY":
            parts.append("merge conflicts")
        summary = f"PR #{number} blocked: {', '.join(parts)}"
        hint = _rerun_hint(blocking_runs)
        if hint:
            summary = f"{summary}. {hint}"
        note = _unblocked_review_note(result, pull_request_rule, base_branch)
        if note:
            summary = f"{summary}.{note}"
        status = "FAIL"

    output = {
        "Number": number,
        "Owner": owner,
        "Repo": repo,
        "BaseBranch": result["BaseBranch"],
        # The branch whose rules were read, "" when none were. The review
        # verdict holds only when this equals BaseBranch.
        "RulesBranch": base_branch,
        "MergeStateStatus": result["MergeStateStatus"],
        "OverallState": result["OverallState"],
        "MissingRequired": missing,
        "QueuedRequired": result["QueuedRequired"],
        "AbsentRequired": result["AbsentRequired"],
        "HeadCommittedAt": result["HeadCommittedAt"],
        "FailingRequired": failing,
        "PendingRequired": pending,
        "IndeterminateRequired": indeterminate,
        "BlockingRuns": blocking_runs,
        "UnresolvedThreads": unresolved,
        "HasBlocker": has_blocker,
        "RulesetContextsAvailable": result["RulesetContextsAvailable"],
        "ReviewDecision": result["ReviewDecision"],
        "ChangesRequestedBlocking": result["ChangesRequestedBlocking"],
        "ChangesRequestedReviews": result["ChangesRequestedReviews"],
    }

    write_skill_output(
        output,
        output_format=fmt,
        human_summary=summary,
        status=status,
        script_name="why_pr_blocked.py",
    )

    return 1 if has_blocker else 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
