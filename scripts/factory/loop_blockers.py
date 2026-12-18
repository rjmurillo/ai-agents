"""Read which findings still have an open blocked-by dependency."""

from __future__ import annotations

from typing import TYPE_CHECKING

from scripts.factory import loop_github as github
from scripts.factory.loop_core import EXIT_LOGIC, LoopError
from scripts.factory.loop_gate import blocked_by_count

if TYPE_CHECKING:
    from collections.abc import Sequence

    from scripts.factory.loop_core import CycleRecord
    from scripts.github_core.api import RepoInfo


def open_blocked_issues(repo: RepoInfo, numbers: Sequence[int]) -> frozenset[int]:
    """Read which findings have an open blocked-by dependency right now.

    Args:
        repo: The repository.
        numbers: The finding numbers to check.

    Returns:
        The numbers whose ``issue_dependencies_summary.blocked_by`` is above 0. An issue
        that cannot be read is left out, so a read failure never hides a failed cycle.
    """
    found: set[int] = set()
    for number in numbers:
        try:
            issue = github.fetch_issue(repo.owner, repo.repo, number)
        except LoopError:
            continue
        if blocked_by_count(issue) > 0:
            found.add(number)
    return frozenset(found)


def check_blocked(repo: RepoInfo, record: CycleRecord) -> None:
    """Refuse a ``blocked`` list that names a finding with no open blocker.

    Raises:
        LoopError: Exit 1 naming the findings that GitHub reports without an open blocker.
    """
    listed = record.get("blocked") or []
    missing = [number for number in listed if number not in open_blocked_issues(repo, listed)]
    if missing:
        message = "blocked lists findings with no open blocker; remove them from blocked"
        raise LoopError(EXIT_LOGIC, message, [str(number) for number in missing])
