#!/usr/bin/env python3
"""Guards that run before a pull request can merge.

Two guards share this module. The first disarms auto-merge before the final
review thread is resolved. The second refuses a merge that lands a violation
baseline measured on an old base (issue #7896); see the note above
``_BASELINE_FILE``. They share a file because the Hermes delivery pack is at its
file cap; move the second to its own module when the pack has a free slot.
"""

from __future__ import annotations

import os
import re
import sys
from typing import TYPE_CHECKING, Any, NoReturn, TypeAlias, cast
from urllib.parse import quote

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from skill_bootstrap import ensure_plugin_paths

ensure_plugin_paths(__file__)

from github_core.api import gh_api_get, gh_graphql, sanitize_failure_detail

if TYPE_CHECKING:
    from collections.abc import Mapping

_Json: TypeAlias = "dict[str, _Json] | list[_Json] | str | int | float | None"

_THREAD_CONTEXT_QUERY = """\
query($threadId: ID!) {
    node(id: $threadId) {
        ... on PullRequestReviewThread {
            id
            isResolved
            pullRequest {
                id
                number
                state
                headRefOid
                baseRefName
                baseRefOid
                autoMergeRequest {
                    enabledAt
                    mergeMethod
                }
                repository {
                    name
                    owner {
                        login
                    }
                }
            }
        }
    }
}"""

_UNRESOLVED_THREADS_QUERY = """\
query($owner: String!, $name: String!, $prNumber: Int!, $cursor: String) {
    repository(owner: $owner, name: $name) {
        pullRequest(number: $prNumber) {
            reviewThreads(first: 100, after: $cursor) {
                pageInfo {
                    hasNextPage
                    endCursor
                }
                nodes {
                    id
                    isResolved
                }
            }
        }
    }
}"""

_DISABLE_MUTATION = """\
mutation($pullRequestId: ID!) {
    disablePullRequestAutoMerge(input: {pullRequestId: $pullRequestId}) {
        pullRequest {
            id
            number
            autoMergeRequest {
                enabledAt
            }
        }
    }
}"""

_MAX_PAGES = 50


def _thread_context(thread_id: str) -> dict[str, Any] | None:
    data = gh_graphql(_THREAD_CONTEXT_QUERY, {"threadId": thread_id})
    node = data.get("node")
    return node if isinstance(node, dict) else None


def _fetch_unresolved_thread_ids(
    owner: str,
    repo: str,
    pr_number: int,
) -> tuple[list[str], bool]:
    unresolved: list[str] = []
    cursor: str | None = None

    for _ in range(_MAX_PAGES):
        variables: dict[str, Any] = {
            "owner": owner,
            "name": repo,
            "prNumber": pr_number,
        }
        if cursor:
            variables["cursor"] = cursor

        data = gh_graphql(_UNRESOLVED_THREADS_QUERY, variables)
        review_threads = data.get("repository", {}).get("pullRequest", {}).get("reviewThreads")
        if not isinstance(review_threads, dict):
            return unresolved, False

        for node in review_threads.get("nodes", []) or []:
            if isinstance(node, dict) and not node.get("isResolved", True):
                thread_id = node.get("id")
                if isinstance(thread_id, str):
                    unresolved.append(thread_id)

        page_info = review_threads.get("pageInfo", {}) or {}
        if not page_info.get("hasNextPage", False):
            return unresolved, True
        cursor = page_info.get("endCursor")
        if not cursor:
            return unresolved, False

    return unresolved, False


def _disable_auto_merge(pull_request_id: str) -> bool:
    data = gh_graphql(_DISABLE_MUTATION, {"pullRequestId": pull_request_id})
    payload = data.get("disablePullRequestAutoMerge")
    pull_request = payload.get("pullRequest") if isinstance(payload, dict) else None
    if not isinstance(pull_request, dict):
        raise RuntimeError("disablePullRequestAutoMerge returned no pullRequest payload")
    return pull_request.get("autoMergeRequest") is None


def identity_mismatches(
    pull_request: dict[str, Any],
    expected: dict[str, str] | None,
) -> list[str]:
    """Name each live PR identity field that differs from the caller's expectation.

    ``expected`` carries the head SHA, base ref, and base SHA captured by the
    readiness cycle. This helper reports no mismatch for an empty expectation;
    the guard entry point refuses an empty binding before it gets here. When
    any is supplied the PR must also still be OPEN: a merged PR keeps its head
    SHA, so a SHA match alone cannot prove the session still owns a live branch.
    """
    if not expected:
        return []
    comparisons = (
        ("head SHA", expected.get("head_sha"), pull_request.get("headRefOid")),
        ("base ref", expected.get("base_ref"), pull_request.get("baseRefName")),
        ("base SHA", expected.get("base_sha"), pull_request.get("baseRefOid")),
    )
    mismatches = [label for label, want, actual in comparisons if want and want != actual]
    if pull_request.get("state") != "OPEN":
        mismatches.insert(0, "state")
    return mismatches


def _has_identity_binding(expected: dict[str, str] | None) -> bool:
    """True when the caller bound at least one of head SHA, base ref, base SHA.

    Any one field is accepted so a caller that captured only the base ref still
    gets the OPEN-state check ``identity_mismatches`` adds for every binding,
    which refuses a merged or closed PR. Only a SHA binding detects a moved
    head, which is why the skill docs and pr-autofix pass ``--expected-head-sha``.
    """
    if not expected:
        return False
    return any(expected.get(key) for key in ("head_sha", "base_ref", "base_sha"))


def _pull_request_identity(pull_request: dict[str, Any]) -> tuple[str, str, int, str]:
    repository = pull_request.get("repository")
    owner_data = repository.get("owner") if isinstance(repository, dict) else None
    owner = owner_data.get("login") if isinstance(owner_data, dict) else None
    repo = repository.get("name") if isinstance(repository, dict) else None
    pr_number = pull_request.get("number")
    pr_id = pull_request.get("id")
    if not isinstance(owner, str) or not isinstance(repo, str):
        raise RuntimeError("thread pull request repository is incomplete")
    if not isinstance(pr_number, int) or not isinstance(pr_id, str):
        raise RuntimeError("thread pull request identity is incomplete")
    return owner, repo, pr_number, pr_id


def guard_auto_merge_before_final_thread_resolution(
    thread_id: str,
    expected_identity: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Disable armed auto-merge if resolving ``thread_id`` would unblock merge.

    ``expected_identity`` must bind at least one of ``head_sha``, ``base_ref``,
    or ``base_sha``; an empty binding raises ``RuntimeError`` before any call.
    The live PR must still match it before anything is counted or disabled. A
    mismatch raises ``RuntimeError`` with no mutation, so a stale session cannot
    disarm auto-merge on a PR that moved.
    """
    if not _has_identity_binding(expected_identity):
        raise RuntimeError(
            "expected identity needs at least one of head_sha, base_ref, base_sha; "
            "auto-merge left untouched"
        )
    context = _thread_context(thread_id)
    if context is None:
        return {"action": "NOOP", "reason": "thread_not_found"}
    if context.get("isResolved"):
        return {"action": "NOOP", "reason": "thread_already_resolved"}

    pull_request = context.get("pullRequest")
    if not isinstance(pull_request, dict):
        raise RuntimeError("thread has no pull request context")

    mismatches = identity_mismatches(pull_request, expected_identity)
    if mismatches:
        raise RuntimeError(
            f"pull request identity changed ({', '.join(mismatches)}); auto-merge left untouched"
        )

    owner, repo, pr_number, pr_id = _pull_request_identity(pull_request)

    unresolved_ids, fetched_pages_complete = _fetch_unresolved_thread_ids(
        owner,
        repo,
        pr_number,
    )
    if not fetched_pages_complete:
        raise RuntimeError("could not prove unresolved review thread count")

    result: dict[str, Any] = {
        "pull_request": pr_number,
        "unresolved_count": len(unresolved_ids),
        "fetched_pages_complete": fetched_pages_complete,
        "auto_merge_was_armed": pull_request.get("autoMergeRequest") is not None,
    }

    if thread_id not in unresolved_ids:
        raise RuntimeError("final unresolved thread changed before resolution")
    if len(unresolved_ids) != 1:
        return {"action": "NOOP", "reason": "not_final_thread", **result}

    auto_merge = pull_request.get("autoMergeRequest")
    if not isinstance(auto_merge, dict):
        return {"action": "NOOP", "reason": "auto_merge_not_armed", **result}

    if not _disable_auto_merge(pr_id):
        raise RuntimeError("disablePullRequestAutoMerge did not clear autoMergeRequest")

    return {
        "action": "DISABLED",
        "reason": "final_thread_would_unblock_armed_auto_merge",
        "merge_method": auto_merge.get("mergeMethod"),
        "enabled_at": auto_merge.get("enabledAt"),
        **result,
    }


# A ratchet baseline is a number, or a list, that is true for one tree. A PR that
# edits one had it checked against the base as it was at the PR's last push. If
# the base moved since, the landed tree can hold more violations than the new
# baseline allows, and every later branch then fails a check it did not break
# (issue #7896: a baseline of 218 merged onto a tree that measured 220). GitHub
# refuses such a merge only when the repository requires up-to-date branches,
# which costs every PR a base merge. This guard costs one only to a PR that edits
# a baseline. It reads the GitHub API alone, so it needs no checkout and no
# knowledge of how any one ratchet counts.
#
# Known limits. The base can move in the seconds between this check and the merge
# call. A merge from the GitHub UI or a raw ``gh`` call, and auto-merge armed
# before a later push added the baseline edit, run none of these scripts. Pins
# kept in code, such as a count constant in a test helper, are not matched.
#
# ``x_count_baseline.txt``, ``portability_baseline.json``, ``.jscpd-baseline.json``.
# The suffix list keeps code such as ``baseline_helpers.py`` out. A size budget such
# as ``skill_description_budget.json`` caps a total over the tree, so it goes stale
# the same way; its suffix list leaves out workflows such as ``context-budget.yml``.
_BASELINE_FILE = re.compile(
    r"(?:^|[/._-])(?:baseline\.(?:txt|json|ya?ml)|budget\.(?:txt|json))$", re.IGNORECASE
)

_PAGE_SIZE = 100
# GitHub lists at most 3000 files for one pull request.
_FILES_MAX_PAGES = 30
_FILES_NAMED = 3


class BaselineLookupError(RuntimeError):
    """GitHub did not answer, so whether the merge is safe is unknown."""

    def __init__(self, detail: str) -> None:
        super().__init__(sanitize_failure_detail(detail))


def _unknown(detail: str) -> NoReturn:
    raise BaselineLookupError(detail)


def _get(endpoint: str, what: str) -> _Json:
    payload, error = gh_api_get(endpoint)
    if error:
        _unknown(f"{what} failed: {error}")
    return cast("_Json", payload)


def _field(data: _Json, key: str) -> _Json:
    return data.get(key) if isinstance(data, dict) else None


# The base branch and the changed file count of the pull request.
def _pull(repo_flag: str, pr: int) -> tuple[str, int]:
    data = _get(f"repos/{repo_flag}/pulls/{pr}", f"reading PR #{pr}")
    ref = _field(_field(data, "base"), "ref")
    changed = str(_field(data, "changed_files"))
    if not isinstance(ref, str) or not ref or not changed.isdecimal():
        _unknown(f"PR #{pr} response lacks its base branch or file count")
    return ref, int(changed)


def _behind_by(repo_flag: str, base: str, head_sha: str) -> int:
    endpoint = f"repos/{repo_flag}/compare/{quote(base, safe='/')}...{head_sha}"
    data = _get(endpoint, f"comparing {head_sha[:12]} with {base}")
    behind = str(_field(data, "behind_by"))
    if not behind.isdecimal():
        _unknown(f"compare with {base} returned no behind_by count")
    return int(behind)


# The paths and the number of entries read. A rename adds its old path too.
def _changed_paths(repo_flag: str, pr: int) -> tuple[list[str], int]:
    paths: list[str] = []
    entries = 0
    for page in range(1, _FILES_MAX_PAGES + 1):
        endpoint = f"repos/{repo_flag}/pulls/{pr}/files?per_page={_PAGE_SIZE}&page={page}"
        items = _get(endpoint, f"listing files of PR #{pr}")
        if not isinstance(items, list):
            _unknown(f"file list of PR #{pr} was not a JSON array")
        entries += len(items)
        for item in items:
            name = _field(item, "filename")
            if not isinstance(name, str) or not name:
                _unknown(f"file list of PR #{pr} holds a malformed entry")
            paths.append(name)
            old_name = _field(item, "previous_filename")
            if isinstance(old_name, str):
                paths.append(old_name)
        if len(items) < _PAGE_SIZE:
            break
    return paths, entries


# Describe the baseline files the PR edits; empty when it edits none. A list
# shorter than the PR's own file count may hide a baseline, so it counts as an
# edit. A direct merge of such a PR still passes on a fresh base.
def _baseline_edit(repo_flag: str, pr: int, changed_files: int) -> str:
    paths, entries = _changed_paths(repo_flag, pr)
    found = sorted({path for path in paths if _BASELINE_FILE.search(path)})
    if found:
        # The PR author picks these names, so one could forge a line of output.
        names = ", ".join(sanitize_failure_detail(path) for path in found[:_FILES_NAMED])
        more = f" and {len(found) - _FILES_NAMED} more" if len(found) > _FILES_NAMED else ""
        return f"edits baseline file(s) {names}{more}"
    if entries < changed_files:
        return f"may edit a baseline file (GitHub listed {entries} of {changed_files} files)"
    return ""


# Name each line of history the merge lands that ``head_sha`` lacks.
def _missing_from_head(
    repo_flag: str, trunk: str, head_sha: str, downstack: Mapping[int, str]
) -> list[str]:
    bases = {trunk: trunk, **{sha: f"PR #{number}" for number, sha in downstack.items()}}
    behind = {name: _behind_by(repo_flag, ref, head_sha) for ref, name in bases.items()}
    return [f"{count} commit(s) behind {name}" for name, count in behind.items() if count]


def stale_baseline_reason(
    repo_flag: str, pr: int, head_sha: str, downstack: Mapping[int, str] | None = None
) -> str:
    """Say why merging ``head_sha`` now could land a wrong baseline.

    ``downstack`` maps each unmerged PR that a stack merge lands with ``pr`` to
    its pinned head, bottom first. They land as one tree, so ``head_sha`` was
    measured on that tree only if it holds the base of the bottom PR and every
    pinned head. The baseline edit can sit in any member.

    Returns:
        The reason, or an empty string when the merge is safe. When GitHub
        cannot answer it raises BaselineLookupError; treat that as a block.
    """
    if not head_sha:
        _unknown("PR head SHA is unknown")
    downstack = downstack or {}
    landing = [*downstack, pr]
    pulls = {number: _pull(repo_flag, number) for number in landing}
    missing = _missing_from_head(repo_flag, pulls[landing[0]][0], head_sha, downstack)
    if not missing:
        return ""
    for number in landing:
        edit = _baseline_edit(repo_flag, number, pulls[number][1])
        if edit:
            remedy = "Update each PR of the stack from the bottom up" if downstack else "Update it"
            return (
                f"PR #{number} {edit}, and PR #{pr} is {' and '.join(missing)}, so its checks "
                f"may not have measured the tree that would land. {remedy}, wait for checks, "
                "then merge"
            )
    return ""


def auto_merge_baseline_reason(repo_flag: str, pr: int) -> str:
    """Say why auto-merge is unsafe for this PR.

    GitHub lands a queued PR when its checks pass, without asking whether the
    base moved after it was queued. No check made now can cover that.

    Returns:
        The reason, or an empty string when auto-merge is safe. When GitHub
        cannot answer it raises BaselineLookupError; treat that as a block.
    """
    base, changed_files = _pull(repo_flag, pr)
    edit = _baseline_edit(repo_flag, pr, changed_files)
    return edit and (
        f"PR #{pr} {edit}. Auto-merge would land it even if {base} moves first. "
        "Wait for checks, then merge directly"
    )
