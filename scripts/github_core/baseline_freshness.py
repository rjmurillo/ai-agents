"""Refuse a merge that would land a violation baseline measured on an old base.

A ratchet baseline is a number, or a list, that is true for one tree. A PR that
edits one had it checked against the base as it was at the PR's last push. If
the base moved since, the landed tree can hold more violations than the new
baseline allows, and every later branch then fails a check it did not break
(issue #7896: a baseline of 218 merged onto a tree that measured 220). GitHub
refuses such a merge only when the repository requires up-to-date branches,
which costs every PR a base merge. This guard costs one only to a PR that edits
a baseline. It reads the GitHub API alone, so it needs no checkout and no
knowledge of how any one ratchet counts. For the same reason any edit counts, not
only a lowering: a raise or a rewritten list was also measured on the old base.

Known limits. The base can move in the seconds between this check and the merge
call. A merge from the GitHub UI or a raw ``gh`` call, and auto-merge armed
before a later push added the baseline edit, run none of these scripts. Pins
kept in code, such as a count constant in a test helper, are not matched. In the
reverse order, a PR that adds violations but edits no baseline passes here, so it
can merge on old checks after another PR lowered the baseline.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, TypeVar
from urllib.parse import quote

from scripts.github_core.api import gh_api_get, sanitize_failure_detail

if TYPE_CHECKING:
    from collections.abc import Mapping

_T = TypeVar("_T")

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
_MALFORMED = "the answer lacks a field this check needs"
_NO_HEAD = "the PR head SHA is unknown"


class BaselineLookupError(RuntimeError):
    """GitHub gave no usable answer, so whether the merge is safe is unknown."""

    def __init__(self, subject: str, detail: str) -> None:
        super().__init__(sanitize_failure_detail(f"{subject}: {detail}"))


def _get(endpoint: str, kind: type[_T]) -> _T:
    payload, error = gh_api_get(endpoint)
    if error or not isinstance(payload, kind):
        raise BaselineLookupError(endpoint, error or _MALFORMED)
    return payload


# The base branch and the changed file count of the pull request.
def _pull(repo_flag: str, pr: int) -> tuple[str, int]:
    endpoint = f"repos/{repo_flag}/pulls/{pr}"
    data = _get(endpoint, dict)
    base = data.get("base")
    ref = base.get("ref") if isinstance(base, dict) else None
    changed = str(data.get("changed_files"))
    if not ref or not isinstance(ref, str) or not changed.isdecimal():
        raise BaselineLookupError(endpoint, _MALFORMED)
    return ref, int(changed)


# A PR author can pick this file or branch name, so it could forge a line of
# output or carry a terminal escape code.
def _shown(name: str) -> str:
    return sanitize_failure_detail("".join(c if c.isprintable() else " " for c in name))


# Describe the baseline files the PR edits; empty when it edits none. A rename
# counts under its old name too. A list shorter than the PR's own file count may
# hide a baseline, so it counts as an edit. A direct merge of such a PR still
# passes on a fresh base.
def _baseline_edit(repo_flag: str, pr: int, changed_files: int) -> str:
    paths: list[str] = []
    entries = 0
    for page in range(1, _FILES_MAX_PAGES + 1):
        endpoint = f"repos/{repo_flag}/pulls/{pr}/files?per_page={_PAGE_SIZE}&page={page}"
        items = _get(endpoint, list)
        rows = [item for item in items if isinstance(item, dict) and item.get("filename")]
        names = [row.get(key) or "" for row in rows for key in ("filename", "previous_filename")]
        if len(rows) < len(items) or not all(isinstance(name, str) for name in names):
            raise BaselineLookupError(endpoint, _MALFORMED)
        entries += len(items)
        paths += names
        if len(items) < _PAGE_SIZE:
            break
    found = sorted({path for path in paths if _BASELINE_FILE.search(path)})
    if found:
        shown = ", ".join(_shown(path) for path in found[:_FILES_NAMED])
        more = f" and {len(found) - _FILES_NAMED} more" if len(found) > _FILES_NAMED else ""
        return f"edits baseline file(s) {shown}{more}"
    if entries < changed_files:
        return f"may edit a baseline file (GitHub listed {entries} of {changed_files} files)"
    return ""


# Name each line of history the merge lands that ``head_sha`` lacks. ``bases``
# maps a branch or a commit to the name a reader knows it by.
def _missing_from_head(repo_flag: str, head_sha: str, bases: Mapping[str, str]) -> str:
    missing = []
    for ref, name in bases.items():
        endpoint = f"repos/{repo_flag}/compare/{quote(ref, safe='/')}...{head_sha}"
        behind = str(_get(endpoint, dict).get("behind_by"))
        if not behind.isdecimal():
            raise BaselineLookupError(endpoint, _MALFORMED)
        if int(behind):
            missing.append(f"{behind} commit(s) behind {name}")
    return " and ".join(missing)


def stale_baseline_reason(
    repo_flag: str, pr: int, head_sha: str, downstack: Mapping[int, str] | None = None
) -> str:
    """Say why merging ``head_sha`` now could land a wrong baseline.

    ``downstack`` maps each unmerged PR that a stack merge lands with ``pr`` to
    its pinned head, bottom first. They land as one tree, so ``head_sha`` was
    measured on that tree only if it holds the base of the bottom PR and every
    pinned head. The baseline edit can sit in any member.

    Returns:
        The reason, or an empty string when the merge is safe.

    Raises:
        BaselineLookupError: GitHub cannot answer; treat that as a block.
    """
    if not head_sha:
        subject = f"{repo_flag}#{pr}"
        raise BaselineLookupError(subject, _NO_HEAD)
    downstack = downstack or {}
    pulls = {number: _pull(repo_flag, number) for number in [*downstack, pr]}
    trunk = next(iter(pulls.values()))[0]
    bases = {trunk: _shown(trunk), **{sha: f"PR #{number}" for number, sha in downstack.items()}}
    missing = _missing_from_head(repo_flag, head_sha, bases)
    if not missing:
        return ""
    for number, (_, changed_files) in pulls.items():
        edit = _baseline_edit(repo_flag, number, changed_files)
        if edit:
            remedy = "Update each PR of the stack from the bottom up" if downstack else "Update it"
            return (
                f"PR #{number} {edit}, and PR #{pr} is {missing}, so its checks may not have "
                f"measured the tree that would land. {remedy}, wait for checks, then merge"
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
        f"PR #{pr} {edit}. Auto-merge would land it even if {_shown(base)} moves first. "
        "Wait for checks, then merge directly"
    )
