"""How each step that failed runs again, and what a row says about its recheck."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from scripts.factory.dispatch_rules import Row

#: Failures of a worker's run. No check on GitHub has the name of their step.
IN_RUN = ("never_started", "provider_failure")
#: Reasons in a clear from June that say nobody does the work, so no step has to pass.
DROPPED = ("not_planned", "duplicate")
#: The kinds of step that can fail. ``routes.json`` names how each one runs again.
RECHECKS = ("check", "launch", "merge_train", "cycle", "work")
#: Steps that the guard runs again in each cycle, so no count of failed tries applies.
SELF_RUN = ("cycle", "merge_train")
#: The source of an exception that only a pick opens. No step ran, so no recheck failed.
FROM_PICK: Row = {"from_pick": True}
#: The cap of the merges has its own step, so no clear of another cap counts for it.
OF_MERGES: Row = {**FROM_PICK, "step": "merges", "in_run": True}


def kind_of(name: str, source: Row) -> str:
    """Say how the step of a failure runs again.

    The kind comes from the event, never from the name of the step, because a check can
    have any name.

    Returns:
        One of ``RECHECKS``. A failure with no step is about the whole attempt.
    """
    if name == "cycle_failed":
        return "cycle"
    if source.get("slot"):
        return "merge_train"
    if name == "unguarded_launch" or source.get("launch"):
        return "launch"
    return "work" if source.get("step") is None or source.get("in_run") else "check"


def recheck_of(row: Row) -> Row:
    """Read the recheck of an exception.

    Returns:
        The recheck. A row that never left June has none.
    """
    held: Row = row.get("recheck", {"result": None, "failed": 0})
    return held


def is_pending(row: Row) -> bool:
    return bool(recheck_of(row)["result"] == "pending")


def is_unsettled(row: Row) -> bool:
    """Say whether a later fact can still change the result of a cleared row.

    Returns:
        True until each step passed, and each check passed on the head that merged.
    """
    return "recheck" in row and not row["recheck"].get("settled")


def is_slot(row: Row) -> bool:
    return any(owed["kind"] == "merge_train" for owed in row["owed"])


def is_bounded(row: Row) -> bool:
    """Say whether a row owes a step that needs a worker or a check to run again.

    Returns:
        False when the guard itself runs each step of the row again.
    """
    return any(owed["kind"] not in SELF_RUN for owed in row["owed"])


def owes_only_work(row: Row) -> bool:
    return {owed["kind"] for owed in row["owed"]} == {"work"}


def owes_only_attempts(row: Row) -> bool:
    """Say whether each step of a row needs a new attempt at the issue, and no check.

    Returns:
        True when a closed issue leaves nothing to run.
    """
    return {owed["kind"] for owed in row["owed"]} <= {"work", "launch"}
