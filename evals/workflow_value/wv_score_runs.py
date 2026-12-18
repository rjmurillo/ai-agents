"""Pick the scored run of each slot, list the slots a run owes, and total the cells.

A slot is (harness, arm, fixture, track, rep). A cell is a (harness, arm,
track) group of scored runs. The verdict rules are in `wv_score_read`.
"""

from __future__ import annotations

from itertools import groupby
from typing import TYPE_CHECKING

from . import wv_budget
from .wv_score_gate import accepted_under, check_acceptance, cost_tokens
from .wv_score_types import Key, Slot, TrackCost

if TYPE_CHECKING:
    from .wv_types import Doc


def score_run(
    checks: dict[str, bool], judge: dict[str, bool] | None, rubric_ids: list[str]
) -> tuple[bool, int]:
    """Score one run.

    Returns:
        The pair (accepted, rework items).
    """
    judged = {item: bool(judge.get(item, False)) if judge else False for item in rubric_ids}
    failed = sum(1 for ok in checks.values() if not ok) + sum(1 for ok in judged.values() if not ok)
    return failed == 0 and bool(checks), failed


def slot_of(run: Doc) -> Slot:
    """Name the slot (harness, arm, fixture, track, rep) of a run.

    Returns:
        The slot key.
    """
    return run["harness"], run["arm"], run["fixture"], run["track"], int(run["rep"])


def scored_runs(runs: list[Doc]) -> list[Doc]:
    """Pick the last attempt of each slot (harness, arm, fixture, track, rep).

    A void attempt is replaced by its rerun. A slot whose last attempt is
    still void stays in, counts as not accepted, and keeps its recorded cost.
    A row needs only the slot fields, `attempt`, and `void`.

    Returns:
        One run per slot, in slot order.
    """
    last = {slot_of(run): run for run in sorted(runs, key=lambda r: int(r.get("attempt", 1)))}
    return [last[slot] for slot in sorted(last)]


def expected_slots(cfg: Doc, tasks: Doc) -> list[Slot]:
    """List every slot the run must fill.

    A slot is (harness, arm of that harness, scored fixture, track, rep from 1
    to `reps`). `cfg` is `protocol.json`; `tasks` is `tasks.json`.

    Returns:
        The slots in order.
    """
    reps = int(cfg["reps"])
    return sorted(
        (harness, arm, fixture, track, rep)
        for harness, spec in cfg["harnesses"].items()
        for arm in spec["arms"]
        for fixture in tasks["scored_fixtures"]
        for track in tasks["tracks"]
        for rep in range(1, reps + 1)
    )


def attempts_by_slot(runs: list[Doc]) -> dict[Slot, list[Doc]]:
    """Group the attempts of each slot, in attempt order.

    Returns:
        The attempts per slot, in slot order.
    """
    ordered = sorted(runs, key=lambda r: (slot_of(r), int(r.get("attempt", 1))))
    return {slot: list(group) for slot, group in groupby(ordered, key=slot_of)}


def missing_slots(runs: list[Doc], expected: list[Slot], cfg: Doc) -> list[Slot]:
    """Name the expected slots that are not filled.

    A slot is filled when its attempts are finished under the budget rule of
    `wv_budget.slot_finished`: the last attempt is scored, or the slot used all
    its attempts. A slot whose last attempt is void with attempts left is not
    filled, because the runner owes it a rerun.

    Returns:
        The expected slots that are not filled, in the order of `expected`.
    """
    attempts = attempts_by_slot(runs)
    empty: list[Doc] = []
    return [
        slot for slot in expected if not wv_budget.slot_finished(attempts.get(slot, empty), cfg)
    ]


def _group_key(run: Doc) -> Key:
    """Name the (harness, arm, track) group of a run.

    Returns:
        The group key.
    """
    return run["harness"], run["arm"], run["track"]


def discarded(runs: list[Doc]) -> dict[Key, tuple[int, int]]:
    """Count the attempts that are not the scored run of their slot.

    A row with no `tokens` adds zero tokens.

    Returns:
        Per (harness, arm, track): the count of attempts and their known tokens.
    """
    kept = {id(run) for run in scored_runs(runs)}
    out: dict[Key, tuple[int, int]] = {}
    for run in runs:
        if id(run) in kept:
            continue
        count, tokens = out.get(_group_key(run), (0, 0))
        out[_group_key(run)] = (count + 1, tokens + (cost_tokens(run) or 0))
    return out


def cost_of(rows: list[Doc], acceptance: str) -> TrackCost:
    """Total rows of one cell. Track totals and resampling draws share it.

    `acceptance` (`gated` or `judged`) picks what counts as accepted. The cost
    of a row is `wv_score_gate.cost_tokens`.

    Returns:
        The totals of the rows, which record `acceptance`.
    """
    check_acceptance(acceptance)
    known = [t for t in (cost_tokens(r) for r in rows) if t is not None]
    missing = len(rows) - len(known)
    dollars = [r.get("cost_usd") for r in rows]
    return TrackCost(
        runs=len(rows),
        accepted=sum(1 for r in rows if accepted_under(r, acceptance) and not r.get("void")),
        tokens_low=sum(known),
        tokens_high=sum(known) + missing * (max(known) if known else 0),
        missing_usage=missing,
        dollars=None if any(d is None for d in dollars) else float(sum(d for d in dollars if d)),
        rework_items=sum(int(r.get("rework_items") or 0) for r in rows),
        skill_started=sum(1 for r in rows if r.get("started_skills")),
        seconds=float(sum(float(r.get("elapsed_s") or 0) for r in rows)),
        acceptance=acceptance,
    )


def track_costs(runs: list[Doc], acceptance: str) -> dict[Key, TrackCost]:
    """Total the scored runs by (harness, arm, track) under `acceptance`.

    Returns:
        The totals per key.
    """
    check_acceptance(acceptance)
    scored = scored_runs(runs)
    groups: dict[Key, list[Doc]] = {
        key: [run for run in scored if _group_key(run) == key]
        for key in dict.fromkeys(_group_key(run) for run in scored)
    }
    return {key: cost_of(rows, acceptance) for key, rows in groups.items()}
