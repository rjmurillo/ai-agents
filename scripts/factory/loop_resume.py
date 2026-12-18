"""The abort as ``ledger`` reports it, and the check that an operator's resume needs it."""

from __future__ import annotations

from typing import TYPE_CHECKING

from scripts.factory.loop_core import EXIT_LOGIC, JsonObject, LoopError
from scripts.factory.loop_reconcile import reconcile_state

if TYPE_CHECKING:
    from collections.abc import Sequence
    from datetime import datetime

    from scripts.factory.loop_core import CycleRecord
    from scripts.github_core.api import RepoInfo

RESUMED_OUTCOME = "resumed"
RESUMED_RULE: JsonObject = {
    "if": {"properties": {"outcome": {"const": RESUMED_OUTCOME}}, "required": ["outcome"]},
    "then": {
        "properties": {
            field: {"maxItems": 0}
            for field in ("prs", "worked", "shipped", "live_checked", "blocked")
        }
    },
}


def defer_abort(state: JsonObject, merges: JsonObject) -> JsonObject:
    """Hold the abort back while a merged PR waits to be recorded.

    A merged PR that cleared the gate resets the streak once a record lists it, so
    the streak read before that record is stale.

    Returns:
        The state, with ``abort`` false and ``abort_deferred`` set when it applies.
    """
    if not (state.get("abort") and merges.get("unrecorded_merges")):
        return state
    return {**state, "abort": False, "abort_deferred": "unrecorded_merges"}


def check_resume(
    repo: RepoInfo,
    state: JsonObject,
    records: Sequence[CycleRecord],
    ledger_label: str,
    now: datetime,
) -> None:
    """Refuse a resumed record unless the ledger, as ``ledger`` reports it, aborts.

    Args:
        repo: The repository.
        state: The ledger summary before the append.
        records: The trusted cycle records.
        ledger_label: ``config.ledger_label``, which names the loop's merged PRs.
        now: The current time.

    Raises:
        LoopError: Exit 1 while a claim is active, because the resume would take the
            cycle slot of the run that holds it. Exit 1 when the abort is false or
            deferred by an unrecorded merge: a recorded merge resets the streak, so the
            loop records it, not a resume.
    """
    if state.get("claim_active"):
        message = "an active claim holds the cycle; resume after that run ends"
        raise LoopError(EXIT_LOGIC, message)
    merges = reconcile_state(repo.owner, repo.repo, ledger_label, list(records), now)
    if not defer_abort(state, merges)["abort"]:
        message = (
            "a resumed record needs a ledger that reports abort true "
            "(an unrecorded merge defers the abort: record the merge instead)"
        )
        raise LoopError(EXIT_LOGIC, message)
