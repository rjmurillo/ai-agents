"""Stamp every claim of one turn."""

from __future__ import annotations

from typing import TYPE_CHECKING

from . import judge_runs, judge_state, scope
from .budget import Budget
from .claims import find_claims
from .ledger import Ledger

if TYPE_CHECKING:
    from collections.abc import Callable

    from .model import Claim, Session, Stamp, Turn

_JUDGES: dict[str, Callable[[Claim, Ledger], Stamp]] = {
    "tests": judge_runs.judge_tests,
    "ci": judge_runs.judge_ci,
    "build": judge_runs.judge_build,
    "deployed": judge_runs.judge_deployed,
    "sha": judge_state.judge_sha,
    "committed": judge_state.judge_committed,
    "pushed": judge_state.judge_pushed,
    "merged": judge_state.judge_merged,
    "pr_opened": judge_state.judge_opened,
    "url": judge_state.judge_url,
    "file": judge_state.judge_file,
    "number": judge_state.judge_number,
}


def judge_turn(session: Session, turn: Turn, budget: Budget | None = None) -> list[Stamp]:
    """Check the reply of ``turn`` against the calls up to that turn.

    Returns:
        One stamp for each claim, in reading order.
    """
    budget = budget or Budget()
    claims = find_claims(turn.reply)
    if not claims:
        return []
    ledger = Ledger(session, turn, budget)
    stamps = []
    for claim in claims:
        budget.check()
        stamp = _JUDGES[claim.kind](claim, ledger)
        stamps.append(scope.within_scope(ledger.without_old_text(stamp), ledger))
    return stamps


def last_reply_turn(session: Session) -> Turn | None:
    """Find the last turn with a reply and no unfinished call.

    A call that has not finished is the caller itself: the skill script runs
    inside the turn that asks for the stamps.

    Returns:
        The turn, or ``None`` when no turn has a finished reply.
    """
    finished = (turn for turn in reversed(session.turns) if not turn.open_call)
    return next((turn for turn in finished if turn.reply.strip()), None)
