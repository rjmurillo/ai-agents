"""Read which pull requests merged, and which issues of this repository they closed."""

from __future__ import annotations

import hashlib
import json
import os
from datetime import timedelta
from typing import TYPE_CHECKING

from scripts.recheck.check import Merge
from scripts.recheck.tools import RecheckError, gh

if TYPE_CHECKING:
    from collections.abc import Sequence
    from datetime import datetime

    from scripts.recheck.rows import PullRequest

LISTED = 500
FIELDS = "number,author,mergeCommit,mergedAt,closingIssuesReferences"
CLOSER = """
query($owner: String!, $name: String!, $number: Int!) {
  repository(owner: $owner, name: $name) {
    issue(number: $number) {
      timelineItems(last: 1, itemTypes: CLOSED_EVENT) {
        nodes { ... on ClosedEvent { closer {
          ... on PullRequest { number }
          ... on Commit { oid }
        } } }
      }
    }
  }
}
"""


def repository() -> str:
    """
    Returns:
        The ``owner/name`` of the repository that ``gh`` reads.
    """
    if named := os.environ.get("GH_REPO"):
        return named
    return gh("repo", "view", "--json", "nameWithOwner", "--jq", ".nameWithOwner").strip()


def merge_of(row: PullRequest, commit: str, home: str) -> Merge:
    """Read one listed pull request; an issue of another repository is not ours to reopen.

    Returns:
        The merge and the issues that it closed here.
    """
    issues = tuple(
        item["number"]
        for item in row["closingIssuesReferences"]
        if f"{item['repository']['owner']['login']}/{item['repository']['name']}".lower()
        == home.lower()
    )
    return Merge(row["number"], commit, row["mergedAt"], issues)


def named_merges(numbers: Sequence[int]) -> list[Merge]:
    """
    Returns:
        The named pull requests.

    Raises:
        RecheckError: One of them did not merge.
    """
    home = repository()
    found = []
    for number in numbers:
        row: PullRequest = json.loads(gh("pr", "view", str(number), "--json", FIELDS))
        if not (made := row["mergeCommit"]):
            message = f"pull request {number} did not merge"
            raise RecheckError(message)
        found.append(merge_of(row, made["oid"], home))
    return found


def closed_by(number: int, merge: Merge) -> bool:
    """A merge can name an issue that a person closed first, for example as a duplicate.

    Returns:
        Whether the last thing that closed an issue is this merge.
    """
    found = json.loads(
        gh(
            *("api", "graphql", "-F", "owner={owner}", "-F", "name={repo}"),
            *("-F", f"number={number}", "-f", f"query={CLOSER}"),
        )
    )
    issue = found["data"]["repository"]["issue"]
    events = issue["timelineItems"]["nodes"]
    closer = (events[-1]["closer"] if events else None) or {}
    return closer.get("number") == merge.pr or closer.get("oid") == merge.commit


def sampled_merges(since_days: int, until_days: int, size: int, now: datetime) -> list[Merge]:
    """The order is the hash of the merge commit, so nobody picks the sample.

    The window is whole days. Its last day is out unless that is today, so that two runs
    with windows that touch do not read one merge twice.

    Returns:
        A sample of the merges in a window, without those of bots.

    Raises:
        RecheckError: The window holds more merges than one list can, or a merge has no commit.
    """
    last = until_days + 1 if until_days else 0
    start, end = (f"{now - timedelta(days=days):%Y-%m-%d}" for days in (since_days, last))
    listed: list[PullRequest] = json.loads(
        gh(
            *("pr", "list", "--state", "merged", "--base", "main", "--limit", str(LISTED)),
            *("--search", f"merged:{start}..{end}", "--json", FIELDS),
        )
    )
    if len(listed) == LISTED:
        message = f"the window holds {LISTED} merges or more; use a shorter one"
        raise RecheckError(message)
    if lost := [row["number"] for row in listed if not row["mergeCommit"]]:
        message = f"GitHub names no merge commit for {lost}"
        raise RecheckError(message)
    home = repository()
    merges = [
        merge_of(row, made["oid"], home)
        for row in listed
        if (made := row["mergeCommit"]) and not (row["author"] or {}).get("is_bot")
    ]
    merges.sort(key=lambda merge: hashlib.sha256(merge.commit.encode()).hexdigest())
    return merges[:size] if size else merges
