"""What an exception still needs before it closes, read from its row in the state."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from scripts.factory.dispatch_rules import Row

#: Failures of a worker's run. No check on GitHub has the name of their step.
IN_RUN = ("never_started", "provider_failure")
#: Reasons on a closed issue that say nobody does the work, so no step has to pass.
DROPPED = ("not_planned", "duplicate")
#: The kinds of step that can fail. ``routes.json`` names how each one runs again.
RECHECKS = ("check", "launch", "merge_train", "cycle", "work")


def recheck_step(row: Row) -> str | None:
    """Name the step that must pass again.

    Returns:
        The failed step of a stuck train holder, or else the step of the exception.
    """
    step: str | None = row.get("failed_step") or row["step"]
    return step


def recheck_kind(row: Row) -> str:
    """Say how the step of an exception runs again.

    Returns:
        One of ``RECHECKS``. An exception with no step is about the whole attempt.
    """
    step = recheck_step(row)
    if step is None:
        return "launch" if row["name"] == "unguarded_launch" else "work"
    if row.get("in_run") and step not in {"launch", "merge_train"}:
        return "work"
    if str(step).startswith("cycle:"):
        return "cycle"
    return str(step) if step in {"launch", "merge_train"} else "check"


def recheck_of(row: Row) -> Row:
    """Read the recheck of an exception.

    Returns:
        The recheck. A row from before the rechecks has none, and stays closed.
    """
    held: Row = row.get("recheck", {"result": None, "failed": 0})
    return held


def is_pending(row: Row) -> bool:
    return bool(recheck_of(row)["result"] == "pending")
