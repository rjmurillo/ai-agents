"""GitHub access for the loop modules. Every GitHub call goes through this module.

Failure classification reuses ``classify_gh_failure_text`` from github_core. That
classifier returns ``INVALID_CREDENTIALS`` for any text it does not recognize, so a
failure maps to exit 4 only when the classifier says ``INVALID_CREDENTIALS`` and the
text also carries a positive sign-in or permission signal (HTTP 401 or 403, bad
credentials, not logged in). Rate limits, 5xx, and sandbox refusals are exit 3, even
when they arrive as an HTTP 403.
"""

from __future__ import annotations

import json
import re
import subprocess
from collections.abc import Mapping
from datetime import date
from typing import Any, NamedTuple
from urllib.parse import quote, urlencode

from scripts.factory.loop_core import EXIT_AUTH, EXIT_EXTERNAL, JsonObject, LoopError
from scripts.github_core.api import (
    GhAuthStatus,
    _run_gh,
    classify_gh_failure_text,
    create_issue_comment,
    get_issue_comments,
    gh_api_paginated,
    resolve_repo_params,
)

__all__ = [
    "TRUSTED_ASSOCIATIONS",
    "SearchResult",
    "create_issue_comment",
    "create_issue",
    "ensure_label",
    "failure_exit_code",
    "fetch_comments",
    "fetch_issues",
    "fetch_merged_prs",
    "gh_call",
    "is_trusted",
    "resolve_repo_params",
]

GH_TIMEOUT_SECONDS = 30
SEARCH_PAGE_SIZE = 100
SEARCH_MAX_PAGES = 10
LABEL_COLOR = "ededed"

TRUSTED_ASSOCIATIONS = frozenset({"OWNER", "MEMBER", "COLLABORATOR"})

_AUTH_SIGNAL = re.compile(
    r"HTTP 40[13]|bad credentials|not logged in|gh auth login|set the GH_TOKEN", re.IGNORECASE
)


class SearchResult(NamedTuple):
    items: list[JsonObject]
    total_count: int
    incomplete: bool


def is_trusted(item: Mapping[str, Any]) -> bool:
    """True when the comment or issue author is an owner, member, or collaborator."""
    return item.get("author_association") in TRUSTED_ASSOCIATIONS


def failure_exit_code(text: str) -> int:
    """Exit 4 for a real sign-in failure, exit 3 for every other gh failure."""
    status = classify_gh_failure_text(text)
    if status is GhAuthStatus.INVALID_CREDENTIALS and _AUTH_SIGNAL.search(text or ""):
        return EXIT_AUTH
    return EXIT_EXTERNAL


def _run(args: list[str]) -> subprocess.CompletedProcess[str]:
    try:
        return _run_gh(args, timeout=GH_TIMEOUT_SECONDS)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise LoopError(EXIT_EXTERNAL, f"gh {args[0]} failed to run: {exc}") from exc


def gh_call(args: list[str]) -> object:
    """Run ``gh`` through github_core and return parsed JSON. Failure raises LoopError."""
    result = _run(args)
    if result.returncode != 0:
        detail = (result.stderr or result.stdout).strip()
        raise LoopError(failure_exit_code(detail), f"gh {' '.join(args[:2])} failed: {detail}")
    try:
        parsed: object = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise LoopError(EXIT_EXTERNAL, f"gh returned invalid JSON: {exc}") from exc
    return parsed


def fetch_issues(owner: str, repo: str, label: str, state: str) -> list[JsonObject]:
    """Issues with ``label`` in ``state`` (open, closed, or all). Pull requests included."""
    endpoint = f"repos/{owner}/{repo}/issues?state={state}&labels={quote(label)}"
    return list(gh_api_paginated(endpoint))


def fetch_comments(owner: str, repo: str, number: int) -> list[JsonObject]:
    """Issue comments with their ``author_association`` fields intact."""
    return list(get_issue_comments(owner, repo, number))


def fetch_merged_prs(owner: str, repo: str, since: date) -> SearchResult:
    """Page ``search/issues`` for merged PRs.

    ``gh_api_paginated`` expects list pages, and the search endpoint returns a dict
    with ``items``, so this pages the search itself. The search API serves at most
    1000 results; the caller compares ``total_count`` with the items read.
    ``incomplete`` is true when any page reports ``incomplete_results``.
    """
    query = f"repo:{owner}/{repo} is:pr is:merged merged:>={since.isoformat()}"
    items: list[JsonObject] = []
    total = 0
    incomplete = False
    for page in range(1, SEARCH_MAX_PAGES + 1):
        params = urlencode({"q": query, "per_page": SEARCH_PAGE_SIZE, "page": page})
        data = gh_call(["api", f"search/issues?{params}"])
        if not isinstance(data, dict) or not isinstance(data.get("items"), list):
            raise LoopError(EXIT_EXTERNAL, "search/issues returned an unexpected shape")
        total = int(data.get("total_count", 0))
        incomplete = incomplete or data.get("incomplete_results") is True
        items.extend(data["items"])
        if len(data["items"]) < SEARCH_PAGE_SIZE or len(items) >= total:
            break
    return SearchResult(items, total, incomplete)


def ensure_label(owner: str, repo: str, label: str) -> None:
    """Create ``label`` when the repository lacks it."""
    result = _run(["api", f"repos/{owner}/{repo}/labels/{quote(label)}"])
    if result.returncode == 0:
        return
    detail = (result.stderr or result.stdout).strip()
    if "404" not in detail and "not found" not in detail.lower():
        raise LoopError(failure_exit_code(detail), f"label lookup failed: {detail}")
    gh_call(
        [
            "api",
            f"repos/{owner}/{repo}/labels",
            "-X",
            "POST",
            "-f",
            f"name={label}",
            "-f",
            f"color={LABEL_COLOR}",
            "-f",
            "description=Factory improvement loop state",
        ]
    )


def create_issue(owner: str, repo: str, title: str, body: str, label: str) -> JsonObject:
    """Create an issue with one label and return the REST issue object."""
    created = gh_call(
        [
            "api",
            f"repos/{owner}/{repo}/issues",
            "-X",
            "POST",
            "-f",
            f"title={title}",
            "-f",
            f"body={body}",
            "-f",
            f"labels[]={label}",
        ]
    )
    if not isinstance(created, dict) or "number" not in created:
        raise LoopError(EXIT_EXTERNAL, "issue creation returned an unexpected shape")
    return created
