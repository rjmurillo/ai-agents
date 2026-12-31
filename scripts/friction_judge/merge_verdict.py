"""The test that decides whether fewer runs failed after a merge.

It compares the failure rate of two fixed groups: all runs of the ``BEFORE`` period before
the merge, and the first ``AFTER_RUNS`` runs that started after it. The merge time fixes
both groups, so nobody picks a group for its failures. The test is Fisher's exact test,
one-sided, at ``LEVEL``: a drop is shown only when chance gives so few failures after the
merge at most that often.

``tests/friction_judge/drop_simulation.py`` measures how often a fix without an effect
passes when the failures come in clusters.
"""

from __future__ import annotations

from datetime import timedelta
from fractions import Fraction
from math import comb
from typing import NamedTuple

BEFORE = timedelta(days=7)
AFTER_RUNS = 100
LEVEL = Fraction(1, 40)
_NO_PROOF = "This does not say that the fix failed."


class Group(NamedTuple):
    """How many runs of one side of the merge failed, and how many there were."""

    failed: int
    total: int


class Verdict(NamedTuple):
    """The result of the test. ``moved`` is None while the entry is not ``measurable``.

    ``most_failures`` is the largest number of failures in ``AFTER_RUNS`` runs that still
    shows a drop. It is None when even 0 failures cannot show one.
    """

    measurable: bool
    moved: bool | None
    most_failures: int | None
    reason: str


def shows_drop(before: Group, after: Group) -> bool:
    """Whether so few failures after the merge are unlikely enough by chance.

    The sum counts the ways to deal all failures over both groups that leave at most
    ``after.failed`` of them in the second one. Whole numbers keep the limit exact.

    Returns:
        True when the one-sided p-value is at most ``LEVEL``.
    """
    failed = before.failed + after.failed
    ways = sum(
        comb(after.total, count) * comb(before.total, failed - count)
        for count in range(after.failed + 1)
    )
    return ways <= LEVEL * comb(before.total + after.total, failed)


def most_failures(before: Group) -> int | None:
    """Find the largest number of failures in ``AFTER_RUNS`` runs that shows a drop.

    Returns:
        The number, or None when no result can show a drop.
    """
    limit = None
    for failed in range(AFTER_RUNS + 1):
        if not shows_drop(before, Group(failed, AFTER_RUNS)):
            break
        limit = failed
    return limit


def judge(before: Group, after: Group, *, settled: bool) -> Verdict:
    """Decide on the ended runs among the first ``AFTER_RUNS`` after the merge.

    A finding that is too rare for a drop to show gets its verdict without 100 runs, but
    only when the runs from before the merge are ``settled``: one of them that still runs can
    fail, and then a drop can show. No run at all before the merge gives no verdict. A finding
    has failures, so the sessions of that period can be on another host.

    Returns:
        The verdict and its reason.
    """
    if before.total == 0:
        reason = f"No run in the {BEFORE.days} days before the merge, so there is no rate."
        return Verdict(measurable=False, moved=None, most_failures=None, reason=reason)
    old = f"{before.failed} of {before.total} runs failed before the merge"
    limit = most_failures(before)
    if limit is None and not settled:
        reason = f"Too early: {old}, and a run from before the merge can still be open."
        return Verdict(measurable=False, moved=None, most_failures=None, reason=reason)
    if limit is None:
        reason = (
            f"No drop can be shown: {old}, and chance alone can give 0 failures in the "
            f"{AFTER_RUNS} runs after it. {_NO_PROOF}"
        )
        return Verdict(measurable=True, moved=False, most_failures=None, reason=reason)
    needs = f"a drop needs at most {limit} failures in the first {AFTER_RUNS} runs after it"
    if after.total < AFTER_RUNS:
        reason = f"Too early: {old}, and {needs}. {after.total} of those runs have ended."
        return Verdict(measurable=False, moved=None, most_failures=limit, reason=reason)
    moved = after.failed <= limit
    result = f"{old}, {needs}, and {after.failed} failed."
    reason = f"Drop shown: {result}" if moved else f"No drop shown: {result} {_NO_PROOF}"
    return Verdict(measurable=True, moved=moved, most_failures=limit, reason=reason)
