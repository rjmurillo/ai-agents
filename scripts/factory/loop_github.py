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
from typing import TYPE_CHECKING, NamedTuple, cast
from urllib.parse import quote, urlencode

from scripts.factory.loop_core import (
    EXIT_AUTH,
    EXIT_EXTERNAL,
    Comment,
    Issue,
    Json,
    JsonObject,
    LoopError,
)
from scripts.github_core.api import (
    GhAuthStatus,
    _run_gh,
    assert_gh_authenticated,
    classify_gh_failure_text,
    create_issue_comment,
    get_issue_comments,
    gh_api_paginated,
    resolve_repo_params,
)

if TYPE_CHECKING:
    from collections.abc import Sequence
    from datetime import date

    from scripts.github_core.api import RepoInfo

GH_TIMEOUT_SECONDS = 30
SEARCH_PAGE_SIZE = 100
SEARCH_MAX_PAGES = 10
LABEL_COLOR = "ededed"
TRUSTED_ASSOCIATIONS = frozenset({"OWNER", "MEMBER", "COLLABORATOR"})

_AUTH_SIGNAL = re.compile(
    r"HTTP 40[13]|bad credentials|not logged in|gh auth login|set the GH_TOKEN", re.IGNORECASE
)


class GhResult(NamedTuple):
    returncode: int
    stdout: str
    stderr: str


class SearchResult(NamedTuple):
    items: list[JsonObject]
    total_count: int
    incomplete: bool


def is_trusted(item: Issue | Comment) -> bool:
    """Say whether the comment or issue author is an owner, member, or collaborator.

    Returns:
        True for a trusted author association.
    """
    return item.get("author_association") in TRUSTED_ASSOCIATIONS


def failure_exit_code(text: str) -> int:
    """Map gh failure text to an exit code.

    Args:
        text: The stderr or exception text.

    Returns:
        4 for a real sign-in failure, 3 for every other failure.
    """
    status = classify_gh_failure_text(text)
    signed_out = status is GhAuthStatus.INVALID_CREDENTIALS and _AUTH_SIGNAL.search(text)
    return EXIT_AUTH if signed_out else EXIT_EXTERNAL


def current_repo() -> RepoInfo:
    """Resolve the repository after checking that ``gh`` can authenticate.

    Every subcommand that reaches GitHub calls this first. Without the check, a
    failure inside a helper exits 3, so invalid credentials would read as a transient
    failure instead of exit 4. The loop uses REST only, so ``rest_only`` is set.

    Returns:
        The repository owner and name.
    """
    assert_gh_authenticated(rest_only=True)
    return resolve_repo_params()


def post_comment(owner: str, repo: str, number: int, body: str) -> JsonObject:
    return cast("JsonObject", create_issue_comment(owner, repo, number, body))


def gh_run(args: list[str]) -> GhResult:
    result = _run_gh(args, timeout=GH_TIMEOUT_SECONDS)
    return GhResult(result.returncode, result.stdout, result.stderr)


def gh_call(args: list[str]) -> Json:
    """Run ``gh`` and return its parsed JSON output.

    Args:
        args: The ``gh`` arguments, without the ``gh`` program name.

    Returns:
        The parsed JSON.

    Raises:
        LoopError: When gh fails (exit 3, or 4 for a sign-in failure) or prints bad JSON.
    """
    result = gh_run(args)
    if result.returncode:
        detail = (result.stderr or result.stdout).strip()
        raise LoopError(failure_exit_code(detail), f"gh {' '.join(args[:2])} failed: {detail}")
    try:
        parsed: Json = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise LoopError(EXIT_EXTERNAL, "gh returned invalid JSON") from exc
    return parsed


def fetch_issues(owner: str, repo: str, label: str, state: str) -> list[Issue]:
    """List issues with ``label`` in ``state`` (open, closed, or all). Pull requests included.

    Returns:
        The issues from the API.
    """
    endpoint = f"repos/{owner}/{repo}/issues?state={state}&labels={quote(label, safe='')}"
    return cast("list[Issue]", gh_api_paginated(endpoint))


def fetch_issue(owner: str, repo: str, number: int) -> Issue:
    """Read one issue, with its ``issue_dependencies_summary``.

    Returns:
        The issue from the API.
    """
    return cast("Issue", gh_call(["api", f"repos/{owner}/{repo}/issues/{number}"]))


def fetch_comments(owner: str, repo: str, number: int) -> list[Comment]:
    """List issue comments with their ``author_association`` fields intact.

    Returns:
        The comments from the API.
    """
    return cast("list[Comment]", get_issue_comments(owner, repo, number))


def _search_page(query: str, page: int) -> JsonObject:
    params = urlencode({"q": query, "per_page": SEARCH_PAGE_SIZE, "page": page})
    data = gh_call(["api", f"search/issues?{params}"])
    if isinstance(data, dict) and isinstance(data.get("items"), list) and "total_count" in data:
        return data
    raise LoopError(EXIT_EXTERNAL, "search/issues returned an unexpected shape")


def fetch_merged_prs(
    owner: str, repo: str, since: date, *, label: str | None = None, base: str | None = None
) -> SearchResult:
    """Page ``search/issues`` for merged PRs.

    ``gh_api_paginated`` expects list pages, and the search endpoint returns a dict
    with ``items``, so this pages the search itself. The search API serves at most
    1000 results; the caller compares ``total_count`` with the items read.

    Args:
        owner: The repository owner.
        repo: The repository name.
        since: The first merge date to include.
        label: Only PRs that carry this label. None reads every merged PR.
        base: Only PRs merged into this branch. None reads every base.

    Returns:
        The items, the reported total, and whether any page said ``incomplete_results``.
    """
    query = f"repo:{owner}/{repo} is:pr is:merged merged:>={since.isoformat()}"
    if label:
        query = f'{query} label:"{label}"'
    if base:
        query = f"{query} base:{base}"
    items: list[JsonObject] = []
    total = 0
    incomplete = False
    for page in range(1, SEARCH_MAX_PAGES + 1):
        data = _search_page(query, page)
        found = cast("list[JsonObject]", data["items"])
        total = cast("int", data["total_count"])
        incomplete = incomplete or bool(data.get("incomplete_results"))
        items.extend(found)
        if len(found) < SEARCH_PAGE_SIZE or len(items) >= total:
            break
    return SearchResult(items, total, incomplete)


def bot_set_labels(owner: str, repo: str, number: int) -> set[str]:
    """Name the labels of an issue that a bot set last.

    A GitHub App that triages issues can set any label. It does not know what the loop did,
    so such a label is a guess and not a state.

    Returns:
        The labels whose newest ``labeled`` event has an actor of type ``Bot``.
    """
    setters: dict[str, bool] = {}
    for event in gh_api_paginated(f"repos/{owner}/{repo}/issues/{number}/events"):
        if event.get("event") == "labeled":
            actor = event.get("actor") or {}
            setters[event["label"]["name"]] = actor.get("type") == "Bot"
    return {name for name, by_bot in setters.items() if by_bot}


def add_labels(owner: str, repo: str, number: int, labels: Sequence[str]) -> None:
    """Add labels to an issue. GitHub creates a label that the repository lacks.

    Args:
        owner: The repository owner.
        repo: The repository name.
        number: The issue number.
        labels: The label names.
    """
    fields = [field for name in labels for field in ("-f", f"labels[]={name}")]
    gh_call(["api", f"repos/{owner}/{repo}/issues/{number}/labels", "-X", "POST", *fields])


def remove_label(owner: str, repo: str, number: int, label: str) -> None:
    """Remove one label from an issue.

    Args:
        owner: The repository owner.
        repo: The repository name.
        number: The issue number.
        label: The label name. The call fails with exit 3 when the issue lacks it.
    """
    endpoint = f"repos/{owner}/{repo}/issues/{number}/labels/{quote(label, safe='')}"
    gh_call(["api", endpoint, "-X", "DELETE"])


def ensure_label(owner: str, repo: str, label: str) -> None:
    """Create ``label`` when the repository lacks it.

    Args:
        owner: The repository owner.
        repo: The repository name.
        label: The label name.

    Raises:
        LoopError: When the lookup fails for a reason other than a missing label.
    """
    result = gh_run(["api", f"repos/{owner}/{repo}/labels/{quote(label, safe='')}"])
    detail = (result.stderr or result.stdout).strip()
    if result.returncode and "404" not in detail and "not found" not in detail.lower():
        raise LoopError(failure_exit_code(detail), f"label lookup failed: {detail}")
    if result.returncode:
        fields = ["-f", f"name={label}", "-f", f"color={LABEL_COLOR}"]
        gh_call(["api", f"repos/{owner}/{repo}/labels", "-X", "POST", *fields])


def create_issue(owner: str, repo: str, title: str, body: str, label: str) -> Issue:
    """Create an issue with one label.

    Args:
        owner: The repository owner.
        repo: The repository name.
        title: The issue title.
        body: The issue body.
        label: The label to apply.

    Returns:
        The created issue.

    Raises:
        LoopError: When GitHub answers with an unexpected shape.
    """
    fields = ["-f", f"title={title}", "-f", f"body={body}", "-f", f"labels[]={label}"]
    created = gh_call(["api", f"repos/{owner}/{repo}/issues", "-X", "POST", *fields])
    if isinstance(created, dict) and "number" in created:
        return cast("Issue", created)
    raise LoopError(EXIT_EXTERNAL, "issue creation returned an unexpected shape")
