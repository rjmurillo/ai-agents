"""Check that a record lists only findings that have an open blocked-by dependency."""

from __future__ import annotations

from typing import TYPE_CHECKING

from scripts.factory import loop_github as github
from scripts.factory.loop_core import EXIT_LOGIC, LoopError
from scripts.factory.loop_gate import blocked_by_count

if TYPE_CHECKING:
    from scripts.factory.loop_core import CycleRecord
    from scripts.github_core.api import RepoInfo


def check_blocked(repo: RepoInfo, record: CycleRecord) -> None:
    """Refuse a ``blocked`` list that names a finding with no open blocker.

    This is the only check of the list. The abort streak trusts it afterwards, so a
    blocker that closes later does not turn the cycle into a counted one.

    Args:
        repo: The repository.
        record: The cycle record about to be appended.

    Raises:
        LoopError: Exit 1 naming the findings with no open blocker. A failed read
            propagates with its own exit code (3 for a transient error, 4 for auth), so
            a read failure is never mistaken for a missing blocker.
    """
    listed = record.get("blocked") or []
    missing = [
        number
        for number in listed
        if blocked_by_count(github.fetch_issue(repo.owner, repo.repo, number)) == 0
    ]
    if missing:
        message = "blocked lists findings with no open blocker; remove them from blocked"
        raise LoopError(EXIT_LOGIC, message, [str(number) for number in missing])
