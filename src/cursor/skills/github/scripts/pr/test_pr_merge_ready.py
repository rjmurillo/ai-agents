#!/usr/bin/env python3
# taste-lint: ignore file-size -- pre-existing debt, unlinted before the ADR-119 source classification
"""Check if a PR is ready to merge.

Performs comprehensive merge readiness check:
- Verifies all review threads are resolved
- Checks CI status (required checks passing by default)
- Validates PR state (open, not draft)
- Checks for merge conflicts
- Refuses a PR that edits a baseline file while it is behind its base
  (issue #7896; reported as StaleBaseline and tier BEHIND)

By default, only REQUIRED checks block merge. Non-required failing checks
are reported but do not affect CanMerge unless --include-non-required is set.

Multiple rows for the same check name are deduplicated by name. When each
row exposes a workflow run id, the latest run decides. Unknown provenance
keeps the previous precedence: OK beats FAIL, FAIL beats PENDING, and
CANCELLED carries no opinion. The PR #1887 retrospective records four
false-FAIL reports caused by counting CANCELLED debounce rows as failed
required checks.

The output JSON includes a ``fetched_pages_complete`` field that is true
only when both ``reviewThreads`` and ``statusCheckRollup.contexts`` were
fetched in full and no unresolved thread was found. The /pr-review
completion gate's pass_when expression requires this flag to be true; a
partial fetch that happens to find no failing checks is not evidence
that no failing checks exist. This addresses the pagination-cliff
masking failure documented in retrospective
2026-05-05-pr-1887-iteration-paradox.md.

``ResolvedThreadFixes`` lists resolved threads whose cited fix commit is in the
head but whose change is not (status ``change-absent``). It is advisory: it
never changes ``CanMerge``, ``Tier``, or the exit code (issue #7897).

Exit codes follow ADR-035:
    0 - PR is ready to merge
    1 - PR is not ready to merge
    2 - Config or usage error
    3 - External error: an API failure, a failed branch ruleset or baseline
        lookup with no other blocker (retryable), or the PR was not found. A missing PR prints
        a JSON error envelope on stdout with ``Error.Type`` ``NotFound``. A
        caller that retries on 3 must not retry when that Type is NotFound.
    4 - Auth error

``--output-format human`` prints the verdict and its reasons on stdout, with no
JSON and no error envelope. ``json`` prints the flat result object on stdout and
the verdict on stderr. The exit codes are the same in every format.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import re
import subprocess
import sys
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal, NoReturn, TextIO

logger = logging.getLogger(__name__)

# Python 3.10 compatibility (issue #4764), same reasoning as `new_pr.py`:
# `datetime.UTC` is an alias CPython added in 3.11, so `from datetime import
# UTC` raises `ImportError: cannot import name 'UTC' from 'datetime'` on 3.10.
# `.claude/skills/pr/pr-review-config.yaml` and `.claude/skills/pr/references/pr-autofix.md`
# both invoke this script with a bare `python3`, so it runs on the HOST's
# ambient interpreter rather than the repository's 3.14 development one, and
# `_SUPPORT_FLOOR` in `scripts/validation/validate_python_syntax.py` puts that
# host floor at 3.10. `timezone.utc` is the same object at every version this
# repository targets, so it is the portable spelling, not a shim.
_UTC = timezone.utc

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from skill_bootstrap import ensure_plugin_paths

ensure_plugin_paths(__file__, (".claude", "lib"))

_script_dir = str(Path(__file__).resolve().parent)
if _script_dir not in sys.path:
    sys.path.insert(0, _script_dir)

from fix_presence import Record, advisory, summarize_thread_fixes
from github_core.api import (
    assert_gh_authenticated,
    count_unresolved_threads,
    error_and_exit,
    gh_graphql,
    resolve_repo_params,
    safe_log_str,
)
from github_core.baseline_freshness import BaselineLookupError, stale_baseline_reason
from github_core.checks_rollup import (
    extract_workflow_run_number,
    fetch_ruleset_required_contexts,
    find_missing_required,
    partition_rows_by_run,
)
from github_core.not_found import is_pr_not_found
from github_core.output import add_output_format_arg, get_output_format
from github_core.review_thread_pager import ReviewThreadsIncompleteError, collect_all_review_threads
from why_pr_blocked import change_request_reviews, describe_change_requests

# ---------------------------------------------------------------------------
# GraphQL query
# ---------------------------------------------------------------------------

# Cap on context pagination loops. A PR with more than 5000 status
# contexts (50 pages * 100 per page) is far past anything operational;
# refuse to spin forever and surface the truncation as
# fetched_pages_complete=False.
_CONTEXTS_MAX_PAGES = 50


_THREADS_PAGE_QUERY = """\
query($owner: String!, $repo: String!, $number: Int!, $cursor: String) {
    repository(owner: $owner, name: $repo) {
        pullRequest(number: $number) {
            headRefOid
            reviewThreads(first: 100, after: $cursor) {
                totalCount
                pageInfo { hasNextPage endCursor }
                nodes {
                    id
                    isResolved
                    path
                    comments(last: 1) { nodes { body } }
                }
            }
        }
    }
}"""


# Follow-up query used when the merge-ready inline page truncates the
# contexts list. Re-fetches the same commit by SHA and pages contexts
# from the cursor returned by the previous call.
_CONTEXTS_PAGE_QUERY = """\
query($owner: String!, $repo: String!, $oid: GitObjectID!, $number: Int!, $cursor: String!) {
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
                                isRequired(pullRequestNumber: $number)
                                checkSuite {
                                    workflowRun {
                                        workflow {
                                            resourcePath
                                        }
                                    }
                                }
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


_MERGE_READY_QUERY = """\
query($owner: String!, $repo: String!, $number: Int!) {
    repository(owner: $owner, name: $repo) {
        pullRequest(number: $number) {
            number
            state
            isDraft
            mergeable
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
            baseRefName
            baseRepository {
                defaultBranchRef {
                    name
                }
            }
            reviewThreads(first: 100) {
                totalCount
                pageInfo { hasNextPage endCursor }
                nodes {
                    id
                    isResolved
                    path
                    comments(last: 1) { nodes { body } }
                }
            }
            commits(last: 1) {
                nodes {
                    commit {
                        oid
                        statusCheckRollup {
                            state
                            contexts(first: 100) {
                                totalCount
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
                                        isRequired(pullRequestNumber: $number)
                                        checkSuite {
                                            workflowRun {
                                                workflow {
                                                    resourcePath
                                                }
                                            }
                                        }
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
        }
    }
}"""


# ---------------------------------------------------------------------------
# Classification helpers
# ---------------------------------------------------------------------------

# Conclusions that count as success for a CheckRun. Aligned with the existing
# script behavior: SUCCESS, NEUTRAL, and SKIPPED have always been treated as
# non-blocking by this code.
_PASSING_CONCLUSIONS = frozenset({"SUCCESS", "NEUTRAL", "SKIPPED"})

# CANCELLED is NOT a real failure: it indicates a workflow run that was
# superseded (typically by a debounce mechanism that cancels the older run
# in favor of a fresh one). The PR #1887 retrospective records four false-
# FAIL reports caused by counting CANCELLED debounce rows as failed required
# checks; the dedupe logic in _classify_check_contexts treats a CANCELLED
# row as carrying no opinion when paired with a SUCCESS row of the same name.
_NO_OPINION_CONCLUSIONS = frozenset({"CANCELLED"})

# StatusContext states that count as success.
_PASSING_STATUS_STATES = frozenset({"SUCCESS", "EXPECTED"})


def _check_run_verdict(rows: list[dict]) -> str:
    """Reduce multiple CheckRun rows for one name to a single verdict.

    Known workflow runs use the latest run id as the deciding signal. That
    keeps a later rerun SUCCESS from being masked by a stale FAILURE, while a
    later FAILURE can no longer be masked by an older SUCCESS. Unknown
    provenance keeps the previous verdict precedence.
    """
    verdicts = []
    for group in partition_rows_by_run(rows, "detailsUrl"):
        run_number = _workflow_run_number(group, "detailsUrl")
        verdicts.append((run_number, _single_run_check_verdict(group)))

    if verdicts and all(run_number is not None for run_number, _ in verdicts):
        return _known_run_verdict(verdicts)

    verdict_values = [verdict for _, verdict in verdicts]
    if "OK" in verdict_values:
        return "OK"
    if "FAIL" in verdict_values:
        return "FAIL"
    if "PENDING" in verdict_values:
        return "PENDING"
    return "SKIP"


def _known_run_verdict(verdicts: list[tuple[int | None, str]]) -> str:
    """Reduce known-run verdicts, treating SKIP as no opinion."""
    opinionated = [(run_number, verdict) for run_number, verdict in verdicts if verdict != "SKIP"]
    if not opinionated:
        return "SKIP"

    latest_verdict = max(opinionated, key=lambda item: item[0])[1]
    if latest_verdict == "OK":
        return "OK"

    verdict_values = [verdict for _, verdict in opinionated]
    if "FAIL" in verdict_values:
        return "FAIL"
    return "PENDING"


def _workflow_run_number(rows: list[dict[Any, Any]], url_key: str) -> int | None:
    """Return a run id only when every row shares known provenance."""
    if not rows:
        return None

    run_numbers = {extract_workflow_run_number(row.get(url_key)) for row in rows}
    if len(run_numbers) != 1:
        return None
    return next(iter(run_numbers))


def _single_run_check_verdict(rows: list[dict[Any, Any]]) -> str:
    """Reduce the rows of ONE workflow run to a verdict, failure-first.

    Within a run every row really executed, so a failure is authoritative and
    a passing sibling must not mask it. This inverts the cross-run precedence
    on purpose: OK only when the run produced no failure at all.
    """
    has_failure = False
    has_pending = False
    has_passing = False

    for row in rows:
        status = row.get("status", "")
        conclusion = row.get("conclusion", "")

        if status != "COMPLETED":
            has_pending = True
            continue
        if conclusion in _PASSING_CONCLUSIONS:
            has_passing = True
        elif conclusion in _NO_OPINION_CONCLUSIONS:
            # CANCELLED row: contributes nothing (no opinion).
            continue
        else:
            has_failure = True

    if has_failure:
        return "FAIL"
    if has_passing:
        return "OK"
    if has_pending:
        return "PENDING"
    return "SKIP"


def _status_context_verdict(rows: list[dict]) -> str:
    """Reduce multiple StatusContext rows for one name to a single verdict.

    StatusContext does not surface CANCELLED; the typical states are SUCCESS,
    EXPECTED, PENDING, FAILURE, ERROR. We apply the same precedence as the
    CheckRun verdict so callers can treat the two row types uniformly:
    OK > FAIL > PENDING > SKIP.
    """
    has_failure = False
    has_pending = False
    has_passing = False

    for row in rows:
        state = row.get("state", "")
        if state == "PENDING":
            has_pending = True
        elif state in _PASSING_STATUS_STATES:
            has_passing = True
        else:
            has_failure = True

    if has_passing:
        return "OK"
    if has_failure:
        return "FAIL"
    if has_pending:
        return "PENDING"
    return "SKIP"


def _group_contexts_by_name(
    contexts: list[dict],
) -> tuple[dict[str, list[dict]], dict[str, list[dict]], dict[str, bool]]:
    """Group rollup contexts by check name. Returns ``(check_runs,
    status_contexts, is_required_by_name)``.

    The is_required flag ORs across rows: if any row carries isRequired=true,
    the name is treated as required (the rollup may publish both a CheckRun
    and a StatusContext for the same logical check; required may live on one).
    """
    grouped_check_runs: dict[str, list[dict]] = defaultdict(list)
    grouped_status_contexts: dict[str, list[dict]] = defaultdict(list)
    is_required_by_name: dict[str, bool] = {}

    for ctx in contexts:
        typename = ctx.get("__typename")
        if typename == "CheckRun":
            name = ctx.get("name", "unknown")
            grouped_check_runs[name].append(ctx)
        elif typename == "StatusContext":
            name = ctx.get("context", "unknown")
            grouped_status_contexts[name].append(ctx)
        else:
            continue
        is_required_by_name[name] = is_required_by_name.get(name, False) or bool(
            ctx.get("isRequired", False)
        )
    return grouped_check_runs, grouped_status_contexts, is_required_by_name


def _route_check_run_groups(
    grouped: dict[str, list[dict]],
    is_required_by_name: dict[str, bool],
    *,
    failed_required: list[str],
    pending_required: list[str],
    failed_non_required: list[str],
    pending_non_required: list[str],
    skipped_names: list[str],
) -> None:
    """Verdict + route + dedupe-log for each CheckRun group."""
    for name, rows in grouped.items():
        verdict = _check_run_verdict(rows)
        is_required = is_required_by_name.get(name, False)
        if len(rows) > 1:
            logger.debug(
                "op=check_run_dedupe name=%s rows=%s verdict=%s required=%s",
                name,
                [(r.get("status"), r.get("conclusion")) for r in rows],
                verdict,
                is_required,
            )
        _route_verdict(
            name,
            verdict,
            is_required,
            failed_required,
            pending_required,
            failed_non_required,
            pending_non_required,
            skipped_names=skipped_names,
        )


def _route_status_context_groups(
    grouped: dict[str, list[dict]],
    seen_check_run_names: set[str],
    is_required_by_name: dict[str, bool],
    *,
    failed_required: list[str],
    pending_required: list[str],
    failed_non_required: list[str],
    pending_non_required: list[str],
    skipped_names: list[str],
) -> None:
    """Verdict + route for StatusContext groups; skip duplicates of
    CheckRun names (rollup may publish both for the same logical check).
    """
    for name, rows in grouped.items():
        if name in seen_check_run_names:
            logger.debug(
                "op=status_context_skipped reason=dup_of_check_run name=%s rows=%d",
                name,
                len(rows),
            )
            continue
        verdict = _status_context_verdict(rows)
        is_required = is_required_by_name.get(name, False)
        if len(rows) > 1:
            logger.debug(
                "op=status_context_dedupe name=%s rows=%s verdict=%s required=%s",
                name,
                [r.get("state") for r in rows],
                verdict,
                is_required,
            )
        _route_verdict(
            name,
            verdict,
            is_required,
            failed_required,
            pending_required,
            failed_non_required,
            pending_non_required,
            skipped_names=skipped_names,
        )


def _classify_check_contexts(
    contexts: list[dict],
    *,
    failed_required: list[str],
    pending_required: list[str],
    failed_non_required: list[str],
    pending_non_required: list[str],
    skipped_names: list[str],
) -> None:
    """Group rollup contexts by name; route each group's verdict to a bucket.

    Multiple rows under the same name (debounce supersession) collapse via
    _check_run_verdict / _status_context_verdict before routing. A verdict
    of OK appends to nothing (caller computes passed_checks from the
    surviving names minus blocked minus skipped). A verdict of SKIP
    (CANCELLED-only, no opinion) appends to ``skipped_names`` so the
    passed-checks count can subtract it out. Without that subtraction,
    a debounce-cancelled rollup would be counted as passed.

    Closes the false-FAIL class on CANCELLED+SUCCESS dedupe AND the
    false-PASS class on CANCELLED-only debounce groups.
    """
    grouped_check_runs, grouped_status_contexts, is_required_by_name = _group_contexts_by_name(
        contexts
    )
    _route_check_run_groups(
        grouped_check_runs,
        is_required_by_name,
        failed_required=failed_required,
        pending_required=pending_required,
        failed_non_required=failed_non_required,
        pending_non_required=pending_non_required,
        skipped_names=skipped_names,
    )
    _route_status_context_groups(
        grouped_status_contexts,
        seen_check_run_names=set(grouped_check_runs.keys()),
        is_required_by_name=is_required_by_name,
        failed_required=failed_required,
        pending_required=pending_required,
        failed_non_required=failed_non_required,
        pending_non_required=pending_non_required,
        skipped_names=skipped_names,
    )


def _route_verdict(
    name: str,
    verdict: str,
    is_required: bool,
    failed_required: list[str],
    pending_required: list[str],
    failed_non_required: list[str],
    pending_non_required: list[str],
    skipped_names: list[str] | None = None,
) -> None:
    """Append name to the appropriate bucket given its verdict.

    SKIP-verdict names (CANCELLED-only, no opinion) are tracked separately
    in ``skipped_names`` when provided. They neither block nor count as
    passed; the caller subtracts them from the passed-checks total.
    """
    if verdict == "FAIL":
        (failed_required if is_required else failed_non_required).append(name)
    elif verdict == "PENDING":
        (pending_required if is_required else pending_non_required).append(name)
    elif verdict == "SKIP" and skipped_names is not None:
        skipped_names.append(name)


def _count_passed_checks(
    contexts: list[dict],
    blocked: list[str],
    skipped: list[str] | None = None,
) -> int:
    """Count distinct check names that are not blocked AND not skipped.

    Uses the post-dedupe blocked list and (optionally) the skipped list
    to compute "everything else passed". A SKIP-verdict name (CANCELLED-
    only group) is no-opinion, NOT passed; without subtracting skipped,
    the count overstates by the number of debounce-cancelled rollups.
    """
    distinct_names: set[str] = set()
    for ctx in contexts:
        typename = ctx.get("__typename")
        if typename == "CheckRun":
            distinct_names.add(ctx.get("name", "unknown"))
        elif typename == "StatusContext":
            distinct_names.add(ctx.get("context", "unknown"))
    excluded = set(blocked)
    if skipped:
        excluded.update(skipped)
    return len(distinct_names - excluded)


# ---------------------------------------------------------------------------
# Core logic
# ---------------------------------------------------------------------------


def _exit_pr_not_found(message: str, pr_number: int, output_format: str = "json") -> NoReturn:
    """Exit 3 (ADR-035 external) with a NotFound envelope on stdout.

    ``human`` output gets the stderr message only.

    Exit 3 also means a retryable ruleset lookup failure or a transport fault,
    so ``Error.Type`` is the signal that tells a deleted PR from an outage.

    The envelope is built inline, not through ``write_skill_error``: this
    script's success output is a flat object, and a ``write_skill_*`` call
    makes the pr-autofix field-contract parser read the whole script as
    ``Data``-wrapped. The shape matches ``write_skill_error``
    (``scripts/github_core/output.py``): Success, Data, Error, Metadata.
    """
    print(message, file=sys.stderr)
    if output_format == "human":
        raise SystemExit(3)
    print(
        json.dumps(
            {
                "Success": False,
                "Data": {"pull_request": pr_number},
                "Error": {"Message": message, "Code": 3, "Type": "NotFound"},
                "Metadata": {
                    "Script": "test_pr_merge_ready.py",
                    "Version": "1.0.0",
                    "Timestamp": datetime.now(_UTC).isoformat(),
                },
            },
            separators=(",", ":"),
        )
    )
    raise SystemExit(3)


def _fetch_pr_data(
    owner: str, repo: str, pr_number: int, op_start: float, output_format: str = "json"
) -> dict:
    """Run the merge-ready GraphQL query. Exits on auth/transport/missing PR.

    Emits a structured `op=merge_ready_failed reason=... duration_ms=...`
    log line on every error path so an operator at 3am can grep the failure
    surface without reading source.
    """
    try:
        data = gh_graphql(
            _MERGE_READY_QUERY,
            {"owner": owner, "repo": repo, "number": pr_number},
        )
    except RuntimeError as exc:
        msg = str(exc)
        duration_ms = int((time.monotonic() - op_start) * 1000)
        if is_pr_not_found(msg):
            logger.warning(
                "op=merge_ready_failed pr=%d owner=%s repo=%s reason=pr_not_found duration_ms=%d",
                pr_number,
                owner,
                repo,
                duration_ms,
            )
            _exit_pr_not_found(
                f"PR #{pr_number} not found in {owner}/{repo}", pr_number, output_format
            )
        logger.warning(
            "op=merge_ready_failed pr=%d owner=%s repo=%s "
            "reason=graphql_error duration_ms=%d error=%s",
            pr_number,
            owner,
            repo,
            duration_ms,
            safe_log_str(msg),
        )
        error_and_exit(f"Failed to query PR status: {msg}", 3)

    pr = data.get("repository", {}).get("pullRequest")
    if pr is None:
        duration_ms = int((time.monotonic() - op_start) * 1000)
        # Use reason=pr_not_found to align with the cross-script taxonomy
        # in api.py::get_unresolved_review_threads and get_pr_review_threads.
        # Operators grepping `reason=pr_not_found` find every script that
        # observed this condition, regardless of which one logged it.
        logger.warning(
            "op=merge_ready_failed pr=%d owner=%s repo=%s reason=pr_not_found duration_ms=%d",
            pr_number,
            owner,
            repo,
            duration_ms,
        )
        _exit_pr_not_found(f"PR #{pr_number} not found", pr_number, output_format)
    return pr


def _base_ref_name(pr: dict[str, Any]) -> str:
    """Name of the branch the PR merges into, or "" when the payload omits it."""
    value = pr.get("baseRefName")
    return value if isinstance(value, str) else ""


def _default_branch_name(pr: dict[str, Any]) -> str:
    """Default branch of the PR's base repository, or "" when the payload omits it.

    Every hop can be an explicit null in a GraphQL payload (a deleted fork, an
    empty repository), so each level is collapsed before it is indexed.
    """
    repo = pr.get("baseRepository")
    ref = repo.get("defaultBranchRef") if isinstance(repo, dict) else None
    name = ref.get("name") if isinstance(ref, dict) else None
    return name if isinstance(name, str) else ""


def _merge_state_status(pr: dict) -> str:
    value = pr.get("mergeStateStatus")
    return "" if value is None else str(value)


# The merge states the caller knows how to execute.  Quoted verbatim from
# `.claude/skills/pr/references/pr-autofix.md`, "Ready-to-Merge Definition" item 4:
#
#     4. `mergeStateStatus` is `CLEAN` or `HAS_HOOKS` (or `UNSTABLE` with
#        documented non-required failures).
#
# `HAS_HOOKS` belongs there on GitHub's own definition of the enum value in the
# GraphQL `MergeStateStatus` reference: "Mergeable with passing commit status
# and pre-receive hooks."  That is CLEAN plus pre-receive hooks, so the CLEAN
# merge path executes it unchanged, and this repository already read it that
# way before this script existed: `scripts/ci/check_pr_merge_state.py:27-28`
# carries `PASS_STATES = {"BEHIND", "BLOCKED", "CLEAN", "HAS_HOOKS",
# "UNSTABLE"}` against `FAIL_STATES = {"DIRTY"}`.  The "Merge path by
# `mergeStateStatus`" table in `pr-autofix.md` names the CLEAN scripts for
# `HAS_HOOKS` for the same reason, so the two definitions of the enum value in
# this repository agree.
#
# Everything outside this set is refused rather than attempted.  BEHIND and DIRTY
# route to their own repair tiers, and BLOCKED does too unless it carries a CI
# failure or thread (issue #5549); any other value (UNKNOWN, a
# missing value, or one GitHub adds later) reaches the terminal `UNSUPPORTED`
# tier.  That refusal is deliberately conservative, not a claim that GitHub
# would reject the merge: pr-autofix has no verified path for those states, so
# it hands the PR back instead of guessing.  Issue #4899 reopen: before this
# allowlist the code enumerated blockers instead, so any value nobody listed
# reached `CanMerge=True` and through it `Tier=T1`, the auto-merge path.
_SUPPORTED_MERGE_STATES = frozenset({"CLEAN", "HAS_HOOKS", "UNSTABLE"})


def _evaluate_head_pin(pr: dict[str, Any], expected_head_sha: str, reasons: list[str]) -> None:
    """Append a reason when the PR head is not the pinned SHA (case-insensitive)."""
    if not expected_head_sha:
        return
    actual = pr.get("headRefOid")
    actual = actual if isinstance(actual, str) else ""
    if actual.lower() != expected_head_sha.lower():
        reasons.append(
            f"head SHA {actual or 'unknown'} differs from the pinned {expected_head_sha}"
        )


def _evaluate_pr_state(pr: dict, reasons: list[str]) -> str:
    """Append draft/state/merge-conflict reasons; return mergeable string.

    ``BLOCKED`` is the exception: its reason depends on the checks and threads,
    so :func:`_append_blocked_reason` adds it after both are read.

    Also gates on ``mergeStateStatus == BEHIND`` (issue #2157): a branch
    behind its base cannot land, and this repo does not auto-update it on
    auto-merge (issue #2048 concrete failure), so it must block.

    ``mergeStateStatus == BLOCKED`` blocks (issue #2326). A BLOCKED state
    means GitHub still refuses the merge: a required check that failed or has
    not finished, a missing required review decision, an unresolved thread, or
    another protection gate. The previous behavior treated BLOCKED as a pass on the
    theory that "awaiting required review" is when enabling auto-merge is
    correct; that produced a false ready signal for PRs that branch protection
    actually refused (observed on PR #2323) and conflicted with this repo's
    own four-condition merge gate (``.claude/skills/pr/references/pr-autofix.md``,
    ``.claude/skills/pr/pr-review-config.yaml``), which both require
    ``mergeStateStatus in ('CLEAN', 'UNSTABLE')``.

    Every ``mergeStateStatus`` outside :data:`_SUPPORTED_MERGE_STATES` also
    blocks, by allowlist rather than by enumeration (issue #4899 reopen).
    Enumerating blockers fails open on each value nobody listed, and that is
    how ``DIRTY`` used to reach ``CanMerge=True``: only the separate
    ``mergeable`` field was checked, so a response that reported the conflict
    in ``mergeStateStatus`` while leaving ``mergeable`` at something other than
    ``CONFLICTING`` produced no reason at all. The allowlist closes that and
    every future value GitHub adds, because a state this script has never heard
    of is exactly a state the caller has no verified path for.

    Blocking a ``DIRTY`` that carries no ``CONFLICTING`` is the documented safe
    fallback, not a verdict that a real conflict exists. The comment on
    :data:`_STALE_DIRTY_STATE` below reads ``mergeStateStatus == DIRTY`` as a
    stale status cache, and :func:`stale_dirty_suspected` already promised this
    outcome ("absent a local refresh, ``CanMerge`` stays False"); the old code
    did not deliver it. The caller confirms against local git before treating
    the conflict as stale.

    An empty ``mergeStateStatus`` (the field absent or null in the API
    response) blocks for the same reason. GitHub declares the field non-null,
    so an empty value means the probe did not return the state rather than that
    the state is benign, and the caller selects its merge path by that value.

    Stricter than canonical: ``pr-autofix.md`` describes the merge path a human
    or agent takes once ready. This function refuses to report ready at all for
    a state that document names no path for, so the two agree on CLEAN,
    HAS_HOOKS, and UNSTABLE and this one is strictly narrower everywhere else.
    """
    if pr["state"] != "OPEN":
        reasons.append(f"PR is {pr['state'].lower()}, not open")
    if pr.get("isDraft"):
        reasons.append("PR is in draft state")
    # Normalized the same way as `_merge_state_status`: `.get(key, default)`
    # returns None, not the default, when the key is present and explicitly
    # null, which GraphQL payloads do emit. Collapsing it here is what lets
    # this function honor its declared `-> str`.
    raw_mergeable = pr.get("mergeable")
    mergeable = "" if raw_mergeable is None else str(raw_mergeable)
    if mergeable == "CONFLICTING":
        reasons.append("PR has merge conflicts")
    elif mergeable == "UNKNOWN":
        reasons.append("Merge status is being calculated")
    _append_merge_state_reason(_merge_state_status(pr), reasons)
    return mergeable


def _append_merge_state_reason(merge_state: str, reasons: list[str]) -> None:
    """Append the blocking reason for ``merge_state``, if it blocks.

    Silent for the states in :data:`_SUPPORTED_MERGE_STATES`, and for
    ``BLOCKED``, whose reason :func:`_append_blocked_reason` owns.
    """
    if merge_state in _SUPPORTED_MERGE_STATES or merge_state == "BLOCKED":
        return
    if merge_state == "BEHIND":
        reasons.append("Branch is behind base; update against the base branch before merging")
        return
    reasons.append(
        f"Merge state {merge_state or '<missing>'} has no supported merge path "
        f"(supported: {', '.join(sorted(_SUPPORTED_MERGE_STATES))})"
    )


_REVIEW_DECISION_REASONS = {
    "CHANGES_REQUESTED": "A reviewer requested changes (review decision CHANGES_REQUESTED)",
    "REVIEW_REQUIRED": "A required review is missing (review decision REVIEW_REQUIRED)",
}


def _append_blocked_reason(pr: dict, reasons: list[str], *, cause_confirmed: bool) -> None:
    """Name why ``mergeStateStatus`` is BLOCKED, from what the payload shows.

    GitHub reports BLOCKED while a required check still runs, so BLOCKED alone
    does not prove that a review or a protection rule is unmet (issue #7817).
    ``cause_confirmed`` means ``reasons`` already names a gate GitHub enforces:
    a draft, a conflict, or a failed or pending required check. REVIEW_REQUIRED
    is one too. An open thread or a change request is not: this script does not
    read whether the base branch enforces either, so neither one hides the
    unconfirmed cause.
    """
    if _merge_state_status(pr) != "BLOCKED":
        return
    decision = pr.get("reviewDecision")
    if decision in _REVIEW_DECISION_REASONS:
        reason = _REVIEW_DECISION_REASONS[decision]
        reviews = change_request_reviews(pr) if decision == "CHANGES_REQUESTED" else []
        if reviews:
            reason = f"{reason}: {describe_change_requests(reviews)}"
        if any(review["IsBot"] for review in reviews):
            reason = f"{reason}. Run detect_stale_bot_review.py for the next step"
        reasons.append(reason)
    if not cause_confirmed and decision != "REVIEW_REQUIRED":
        reasons.append(
            "Merge state is BLOCKED and this run did not confirm the cause. Run why_pr_blocked.py"
        )


# GitHub reports conflicts in two places:
# - mergeable field: set to "CONFLICTING" when a real merge conflict exists.
# - mergeStateStatus field: set to "DIRTY" when the status cache is stale.
# These are the only states where a safe base-ref refresh is the documented
# remedy, so they are the only states for which the stale-conflict advisory
# fires (issue #2368, observed on PR #2334).
_STALE_DIRTY_MERGEABLE = frozenset({"CONFLICTING"})
_STALE_DIRTY_STATE = frozenset({"DIRTY"})


def stale_dirty_suspected(mergeable: str | None, merge_state_status: str | None) -> bool:
    """Report whether a reported conflict may be a stale GitHub cache.

    Returns ``True`` when GitHub reports a DIRTY/CONFLICTING conflict, which is
    the precondition for a stale-mergeability false positive. This is an
    ADVISORY signal only: it does not relax ``CanMerge``. The caller (pr-autofix)
    must confirm against local git, via ``git merge-base --is-ancestor
    origin/<base> HEAD`` plus a clean trial merge, before treating the conflict
    as stale and issuing a safe base-ref refresh. When the local check shows a
    real conflict, the conflict is authoritative and the PR stays blocked.

    Detection works on two fields:
    - mergeable == "CONFLICTING": real merge conflict detected by GitHub
    - mergeStateStatus == "DIRTY": stale cache (status computation incomplete)

    The script is a pure GitHub-API probe with no working tree, so it cannot run
    the ancestry check itself; it surfaces the suspicion and defers the
    git-truth decision to the caller. Safe fallback: absent a local refresh,
    ``CanMerge`` stays ``False``, so a true conflict is never silently merged.
    """
    return (mergeable or "") in _STALE_DIRTY_MERGEABLE or (
        merge_state_status or ""
    ) in _STALE_DIRTY_STATE


def _thread_total(connection: dict | None) -> int | None:
    match connection:
        case {"totalCount": bool()}:
            return None
        case {"totalCount": int(total)} if total >= 0:
            return total
        case _:
            return None


def _thread_nodes(connection: dict | None, expected: int) -> list[dict]:
    match connection:
        case {"nodes": list(nodes)} if _thread_total(connection) == expected:
            if expected and not nodes:
                message = "Empty review thread page"
                raise ReviewThreadsIncompleteError(message)
        case _:
            message = "Missing review threads or inconsistent total"
            raise ReviewThreadsIncompleteError(message)

    for node in nodes:
        match node:
            case {"id": str(thread_id), "isResolved": bool()} if thread_id.strip():
                continue
            case _:
                message = "Invalid review thread ID or resolution state"
                raise ReviewThreadsIncompleteError(message)
    return nodes


def _fetch_thread_page(
    owner: str, repo: str, number: int, head: str, cursor: str | None = None
) -> dict:
    variables = {"owner": owner, "repo": repo, "number": number}
    if cursor is not None:
        variables["cursor"] = cursor
    data = gh_graphql(_THREADS_PAGE_QUERY, variables)
    match data:
        case {"repository": {"pullRequest": {"headRefOid": str(oid)} as page}} if (
            oid.strip() and oid == head
        ):
            return page
        case _:
            message = "Missing or changed PR head"
            raise ReviewThreadsIncompleteError(message)


def _collect_thread_pages(
    pr: dict, owner: str, repo: str, pr_number: int, observed: list[dict]
) -> list[dict]:
    total_threads = _thread_total(pr.get("reviewThreads")) or 0
    cursors: set[str] = set()

    def fetch_page(cursor: str | None) -> dict:
        # Feed the inline snapshot to the same strict pager as its continuations.
        if cursor is None:
            _thread_nodes(pr.get("reviewThreads"), total_threads)
            return {"repository": {"pullRequest": pr}}
        if not isinstance(cursor, str) or not cursor.strip() or cursor in cursors:
            message = "Invalid or repeated thread cursor"
            raise ReviewThreadsIncompleteError(message)
        head = pr.get("headRefOid")
        if not head:
            message = "Missing initial PR head"
            raise ReviewThreadsIncompleteError(message)
        cursors.add(cursor)
        page = _fetch_thread_page(owner, repo, pr_number, head, cursor)
        observed.extend(_thread_nodes(page.get("reviewThreads"), total_threads))
        return {"repository": {"pullRequest": page}}

    threads = collect_all_review_threads(fetch_page, pr_number)
    if len(threads) != total_threads or len({node["id"] for node in threads}) != total_threads:
        message = "Thread count mismatch or duplicate thread ID"
        raise ReviewThreadsIncompleteError(message)
    if cursors and not count_unresolved_threads(threads):
        # Reopening a thread changes neither the head nor the count. Recheck
        # the oldest page before accepting an otherwise clean multi-page read.
        fresh = _fetch_thread_page(owner, repo, pr_number, pr["headRefOid"])
        threads = _refresh_first_page(threads, pr["reviewThreads"], fresh.get("reviewThreads"))
    return threads


def _refresh_first_page(threads: list[dict], inline: dict, fresh: dict | None) -> list[dict]:
    nodes = _thread_nodes(fresh, len(threads))
    previous = inline["nodes"]
    match fresh:
        case {"pageInfo": {"hasNextPage": True, "endCursor": str(cursor)}}:
            same_ids = [node["id"] for node in nodes] == [node["id"] for node in previous]
            if same_ids and cursor == inline["pageInfo"]["endCursor"]:
                return nodes + threads[len(previous) :]
    message = "First review thread page changed during pagination"
    raise ReviewThreadsIncompleteError(message)


def _evaluate_review_threads(
    pr: dict[str, Any],
    ignore_threads: bool,
    reasons: list[str],
    owner: str,
    repo: str,
    pr_number: int,
) -> tuple[int, int, bool, list[Record] | None]:
    """Verify the whole connection and retain known blockers even on page failure.

    Returns:
        Unresolved count, reported total, whether all threads are proven resolved,
        and every thread, or None when the threads were skipped or not all read.
    """
    if ignore_threads:
        return 0, 0, True, None

    inline = pr.get("reviewThreads")
    total_threads = _thread_total(inline) or 0
    observed: list[dict] = []
    match inline:
        case {"nodes": list(items)}:
            nodes = [node for node in items if isinstance(node, dict)]
        case _:
            nodes = []
    inline_unresolved_count = count_unresolved_threads(nodes)
    if total_threads > len(nodes):
        logger.info(
            "op=merge_ready_threads_paginating pr=%d total=%d inline_nodes=%d",
            pr_number,
            total_threads,
            len(nodes),
        )
    try:
        threads = _collect_thread_pages(pr, owner, repo, pr_number, observed)
    except (RuntimeError, OSError, subprocess.TimeoutExpired) as exc:
        logger.warning(
            "op=merge_ready_threads_paginate_error pr=%d err=%s", pr_number, safe_log_str(str(exc))
        )
        reasons.append("Incomplete review thread data")
        unresolved_count = inline_unresolved_count + count_unresolved_threads(observed)
        pages_complete = False
        threads = None
    else:
        unresolved_count = max(inline_unresolved_count, count_unresolved_threads(threads))
        pages_complete = True

    if unresolved_count > 0:
        reasons.append(f"{unresolved_count} unresolved review thread(s)")
        pages_complete = False
    return unresolved_count, total_threads, pages_complete, threads


def _paginate_contexts(
    owner: str,
    repo: str,
    pr_number: int,
    oid: str,
    start_cursor: str | None,
) -> tuple[list[dict], bool]:
    """Fetch remaining status-check contexts by cursor pagination.

    Returns ``(extra_nodes, pages_complete)``. The boolean is True only
    when the GraphQL pagination terminated normally (``hasNextPage``
    was false on the last page) and the cap was not exhausted.
    """
    extras: list[dict] = []
    cursor = start_cursor
    if not cursor:
        return extras, False
    for _ in range(_CONTEXTS_MAX_PAGES):
        try:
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
        except (RuntimeError, OSError, subprocess.TimeoutExpired) as exc:
            logger.warning(
                "op=merge_ready_contexts_paginate_error pr=%d oid=%s err=%s",
                pr_number,
                oid,
                safe_log_str(str(exc)),
            )
            return extras, False
        commit_obj = (data.get("repository") or {}).get("object") or {}
        rollup = commit_obj.get("statusCheckRollup") or {}
        contexts_obj = rollup.get("contexts") or {}
        nodes = contexts_obj.get("nodes") or []
        extras.extend(nodes)
        page_info = contexts_obj.get("pageInfo") or {}
        match page_info:
            case {"hasNextPage": False}:
                return extras, True
            case {"hasNextPage": True, "endCursor": str(next_cursor)} if next_cursor.strip():
                cursor = next_cursor
            case _:
                return extras, False
    return extras, False


# Advisory agent workflows (owner policy: no agent workflow blocks a merge).
#
# A non-required check is exempt only when its CheckRun belongs to a workflow
# file named in the advisory list. The identity is the workflow file, not the
# check name: a name is free text any workflow can reuse, so a bare-name list
# lets an unrelated check borrow a listed name and escape blocking (spoofing).
# GitHub's GraphQL `Workflow` type has no `path` field; `resourcePath` carries
# `/<owner>/<repo>/actions/workflows/<file>`, which maps to the file path.
#
# The list lives in pr-review-config.yaml, which the completion gate
# byte-compares against the trusted ref. This reader goes one step further and
# reads the list FROM the trusted ref with `git show`, never from the work
# tree: a PR that edits its own copy must not exempt its own failing check
# (CWE-829, the same concern as the dispositions registry). Every failure path
# returns an empty set, which leaves every check blocking, and prints the
# reason to stderr so an empty list is never silent.
#
# By design a listed workflow's check never blocks in any state: waiting for
# approval, queued, pending, skipped, cancelled, or FAILED. Failed is included
# on purpose (owner policy), because an agent verdict is advisory. A check the
# branch ruleset requires keeps blocking, and a StatusContext row (no workflow
# run) always keeps blocking.
#
# "trust anchor", not "trusted": CodeQL's clear-text-logging heuristic reads
# any /trusted/ identifier as a secret. run_completion_gate.py made the same
# rename for its --trusted-ref attribute and records why.
_ADVISORY_TRUST_ANCHOR_REF = "origin/main"
_ADVISORY_KEY = "advisory_agent_workflows"
_ADVISORY_FIELD = re.compile(
    r"""^\s+(?:-\s+)?(path|reason|owner):\s*(?:"([^"\n]*)"|'([^'\n]*)'|([^#\n]*?))\s*(?:#.*)?$"""
)


def _collect_advisory_entries(config_text: str) -> list[dict[str, str]]:
    """Scan the `advisory_agent_workflows` block into raw entry mappings."""
    entries: list[dict[str, str]] = []
    in_list = False
    for line in config_text.splitlines():
        if not in_list:
            in_list = line.rstrip() == f"{_ADVISORY_KEY}:"
            continue
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if not line.startswith(" "):
            break
        _apply_advisory_line(line, entries)
    if not in_list:
        raise ValueError(f"no {_ADVISORY_KEY} key")
    return entries


def _apply_advisory_line(line: str, entries: list[dict[str, str]]) -> None:
    """Fold one indented line of the block into ``entries``, or raise."""
    match = _ADVISORY_FIELD.match(line)
    if not match:
        raise ValueError(f"unrecognized line in {_ADVISORY_KEY}")
    field = match.group(1)
    value = next(g for g in match.groups()[1:] if g is not None).strip()
    if line.lstrip().startswith("- "):
        if field != "path":
            raise ValueError(f"{_ADVISORY_KEY} entry must start with path")
        entries.append({})
    if not entries:
        raise ValueError(f"{_ADVISORY_KEY} field before the first entry")
    entries[-1][field] = value


def _parse_advisory_agent_workflows(config_text: str) -> frozenset[str]:
    """Read `advisory_agent_workflows` entries without a YAML dependency.

    This script runs on the host's bare ``python3`` (see the Python 3.10 note
    above), where PyYAML is not guaranteed. Each entry is a block mapping with
    ``path``, ``reason`` and ``owner``. An entry missing any field, a stray
    line, or an absent key raises ``ValueError``; the caller fails closed.
    """
    entries = _collect_advisory_entries(config_text)
    for entry in entries:
        if not all(entry.get(k) for k in ("path", "reason", "owner")):
            raise ValueError(f"{_ADVISORY_KEY} entry lacks path, reason, or owner")
    return frozenset(entry["path"] for entry in entries)


def _advisory_config_repo_path(script_dir: str) -> str | None:
    """Repo-relative path of the sibling pr-review config, or None.

    The config sits at ``<skills root>/pr/pr-review-config.yaml`` and
    this script at ``<skills root>/github/scripts/pr/``. Resolving from the
    script keeps the path correct under every skills root (the in-repo tree and
    both plugin source trees) without naming one.
    """
    config = os.path.normpath(
        os.path.join(script_dir, "..", "..", "..", "pr", "pr-review-config.yaml")
    )
    try:
        top = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            cwd=script_dir,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if top.returncode != 0 or not top.stdout.strip():
        return None
    relative = os.path.relpath(config, os.path.realpath(top.stdout.strip()))
    if relative.startswith(".."):
        return None
    return relative.replace(os.sep, "/")


def _warn_advisory_unreadable(reason: str) -> frozenset[str]:
    """Fail closed: print why the advisory list is empty, return no exemptions."""
    print(
        f"WARNING: advisory agent workflow list unavailable ({reason}); "
        "no check is exempted and every non-required check keeps its normal verdict",
        file=sys.stderr,
    )
    return frozenset()


def _is_shallow(repo_dir: str) -> bool:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--is-shallow-repository"],
            cwd=repo_dir,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return result.stdout.strip() == "true"


def _load_advisory_agent_workflows(
    trust_anchor_ref: str = _ADVISORY_TRUST_ANCHOR_REF,
    cwd: str | None = None,
) -> frozenset[str]:
    """Return the advisory workflow file paths stored at ``trust_anchor_ref``.

    Fails closed with a stderr warning naming the reason: git missing, the ref
    absent or unreadable (a shallow clone is named as such), or a list that
    does not parse.
    """
    script_dir = os.path.dirname(os.path.realpath(__file__))
    config_path = _advisory_config_repo_path(script_dir)
    if config_path is None:
        return _warn_advisory_unreadable("the config is not inside a git repository")
    repo_dir = cwd or script_dir
    try:
        result = subprocess.run(
            ["git", "show", f"{trust_anchor_ref}:{config_path}"],
            cwd=repo_dir,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return _warn_advisory_unreadable(f"git failed: {type(exc).__name__}")
    if result.returncode != 0:
        shape = "shallow clone, " if _is_shallow(repo_dir) else ""
        return _warn_advisory_unreadable(f"{shape}cannot read {config_path} at {trust_anchor_ref}")
    try:
        return _parse_advisory_agent_workflows(result.stdout)
    except ValueError as exc:
        return _warn_advisory_unreadable(f"parse error: {exc}")


def _workflow_file_of(context: dict, owner: str, repo: str) -> str | None:
    """Workflow file path of a CheckRun row, or None (StatusContext, other repo)."""
    if context.get("__typename") != "CheckRun":
        return None
    resource = (
        ((context.get("checkSuite") or {}).get("workflowRun") or {}).get("workflow") or {}
    ).get("resourcePath")
    prefix = f"/{owner}/{repo}/actions/workflows/".lower()
    if not isinstance(resource, str) or not owner or not repo:
        return None
    if not resource.lower().startswith(prefix):
        return None
    name = resource[len(prefix) :]
    if not name or "/" in name:
        return None
    return f".github/workflows/{name}"


def _advisory_check_names(
    contexts: list[dict],
    advisory: frozenset[str],
    owner: str,
    repo: str,
) -> set[str]:
    """Check names every row of which comes from a listed workflow.

    Rows dedupe by name, so a name is exempt only when no row of that name is a
    StatusContext or a CheckRun from an unlisted workflow. That closes the
    spoof where an unlisted check reuses a listed job name.
    """
    verdicts: dict[str, list[bool]] = defaultdict(list)
    for ctx in contexts:
        typename = ctx.get("__typename")
        if typename == "CheckRun":
            name = ctx.get("name", "unknown")
        elif typename == "StatusContext":
            name = ctx.get("context", "unknown")
        else:
            continue
        verdicts[name].append(_workflow_file_of(ctx, owner, repo) in advisory)
    return {name for name, flags in verdicts.items() if flags and all(flags)}


def _exempt_advisory_checks(
    failed_non_required: list[str],
    pending_non_required: list[str],
    exempt_names: set[str],
) -> list[str]:
    """Remove exempt names from the non-required buckets; return what moved.

    Only the non-required lists are touched. A listed check that the ruleset
    requires sits in a required bucket and keeps blocking.
    """
    exempted: list[str] = []
    for bucket in (failed_non_required, pending_non_required):
        for name in [n for n in bucket if n in exempt_names]:
            bucket.remove(name)
            exempted.append(name)
    return exempted


def _active_reported_names(contexts: list[dict], skipped_names: list[str]) -> set[str]:
    """Return distinct check names in the rollup excluding SKIP/exempt names.

    A check whose only rollup rows collapsed to SKIP (e.g., a CANCELLED run
    from an earlier push or debounce supersession) has not reported an active
    opinion for the current head commit and must still count as missing if
    the branch ruleset requires it.

    A passing StatusContext is an active opinion even when a CancelledCheckRun
    shares its name: classification lets the CheckRun group decide that name
    and records it as skipped, but the passing status still satisfies the
    required context. A failing or pending status does not rescue the name,
    so it stays missing and blocks.
    """
    distinct_names: set[str] = set()
    passing_status_names: set[str] = set()
    for ctx in contexts:
        typename = ctx.get("__typename")
        if typename == "CheckRun":
            distinct_names.add(ctx.get("name") or "unknown")
        elif typename == "StatusContext":
            name = ctx.get("context") or "unknown"
            distinct_names.add(name)
            if ctx.get("state") in _PASSING_STATUS_STATES:
                passing_status_names.add(name)
    return (distinct_names - set(skipped_names)) | passing_status_names


def _reconcile_missing_required_checks(
    pr: dict,
    owner: str,
    repo: str,
    contexts: list[dict],
    skipped_names: list[str],
    failed_required: list[str],
    pending_required: list[str],
    reasons: list[str],
) -> bool:
    """Reconcile branch ruleset required checks against active rollup checks.

    Returns True when the ruleset lookup succeeded, or when it was not
    attempted because owner, repo, or base_ref is absent (required checks stay
    unverified in that case). Returns False when the ruleset API failed so the
    caller can fail closed on ``ci_passing``.
    """
    base_ref = _base_ref_name(pr)
    if not (owner and repo and base_ref):
        return True
    ruleset_contexts = fetch_ruleset_required_contexts(owner, repo, base_ref)
    if ruleset_contexts is None:
        reasons.append(f"Failed to read required checks from branch ruleset for '{base_ref}'")
        return False
    reported_active = _active_reported_names(contexts, skipped_names)
    for name in find_missing_required(ruleset_contexts, reported_active):
        if name not in failed_required and name not in pending_required:
            pending_required.append(name)
    return True


def _evaluate_ci_checks(
    pr: dict,
    ignore_ci: bool,
    include_non_required: bool,
    reasons: list[str],
    owner: str = "",
    repo: str = "",
    pr_number: int = 0,
    advisory: frozenset[str] = frozenset(),
) -> tuple[list[str], list[str], list[str], list[str], int, bool, int, bool, bool]:
    """Classify rollup contexts and append CI reasons.

    Returns ``(failed_required, pending_required, failed_non_required,
    pending_non_required, passed_checks, ci_passing, rollup_rows,
    pages_complete, ruleset_lookup_failed)``. ``ruleset_lookup_failed`` is
    True when the branch ruleset could not be read, so the required-check
    set is unknown. ``pages_complete`` is True when every status
    context on the latest commit was retrieved (either the inline
    first:100 page was complete, or paginated follow-up calls exhausted
    the list). False when truncation could not be resolved (paginate
    hit the cap, or a follow-up GraphQL error). A truncated snapshot
    can hide a failing required check, so the /pr-review completion
    gate fails closed via ``fetched_pages_complete``.

    ``owner``, ``repo``, and ``pr_number`` are required for the
    paginated follow-up but default to empty/zero for backward
    compatibility with callers that only need the inline-page slice
    (e.g. unit tests that supply a synthetic PR dict).
    """
    failed_required: list[str] = []
    pending_required: list[str] = []
    failed_non_required: list[str] = []
    pending_non_required: list[str] = []
    skipped_names: list[str] = []
    passed_checks = 0
    ci_passing = True
    rollup_rows = 0
    pages_complete = True

    if ignore_ci:
        return (
            failed_required,
            pending_required,
            failed_non_required,
            pending_non_required,
            passed_checks,
            ci_passing,
            rollup_rows,
            pages_complete,
            False,
        )

    contexts: list[dict] = []
    commits = pr.get("commits", {}).get("nodes", [])
    if commits:
        commit_obj = commits[0].get("commit", {}) or {}
        oid = commit_obj.get("oid", "")
        rollup = commit_obj.get("statusCheckRollup")
        if rollup:
            contexts_obj = rollup.get("contexts", {}) or {}
            total_contexts = contexts_obj.get("totalCount")
            contexts = list(contexts_obj.get("nodes", []) or [])
            page_info = contexts_obj.get("pageInfo") or {}

            # Inline first:100 page truncated. Paginate to keep the
            # snapshot exact, mirroring the threads-side fallback in
            # _evaluate_review_threads. If pagination fails or hits
            # the cap, pages_complete stays False so the gate fails
            # closed even if the partial set looks clean.
            if page_info.get("hasNextPage", False) and owner and repo and pr_number and oid:
                logger.info(
                    "op=merge_ready_contexts_paginating pr=%d total=%s inline_nodes=%d",
                    pr_number,
                    total_contexts,
                    len(contexts),
                )
                extras, ok = _paginate_contexts(
                    owner,
                    repo,
                    pr_number,
                    oid,
                    page_info.get("endCursor"),
                )
                contexts.extend(extras)
                pages_complete = ok and total_contexts == len(contexts)
            elif page_info.get("hasNextPage"):
                pages_complete = False
            elif total_contexts is not None:
                pages_complete = total_contexts == len(contexts)

            rollup_rows = len(contexts)
            _classify_check_contexts(
                contexts,
                failed_required=failed_required,
                pending_required=pending_required,
                failed_non_required=failed_non_required,
                pending_non_required=pending_non_required,
                skipped_names=skipped_names,
            )
            exempted = _exempt_advisory_checks(
                failed_non_required,
                pending_non_required,
                _advisory_check_names(contexts, advisory, owner, repo),
            )
            if exempted:
                logger.info(
                    "op=advisory_agent_workflows_exempted pr=%d names=%s",
                    pr_number,
                    ",".join(sorted(set(exempted))),
                )
            # Exempted names are neither blocked nor passed, like SKIP rows.
            skipped_names.extend(exempted)
            passed_checks = _count_passed_checks(
                contexts,
                blocked=(
                    failed_required + pending_required + failed_non_required + pending_non_required
                ),
                skipped=skipped_names,
            )

    ruleset_ok = _reconcile_missing_required_checks(
        pr,
        owner,
        repo,
        contexts,
        skipped_names,
        failed_required,
        pending_required,
        reasons,
    )
    ci_passing = (
        _append_ci_reasons(
            reasons,
            failed_required,
            pending_required,
            failed_non_required,
            pending_non_required,
            include_non_required,
        )
        and ruleset_ok
    )
    return (
        failed_required,
        pending_required,
        failed_non_required,
        pending_non_required,
        passed_checks,
        ci_passing,
        rollup_rows,
        pages_complete,
        not ruleset_ok,
    )


def _append_ci_reasons(
    reasons: list[str],
    failed_required: list[str],
    pending_required: list[str],
    failed_non_required: list[str],
    pending_non_required: list[str],
    include_non_required: bool,
) -> bool:
    """Append human-readable CI reasons for each non-empty bucket.

    Returns ``ci_passing`` (False if any blocking bucket non-empty).
    Required-check failures and pendings always block; non-required block
    only when ``include_non_required`` is set.
    """
    ci_passing = True
    if failed_required:
        reasons.append(
            f"{len(failed_required)} required CI check(s) failed: {', '.join(failed_required)}"
        )
        ci_passing = False
    if pending_required:
        reasons.append(
            f"{len(pending_required)} required CI check(s) pending: {', '.join(pending_required)}"
        )
        ci_passing = False
    if include_non_required and failed_non_required:
        reasons.append(
            f"{len(failed_non_required)} non-required CI check(s) failed: "
            f"{', '.join(failed_non_required)}"
        )
        ci_passing = False
    if include_non_required and pending_non_required:
        reasons.append(
            f"{len(pending_non_required)} non-required CI check(s) pending: "
            f"{', '.join(pending_non_required)}"
        )
        ci_passing = False
    return ci_passing


def _emit_merge_ready_log(
    pr_number: int,
    owner: str,
    repo: str,
    rollup_rows: int,
    blocked_names: list[str],
    unresolved_threads: int,
    can_merge: bool,
    op_start: float,
    baseline: str,
) -> None:
    """Boundary log: one structured INFO line per check_merge_readiness call."""
    logger.info(
        "op=merge_ready pr=%d owner=%s repo=%s rollup_rows=%d "
        "distinct_blocked=%d unresolved_threads=%d baseline=%s can_merge=%s "
        "duration_ms=%d",
        pr_number,
        owner,
        repo,
        rollup_rows,
        len(set(blocked_names)),
        unresolved_threads,
        baseline,
        can_merge,
        int((time.monotonic() - op_start) * 1000),
    )


def _script_commit() -> str:
    """Return the short git SHA of this script's last commit (issue #2443).

    Stamps the readiness verdict with the version of the readiness logic that
    produced it, so a saved CanMerge result can be audited against the exact
    script revision. Returns "unknown" when git is unavailable or the script is
    untracked, for example a shared checkout running an uncommitted copy.
    """

    script = os.path.abspath(__file__)
    env = {**os.environ, "LC_ALL": "C"}
    try:
        root_result = subprocess.run(
            ["git", "-C", os.path.dirname(script), "rev-parse", "--show-toplevel"],
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            check=False,
            timeout=10,
        )
        repo_root = root_result.stdout.strip()
        if root_result.returncode != 0 or not repo_root:
            return "unknown"

        pathspec = os.path.relpath(script, repo_root)
        if pathspec == os.pardir or pathspec.startswith(f"{os.pardir}{os.sep}"):
            return "unknown"

        status_result = subprocess.run(
            ["git", "-C", repo_root, "status", "--porcelain", "--", pathspec],
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            check=False,
            timeout=10,
        )
        if status_result.returncode != 0 or status_result.stdout.strip():
            return "unknown"

        result = subprocess.run(
            [
                "git",
                "-c",
                "log.showSignature=false",
                "-C",
                repo_root,
                "log",
                "-1",
                "--format=%h",
                "--",
                pathspec,
            ],
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            check=False,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    if result.returncode != 0:
        return "unknown"
    return result.stdout.strip() or "unknown"


# ---------------------------------------------------------------------------
# Non-required failure dispositions
# ---------------------------------------------------------------------------

# The one `expires` grammar every interpreter this script runs on parses the
# same way: an extended-format calendar date, optionally an extended-format
# time, optionally fractional seconds, optionally `Z` or a numeric offset.
# Anchored at both ends. `_disposition_unexpired` explains why the subset is
# narrower than `datetime.fromisoformat` will accept on any single version.
#
# Fractional seconds are exactly 3 or 6 digits, not 1 to 6. CPython 3.10 reads
# that field as milliseconds or microseconds and nothing else, while 3.11+
# accepts any width. Measured with 3.10.20 against 3.14.3 on this tree, using
# `2999-01-01T12:30:00.<n digits>+00:00`:
#
#     digits  1     2     3     4     5     6
#     3.10    err   err   ok    err   err   ok
#     3.14    ok    ok    ok    ok    ok    ok
#
# so `.1` is precisely the host-dependent verdict this pattern exists to stop.
_EXPIRES_PATTERN = re.compile(
    r"\d{4}-\d{2}-\d{2}"
    r"(?:[T ]\d{2}:\d{2}:\d{2}(?:\.(?:\d{3}|\d{6}))?(?:Z|[+-]\d{2}:\d{2})?)?\Z"
)

_VALID_DISPOSITIONS = frozenset(
    {
        "known-flaky",
        "infrastructure",
        "unrelated-to-pr",
        "tracked-issue",
    }
)


def _dispositions_file_is_tracked(dispositions_file: str) -> bool:
    """True when git tracks the registry file, which is what makes it trusted.

    An untracked registry is refused rather than read, and the reason is not
    tidiness. In an installed-plugin consumer the shipped path does not exist
    at all, so a PR that gets the review agent to write one, by prompt
    injection into a file that agent reads, would be authoring its own
    dispositions and could then waive its own failing security check
    (CWE-829, CWE-284).

    The completion gate does not stop that on its own. Its command-trust check
    records untracked work-tree files in ``skipped_untracked_files`` and does
    not compare them, precisely because an untracked file is normally the
    operator's own state. That carve-out is right for the gate and wrong for
    this reader, so the reader refuses what the gate declines to verify. The
    two together give the property that matters: a registry is honored only
    when it is tracked, and a tracked one is byte-compared against the trusted
    ref before any criterion runs.

    The path is passed as an explicit ``:(literal)`` pathspec, matching
    ``_tracked_subset`` in ``run_completion_gate.py``: git reads pathspec
    magic from a leading ``:`` even after ``--``, so a file literally named
    ``:(glob)evil.json`` would otherwise never match its own path.

    Fails closed. A nonzero exit, a timeout, a missing git, or a path outside
    any repository all return False, which loads an empty registry and leaves
    every non-required failure blocking.
    """
    absolute = os.path.abspath(dispositions_file)
    directory = os.path.dirname(absolute) or "."
    try:
        result = subprocess.run(
            ["git", "ls-files", "--error-unmatch", "--", f":(literal){absolute}"],
            cwd=directory,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return result.returncode == 0


def _load_dispositions(dispositions_file: str | None) -> dict[str, object]:
    """Load per-check dispositions from a JSON file.

    Expected format::

        {
          "Check Name": {
            "disposition": "known-flaky|infrastructure|unrelated-to-pr|tracked-issue",
            "reason": "human explanation",
            "expires": "2026-12-01",
            "pull_requests": [5433, 5460]
          }
        }

    ``disposition``, ``reason``, and ``expires`` are required on every entry.
    ``pull_requests`` is optional. ``_disposition_accepts`` is the authority
    on what each field has to hold and on what happens when one does not.

    Returns an empty dict when the file is absent, unreadable, or untracked.
    ``_dispositions_file_is_tracked`` explains why an untracked registry is
    refused rather than read; an empty dict disposes nothing, so every
    non-required failure keeps blocking.
    """
    if not dispositions_file:
        return {}
    if not _dispositions_file_is_tracked(dispositions_file):
        return {}
    try:
        with open(dispositions_file, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(data, dict):
        return {}
    return data


def _disposition_unexpired(entry: dict[str, object], now: datetime) -> bool:
    """Return True when ``entry`` carries an ``expires`` still ahead of ``now``.

    The accepted grammar is ``_EXPIRES_PATTERN``: an extended-format calendar
    date, optionally followed by an extended-format time and an optional
    ``Z`` or numeric offset. A bare date means midnight on that date, and a
    timestamp with no offset is read as UTC. A missing, non-string,
    off-grammar, or already-passed value returns False.

    The regex runs first, and it is the point of the function rather than
    belt-and-braces. ``datetime.fromisoformat`` is not the same parser across
    the versions this script runs on: CPython 3.11 widened it to most of ISO
    8601, so measured against 3.10.20 and 3.14.3, ``29990101`` and
    ``2999-W01-1`` parse on the newer one and raise ``ValueError`` on the
    older. Handing it the raw value would let one registry produce different
    merge verdicts depending on the host that read it, silently, in the
    direction of treating a live entry as expired. Anchoring to a subset both
    versions parse identically makes the answer the same everywhere, and
    rejects the ambiguous spellings on every host rather than on some.

    A trailing ``Z`` is rewritten to ``+00:00`` after the match, the same
    normalization ``_parse_rfc3339_utc`` applied,
    because ``fromisoformat`` only learned the zulu suffix in 3.11 as well.
    """
    expires = entry.get("expires")
    if not isinstance(expires, str) or not _EXPIRES_PATTERN.match(expires):
        return False
    normalized = expires[:-1] + "+00:00" if expires.endswith("Z") else expires
    try:
        deadline = datetime.fromisoformat(normalized)
    except ValueError:
        return False
    if deadline.tzinfo is None:
        deadline = deadline.replace(tzinfo=_UTC)
    return deadline > now


def _disposition_covers_pr(entry: dict[str, object], pr_number: int | None) -> bool:
    """Return True when ``entry`` applies to the PR under test.

    An entry with no ``pull_requests`` key applies to every PR. When the key
    is present the value must be a list of ints that holds ``pr_number``.
    Anything else returns False: a non-list value, a list holding a non-int
    (``bool`` included, since ``isinstance(True, int)`` is True in Python),
    a list that omits the PR, and a ``pr_number`` of None, which cannot be
    shown to be a member of anything.
    """
    if "pull_requests" not in entry:
        return True
    allowed = entry["pull_requests"]
    if not isinstance(allowed, list):
        return False
    if any(isinstance(n, bool) or not isinstance(n, int) for n in allowed):
        return False
    return pr_number in allowed


def _disposition_accepts(
    entry: object,
    pr_number: int | None,
    now: datetime,
) -> bool:
    """Return True when one disposition entry clears every bound.

    Four bounds. All must hold. Any one that fails rejects the entry, and a
    rejected entry leaves its check undisposed exactly as if the file carried
    no entry for that check at all.

    - ``disposition`` is a string in ``_VALID_DISPOSITIONS``.
    - ``reason`` is a non-empty string.
    - ``expires`` is an ISO 8601 date or date-time still in the future.
      Required on every entry rather than optional, because an optional
      expiry is the one a future entry silently omits, and an entry bound
      only to a check name accepts every later failure of that check
      forever, including a real one.
    - ``pull_requests``, when present, holds ``pr_number``. Absent means the
      entry applies to any PR, which stays useful for a genuinely repo-wide
      infrastructure failure but has to be a deliberate choice rather than
      the accidental default.

    ``expires`` gates every entry and ``pull_requests`` narrows an entry
    further, so the two compose as AND: an unexpired entry scoped to other
    PRs rejects, and so does a listed PR on an expired entry.

    Nothing here binds an entry to a specific upstream finding. This script
    sees a check name from GitHub's check rollup and never the finding a
    scanner reported under that name, so a finding id written into ``reason``
    is an audit trail for a human reader, not a bound this function enforces.
    """
    if not isinstance(entry, dict):
        return False
    disposition = entry.get("disposition")
    if not isinstance(disposition, str) or disposition not in _VALID_DISPOSITIONS:
        return False
    reason = entry.get("reason")
    if not isinstance(reason, str) or not reason.strip():
        return False
    return _disposition_unexpired(entry, now) and _disposition_covers_pr(entry, pr_number)


def _check_nonrequired_dispositions(
    failed_non_required: list[str],
    dispositions_file: str | None,
    pr_number: int | None = None,
) -> list[str]:
    """Return failed non-required check names without an accepted disposition.

    ``_disposition_accepts`` decides each entry and documents the four bounds.
    ``pr_number`` is the PR under test; leaving it None rejects every entry
    that carries a ``pull_requests`` allowlist, because membership in that
    list cannot be shown without it.
    """
    if not failed_non_required:
        return []
    dispositions = _load_dispositions(dispositions_file)
    now = datetime.now(_UTC)
    return [
        name
        for name in failed_non_required
        if not _disposition_accepts(dispositions.get(name), pr_number, now)
    ]


# Add a reason when the baseline is stale or unreadable, and say which it was.
def _evaluate_baseline(
    pr_state: str, head_sha: str, target: tuple[str, int], reasons: list[str]
) -> Literal["fresh", "skipped", "stale", "unknown"]:
    if pr_state != "OPEN":
        return "skipped"
    try:
        reason = stale_baseline_reason(*target, head_sha)
    except BaselineLookupError as exc:
        reasons.append(f"Could not check for a stale baseline: {exc}")
        return "unknown"
    if not reason:
        return "fresh"
    reasons.append(reason)
    return "stale"


def check_merge_readiness(
    owner: str,
    repo: str,
    pr_number: int,
    ignore_ci: bool = False,
    ignore_threads: bool = False,
    include_non_required: bool = False,
    dispositions_file: str | None = None,
    is_bot: bool = False,
    expected_head_sha: str = "",
    output_format: str = "json",
) -> dict:
    """Check if a PR is ready to merge. Sergeant orchestrator.

    ``expected_head_sha`` pins the head the caller reviewed. The query is one
    snapshot, so a head that differs from the pin makes every verdict in this
    result describe a commit the caller never saw, and the PR is not ready.
    """
    op_start = time.monotonic()
    pr = _fetch_pr_data(owner, repo, pr_number, op_start, output_format)

    reasons: list[str] = []
    _evaluate_head_pin(pr, expected_head_sha, reasons)
    merge_state = _merge_state_status(pr)
    mergeable = _evaluate_pr_state(pr, reasons)
    unresolved_count, total_threads, threads_pages_complete, threads = _evaluate_review_threads(
        pr,
        ignore_threads,
        reasons,
        owner,
        repo,
        pr_number,
    )
    (
        failed_required,
        pending_required,
        failed_non_required,
        pending_non_required,
        passed_checks,
        ci_passing,
        rollup_rows,
        contexts_pages_complete,
        ruleset_lookup_failed,
    ) = _evaluate_ci_checks(
        pr,
        ignore_ci,
        include_non_required,
        reasons,
        owner=owner,
        repo=repo,
        pr_number=pr_number,
        # `ignore_ci` skips CI classification, so the trusted list is not read.
        advisory=frozenset() if ignore_ci else _load_advisory_agent_workflows(),
    )
    _append_blocked_reason(
        pr,
        reasons,
        cause_confirmed=bool(
            pr.get("isDraft") or mergeable == "CONFLICTING" or failed_required or pending_required
        ),
    )
    # Non-required disposition check: undisposed failures block merge
    undisposed = _check_nonrequired_dispositions(
        failed_non_required,
        dispositions_file,
        pr_number,
    )
    if undisposed:
        reasons.append(
            f"{len(undisposed)} non-required check(s) failed without "
            f"disposition: {', '.join(undisposed)}"
        )
    if not contexts_pages_complete:
        reasons.append("Incomplete CI check data")
    baseline = _evaluate_baseline(
        pr["state"], pr.get("headRefOid") or "", (f"{owner}/{repo}", pr_number), reasons
    )
    can_merge = len(reasons) == 0
    fetched_pages_complete = threads_pages_complete and contexts_pages_complete
    thread_fixes = summarize_thread_fixes(threads, str(pr.get("headRefOid") or ""), ".")
    _emit_merge_ready_log(
        pr_number,
        owner,
        repo,
        rollup_rows,
        failed_required + pending_required + failed_non_required + pending_non_required,
        unresolved_count,
        can_merge,
        op_start,
        baseline,
    )
    result = {
        "Success": True,
        "ScriptCommit": _script_commit(),
        "CanMerge": can_merge,
        "PullRequest": pr_number,
        "Owner": owner,
        "Repo": repo,
        "State": pr["state"],
        "IsDraft": pr.get("isDraft", False),
        "Mergeable": mergeable,
        "MergeStateStatus": merge_state,
        "HeadSha": pr.get("headRefOid") if isinstance(pr.get("headRefOid"), str) else "",
        "BaseRef": _base_ref_name(pr),
        "DefaultBranch": _default_branch_name(pr),
        "StaleDirtySuspected": stale_dirty_suspected(mergeable or "", merge_state),
        "UnresolvedThreads": unresolved_count,
        "TotalThreads": total_threads,
        "ResolvedThreadFixes": thread_fixes,
        "FailedRequiredChecks": failed_required,
        "PendingRequiredChecks": pending_required,
        "FailedNonRequiredChecks": failed_non_required,
        "UndisposedNonRequiredFailures": undisposed,
        "PendingNonRequiredChecks": pending_non_required,
        "PassedChecks": passed_checks,
        "CIPassing": ci_passing,
        "IncludeNonRequired": include_non_required,
        "fetched_pages_complete": fetched_pages_complete,
        "RulesetLookupFailed": ruleset_lookup_failed,
        "StaleBaseline": baseline == "stale",
        "BaselineLookupFailed": baseline == "unknown",
        "Reasons": reasons,
    }
    result["Tier"] = classify_tier(result, is_bot=is_bot)
    return result


# ---------------------------------------------------------------------------
# Tier classification (issue #4899)
# ---------------------------------------------------------------------------

# Total classifier: every PR maps to exactly one tier.  Merge-path states
# (BEHIND, BLOCKED, DIRTY, SKIP, UNSUPPORTED, STACKED) are separated from work-needed
# tiers (T1-T5) so callers never invent ad-hoc buckets.

_TIER_ORDER = (
    "T1",
    "T2",
    "T3",
    "T4",
    "T5",
    "BEHIND",
    "BLOCKED",
    "DIRTY",
    "SKIP",
    "UNSUPPORTED",
    "STACKED",
)

# Merge-path states resolved by lookup (no branching needed).
_MERGE_STATE_TIERS: dict[str, str] = {
    "BEHIND": "BEHIND",
    "DIRTY": "DIRTY",
}


def _has_ci_failures(result: dict[str, Any]) -> bool:
    """True when a required check failed or a non-required failure is undisposed."""
    return (
        len(result.get("FailedRequiredChecks") or []) > 0
        or len(result.get("UndisposedNonRequiredFailures") or []) > 0
    )


def _merge_state_gate_tier(merge_state: str, has_work: bool) -> str | None:
    """Return the tier a merge state fixes before the work tiers, or None.

    ``BEHIND`` and ``DIRTY`` come from :data:`_MERGE_STATE_TIERS`.  ``BLOCKED``
    with no CI failure and no thread has no work this loop can do: it waits on
    a gate outside the loop (issue #5549).  ``BLOCKED`` with a failure or
    thread returns None so it reaches the work tiers, because in a repository
    that requires resolved threads and passing checks, those are exactly what
    GitHub reports as ``BLOCKED``.

    A state outside the executable allowlist and not ``BLOCKED`` (``UNKNOWN``,
    a missing value, or a value GitHub adds later) is ``UNSUPPORTED``, returned
    before the work tiers so it never classifies T2 or T3 for a state this
    script has no merge path for.  ``BLOCKED`` is not in
    :data:`_SUPPORTED_MERGE_STATES` on purpose: that set feeds ``CanMerge``,
    and a ``BLOCKED`` PR must stay unmergeable.
    """
    if merge_state in _MERGE_STATE_TIERS:
        return _MERGE_STATE_TIERS[merge_state]
    if merge_state == "BLOCKED":
        return None if has_work else "BLOCKED"
    if merge_state not in _SUPPORTED_MERGE_STATES:
        return "UNSUPPORTED"
    return None


def _base_ref_gate(result: dict[str, Any]) -> bool:
    """True when the PR provably targets the repository default branch.

    ``classify_tier`` reaches ``T1`` only through this gate (issue #6201).
    pr-autofix lands a T1 PR with a squash merge, and a squash merge folds a
    PR into its *base*.  For a stacked PR the base is the parent PR's branch,
    so landing it collapses the stack into the parent instead of reaching the
    default branch.  A base that cannot be compared (either name missing) is
    refused for the same reason the merge-state allowlist refuses an unknown
    state: nothing here has proved the merge lands where the caller expects.

    ``CanMerge`` is deliberately unaffected.  ``merge_pr.py`` gates every
    downstack member of a stack through this script's exit code, and a stacked
    member is mergeable in that flow; only the unattended T1 route is unsafe.
    """
    base = result.get("BaseRef") or ""
    default = result.get("DefaultBranch") or ""
    return bool(base) and bool(default) and base == default


def classify_tier(result: dict[str, Any], *, is_bot: bool = False) -> str:
    """Return the canonical tier for a merge-readiness result.

    Parameters
    ----------
    result:
        The dict returned by :func:`check_merge_readiness`.
    is_bot:
        Whether the PR author is a bot.  Bot PRs with any failure are T5.

    Returns
    -------
    str
        One of the values in :data:`_TIER_ORDER`.

    Totality
    --------
    Every ``mergeStateStatus`` GitHub can report reaches exactly one tier, and
    no value reaches ``T1`` unless the caller has a merge path for it (issue
    #4899 reopen). ``BEHIND`` and ``DIRTY`` take their own merge-path tiers
    from :data:`_MERGE_STATE_TIERS`. ``BLOCKED`` takes its own tier only when
    the PR has no CI failure and no unresolved thread; with either, it reaches
    the work tiers (``T2``, ``T3``, ``T4``, ``T5``) but never ``T1``, because
    ``CanMerge`` is false for it (issue #5549). The three states
    ``pr-autofix.md`` names a merge script for, :data:`_SUPPORTED_MERGE_STATES`
    (``CLEAN``, ``HAS_HOOKS``, ``UNSTABLE``), reach ``T1`` when ``CanMerge`` is
    true and a work tier (``T2``, ``T3``, ``T4``, ``T5``) otherwise. Every
    other value, ``UNKNOWN`` and a missing value today plus anything GitHub
    adds later, returns the terminal ``UNSUPPORTED`` tier.

    ``StaleBaseline`` returns ``BEHIND`` for every PR that would otherwise reach
    ``T1``, ``STACKED``, or a work tier, because the base update comes first
    (issue #7896). The merge-state tiers above still win.

    ``STACKED`` is the terminal tier for a PR that would be ``T1`` except that
    its base branch is not the repository default branch, or that base cannot be
    compared (issue #6201).  Work tiers and merge-state tiers are unchanged for
    such a PR: CI and thread fixes apply to a stacked PR as to any other, and
    ``BEHIND``/``DIRTY`` keep their repair tiers.  Only the merge step is
    unsafe, so ``STACKED`` replaces ``T1`` and nothing else.

    ``UNSUPPORTED`` is its own tier rather than a fall-through to ``T4``
    because the work tiers name work the caller can do and there is none here.
    Such a PR routinely carries zero unresolved threads and zero CI failures,
    and ``pr-autofix.md`` routes ``T3`` and ``T4`` into the round-cap thread-fix
    loop, which would then have no action to take and would terminate only by
    burning the round cap and posting an escalation comment. Its own arm in
    that document disarms auto-merge and stops.
    """
    # --- Non-actionable states (SKIP) ---
    if result.get("IsDraft") or (result.get("State") or "").upper() in ("CLOSED", "MERGED"):
        return "SKIP"

    # --- Merge-state gates (lookup, idle BLOCKED, UNSUPPORTED) ---
    merge_state = result.get("MergeStateStatus") or ""
    has_ci_failures = _has_ci_failures(result)
    has_threads = (result.get("UnresolvedThreads") or 0) > 0
    gated = _merge_state_gate_tier(merge_state, has_ci_failures or has_threads)
    if gated:
        return gated
    # GitHub reports CLEAN here when it does not require up-to-date branches
    # (issue #7896). The remedy is the BEHIND one: update the branch.
    if result.get("StaleBaseline"):
        return "BEHIND"

    # --- Work-needed tiers ---
    # T5: bot PRs with any issue
    if is_bot and (has_ci_failures or has_threads):
        return "T5"

    # T1: merge-ready.  Only _SUPPORTED_MERGE_STATES reach this far, so this
    # arm covers CLEAN, HAS_HOOKS, and UNSTABLE-with-dispositions.
    # BLOCKED is excluded even if a caller passes CanMerge=True (issue #5549).
    # A merge-ready PR whose base is not the default branch is STACKED, not T1
    # (issue #6201): the squash merge would land it on the parent branch.
    if result.get("CanMerge") and merge_state in _SUPPORTED_MERGE_STATES:
        return "T1" if _base_ref_gate(result) else "STACKED"

    # T4/T2/T3: classify by failure type
    if has_ci_failures and has_threads:
        return "T4"
    if has_ci_failures:
        return "T2"
    if has_threads:
        return "T3"

    # Fallback: pending checks count as T2 (CI work needed).
    if len(result.get("PendingRequiredChecks") or []) > 0:
        return "T2"

    # Edge: the merge state is executable and all checks pass with no threads,
    # yet CanMerge is False for another reason (draft handled above, so this is
    # a non-OPEN state, an UNKNOWN/CONFLICTING mergeable, or a reason a later
    # gate appended).  T4 means investigate; it is deliberately not T1.
    return "T4"


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Check if a PR is ready to merge.",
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
        "--ignore-ci",
        action="store_true",
        help="Skip CI check verification",
    )
    parser.add_argument(
        "--ignore-threads",
        action="store_true",
        help="Skip unresolved thread check",
    )
    parser.add_argument(
        "--include-non-required",
        action="store_true",
        help="Non-required check failures also block merge",
    )
    parser.add_argument(
        "--dispositions-file",
        default=None,
        help="JSON file with per-check dispositions for non-required failures",
    )
    parser.add_argument(
        "--is-bot",
        action="store_true",
        help="Indicate the PR author is a bot (affects tier classification)",
    )
    parser.add_argument(
        "--expected-head-sha",
        default="",
        help="Head SHA the caller reviewed. A different head makes the PR not ready.",
    )
    add_output_format_arg(parser)
    return parser


# After the reasons: a caller that shortens stderr keeps its start.
def _warn_absent_changes(result: Record, stream: TextIO) -> None:
    for fix in result["ResolvedThreadFixes"]["References"]:
        print(advisory(fix["ThreadId"], fix["Path"], fix["Sha"], fix["Detail"]), file=stream)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    assert_gh_authenticated()
    output_format = get_output_format(args.output_format)

    resolved = resolve_repo_params(args.owner, args.repo)
    owner = resolved.owner
    repo = resolved.repo

    result = check_merge_readiness(
        owner,
        repo,
        args.pull_request,
        ignore_ci=args.ignore_ci,
        ignore_threads=args.ignore_threads,
        include_non_required=args.include_non_required,
        dispositions_file=args.dispositions_file,
        is_bot=args.is_bot,
        expected_head_sha=args.expected_head_sha,
        output_format=output_format,
    )

    # The verdict lines are the whole answer in human output, and a side note
    # to the JSON object otherwise.
    verdict_stream = sys.stdout
    if output_format == "json":
        print(json.dumps(result, indent=2))
        verdict_stream = sys.stderr
    else:
        # A character outside stdout's encoding is replaced, so it cannot change the exit code.
        reconfigure = getattr(sys.stdout, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(errors="replace")

    if result["CanMerge"]:
        print(f"PR #{args.pull_request} is READY to merge", file=verdict_stream)
        _warn_absent_changes(result, verdict_stream)
        return 0

    print(f"PR #{args.pull_request} is NOT ready to merge", file=verdict_stream)
    for reason in result["Reasons"]:
        print(f"  - {reason}", file=verdict_stream)
    _warn_absent_changes(result, verdict_stream)
    # Each lookup failure adds exactly one reason. When they are the only reasons,
    # readiness is unknown and the caller may retry (ADR-035: 3). Any other
    # reason is a definite block, so retrying cannot help and exit 1 stands.
    failed_lookups = sum(
        bool(result.get(key)) for key in ("RulesetLookupFailed", "BaselineLookupFailed")
    )
    if failed_lookups and len(result["Reasons"]) == failed_lookups:
        return 3
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
