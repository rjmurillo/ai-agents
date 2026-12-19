"""The scored attempts of a run and the evidence required to finish it."""

from __future__ import annotations

from typing import TYPE_CHECKING, NamedTuple

from . import wv_judge, wv_score, wv_score_gate

if TYPE_CHECKING:
    from .wv_types import Doc


class RunState(NamedTuple):
    """How much of the registered run exists.

    `expected` is the count of expected slots. `missing` lists the slots with
    no finished attempts. `judge_faults` counts scored rows with a judge fault.
    `void_filled` counts the filled slots whose last attempt is void: the slot
    used its attempt limit and counts as not accepted. `run_writable_cost` names the scored
    rows whose only token count is one that the run could write: they have no gated cost.
    `unconfirmed_codex` names scored rows that lack matching provider model evidence.
    """

    expected: int
    missing: list[wv_score.Slot]
    judge_faults: int
    void_filled: int = 0
    run_writable_cost: tuple[str, ...] = ()
    unconfirmed_codex: tuple[str, ...] = ()

    @property
    def complete(self) -> bool:
        """Tell whether slots, judge results, and required model evidence are complete.

        Returns:
            True when the run is complete.
        """
        return not (self.missing or self.judge_faults or self.unconfirmed_codex)


def is_frozen(cfg: Doc) -> bool:
    """Tell whether `protocol.json` is frozen.

    Returns:
        True when its status is `frozen`.
    """
    return cfg.get("status") == "frozen"


def is_judge_fault(run: Doc) -> bool:
    """Tell whether a scored row has a judge fault.

    Any non-empty `judge_fault` is a fault, except `no deliverable`. A run with
    no deliverable has nothing to judge, and the registered rule scores it as
    failed.

    Returns:
        True when the row has a judge fault.
    """
    fault = run.get("judge_fault")
    return bool(fault) and fault != wv_judge.NO_DELIVERABLE


def run_state(rows: list[Doc], cfg: Doc, tasks: Doc) -> RunState:
    """Count the expected slots, list the unfilled ones, and count the judge faults.

    A scored row with a judge fault (see `is_judge_fault`) makes the run incomplete.

    Returns:
        The state of the run.
    """
    expected = wv_score.expected_slots(cfg, tasks)
    missing = wv_score.missing_slots(rows, expected, cfg)
    scored = scored_rows(rows)
    faults = sum(1 for run in scored if is_judge_fault(run))
    writable = tuple(str(run["run_id"]) for run in scored if wv_score_gate.run_writable_cost(run))
    unconfirmed = tuple(
        str(run["run_id"]) for run in scored if is_frozen(cfg) and _needs_provider_confirmation(run)
    )
    return RunState(
        len(expected), missing, faults, _void_filled(rows, expected, missing), writable, unconfirmed
    )


def _needs_provider_confirmation(run: Doc) -> bool:
    if run["harness"] != "codex" or run.get("void") or run.get("timed_out"):
        return False
    served = run.get("served_models")
    return (
        not isinstance(served, list)
        or not served
        or any(model != run.get("requested_model") for model in served)
    )


def scored_rows(rows: list[Doc]) -> list[Doc]:
    """Pick the scored run of each slot: its last attempt.

    Returns:
        One row per slot, in slot order.
    """
    return wv_score.scored_runs(rows)


def _void_filled(
    rows: list[Doc], expected: list[wv_score.Slot], missing: list[wv_score.Slot]
) -> int:
    """Count the filled expected slots whose last attempt is void.

    Returns:
        The count of slots void at the attempt limit.
    """
    attempts = wv_score.attempts_by_slot(rows)
    filled = set(expected) - set(missing)
    return sum(1 for slot, runs in attempts.items() if slot in filled and runs[-1].get("void"))


def withhold_verdict(rows: list[Doc], cfg: Doc, tasks: Doc) -> bool:
    """Tell whether the report must print no verdict: a frozen protocol and an incomplete run.

    Returns:
        True when the stopping rule gives no verdict yet.
    """
    return is_frozen(cfg) and not run_state(rows, cfg, tasks).complete
