"""Report values that decide a verdict: run state, health, the A/A control, and the gate line.

The rule of the split: every value a reader takes as a result is computed in
frozen code from `(rows, cfg, tasks, splits)`. This module computes the run
state, the health counts, the scored rows, the A/A control, and the release
gate line. `wv_report_cells` computes the band, the readings, the dollar
readings, and the discarded counts. Its `evidence` hands every value over as
plain values. Both modules are frozen with the other scoring code.

The functions that only build Markdown text from those values live in the
modules that `UNFROZEN` in `wv_freeze.py` names, so prose can be corrected
after the freeze without voiding a run. Those modules call no function of
`wv_score` that computes a value. They call the frozen text builders of
`wv_splits` (`tag_intro`, `correction_rows`), which count in frozen code. They
read a cost through the methods of the frozen `TrackCost`, and they add up
counts that they print in the same table.

This module holds no verdict rule of its own. Each verdict comes from
`wv_score`, and the gate state comes from `wv_splits_gate`.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, NamedTuple

from . import wv_budget, wv_judge, wv_score, wv_score_gate, wv_splits, wv_splits_gate

if TYPE_CHECKING:
    from .wv_types import Doc

AA, BASE, TOOLKIT, LEAN = "aa", "base", "toolkit", "lean"
COMPARED = (TOOLKIT, LEAN)
SECOND_RATING = "second_rating"
FROZEN = "frozen"


class RunState(NamedTuple):
    """How much of the registered run exists.

    `expected` is the count of expected slots. `missing` lists the slots with
    no finished attempts. `judge_faults` counts scored rows with a judge fault.
    `void_filled` counts the filled slots whose last attempt is void: the slot
    used its attempt limit and counts as not accepted. `run_writable_cost` names the scored
    rows whose only token count is one that the run could write: they have no gated cost.
    """

    expected: int
    missing: list[wv_score.Slot]
    judge_faults: int
    void_filled: int = 0
    run_writable_cost: tuple[str, ...] = ()

    @property
    def complete(self) -> bool:
        """Tell whether every expected slot is filled and no scored row has a judge fault.

        Returns:
            True when the run is complete.
        """
        return not self.missing and self.judge_faults == 0


class Health(NamedTuple):
    """Counts of one harness and arm that the validity section lists."""

    void_at_limit: int
    judge_faults: int
    skipped_lines: int


def is_frozen(cfg: Doc) -> bool:
    """Tell whether `protocol.json` is frozen.

    Returns:
        True when its status is `frozen`.
    """
    return cfg.get("status") == FROZEN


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


def harness_arms(cfg: Doc) -> dict[str, list[str]]:
    """Name the arms of each harness.

    Returns:
        Harness name to its arm names.
    """
    return {name: list(spec["arms"]) for name, spec in cfg["harnesses"].items()}


def run_state(rows: list[Doc], cfg: Doc, tasks: Doc) -> RunState:
    """Count the expected slots, list the unfilled ones, and count the judge faults.

    A scored row with a judge fault (see `is_judge_fault`) makes the run incomplete.

    Returns:
        The state of the run.
    """
    expected = wv_score.expected_slots(cfg, tasks)
    missing = wv_score.missing_slots(rows, expected, cfg)
    faults = sum(1 for run in scored_rows(rows) if is_judge_fault(run))
    writable = tuple(
        str(run["run_id"]) for run in scored_rows(rows) if wv_score_gate.run_writable_cost(run)
    )
    return RunState(len(expected), missing, faults, _void_filled(rows, expected, missing), writable)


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


def run_health(rows: list[Doc], cfg: Doc) -> dict[tuple[str, str], Health]:
    """Count per harness and arm: slots void at the limit, judge faults, skipped lines.

    The scored run of a slot is its last attempt. A slot is void at the limit
    when that attempt is void and the slot used its attempt budget. Skipped
    lines are summed over the scored runs.

    Returns:
        (harness, arm) to its counts, with every arm of the protocol present.
    """
    tally = {(h, a): [0, 0, 0] for h, spec in cfg["harnesses"].items() for a in spec["arms"]}
    for attempts in wv_score.attempts_by_slot(rows).values():
        last = attempts[-1]
        cell = tally.setdefault((last["harness"], last["arm"]), [0, 0, 0])
        cell[0] += 1 if last.get("void") and wv_budget.slot_finished(attempts, cfg) else 0
        cell[1] += 1 if is_judge_fault(last) else 0
        cell[2] += int(last.get("skipped_lines") or 0)
    return {key: Health(*cell) for key, cell in sorted(tally.items())}


def acceptance_of(costs: dict[wv_score.Key, wv_score.TrackCost]) -> str:
    """Name the acceptance that a set of costs counts under.

    `wv_score.track_costs` totals every cell of a set under one acceptance. The
    report passes the gated one (ADR-132 rule 2.2).

    Returns:
        The acceptance of the first cell, `gated` for no cell.
    """
    return next(iter(costs.values())).acceptance if costs else wv_score.GATED


def aa_controls(
    costs: dict[wv_score.Key, wv_score.TrackCost],
    harnesses: dict[str, list[str]],
    tracks: list[str],
    band: wv_score.Band,
) -> dict[str, Doc]:
    """Run the A/A control of each harness over the registered tracks.

    The control reads the acceptance that `costs` count under (ADR-132 rule 2.5:
    the gated one in the report).

    Returns:
        Harness name to the result of `wv_score.aa_control`.
    """
    rule = wv_score.Rule(band, acceptance_of(costs))
    return {
        harness: wv_score.aa_control(costs, harness, (AA, BASE), rule, tracks)
        for harness in sorted(harnesses)
    }


def judgment_tracks(splits: Doc) -> list[str]:
    """Name the tracks whose tasks carry the `judgment` tag.

    Returns:
        The track names in order.
    """
    return sorted(
        {
            key.split("/")[0]
            for key, entry in splits["task_tags"].items()
            if entry["tag"] == wv_splits.JUDGMENT
        }
    )


def _track_readings(
    costs: dict[wv_score.Key, wv_score.TrackCost],
    harness: str,
    arm: str,
    band: wv_score.Band,
    tracks: list[str],
    controls: dict[str, Doc],
) -> dict[str, wv_score.Reading]:
    """Read one arm against base on `tracks`, in the gated acceptance.

    A track whose A/A control gives no verdict reads `no reading` (ADR-132 rule 2.5).

    Returns:
        The reading per track that both arms ran.
    """
    read = wv_score.read_tracks(costs, harness, arm, BASE, wv_score.Rule(band, wv_score.GATED))
    keyed = {(harness, arm, track): read[track] for track in tracks if track in read}
    kept = wv_score.withhold_verdicts(keyed, controls, set(tracks))
    return {key[2]: reading for key, reading in kept.items()}


def gate_extra(
    rows: list[Doc],
    harnesses: dict[str, list[str]],
    splits: Doc,
    band: wv_score.Band,
    controls: dict[str, Doc],
) -> wv_splits_gate.GateExtra:
    """Collect the evidence that the release gate line lists.

    Every reading counts the gated acceptance (ADR-132 rule 2.2). `controls`
    holds the A/A control per harness. The track readings are the toolkit arm
    against base on each `judgment` track. The lean readings are the lean arm against base, for each harness
    where it ran. The second reading is the `judgment` tag under the tags of
    the second rater.

    Returns:
        The evidence for `wv_splits_gate.release_gate`.
    """
    costs = wv_score.track_costs(rows, wv_score.GATED)
    second = wv_splits.tag_costs(rows, splits, SECOND_RATING)
    judged = judgment_tracks(splits)
    tracks = {
        harness: _track_readings(costs, harness, TOOLKIT, band, judged, controls)
        for harness in sorted(harnesses)
    }
    lean = {
        harness: per
        for harness in sorted(harnesses)
        if LEAN in harnesses[harness]
        and (per := _track_readings(costs, harness, LEAN, band, judged, controls))
    }
    reads = {
        harness: wv_score.read_tracks(
            second, harness, TOOLKIT, BASE, wv_score.Rule(band, wv_score.GATED)
        )
        for harness in sorted(harnesses)
    }
    sensitivity = {
        h: read[wv_splits.JUDGMENT] for h, read in reads.items() if wv_splits.JUDGMENT in read
    }
    return wv_splits_gate.GateExtra(tracks, sensitivity, lean)


def release_gate_line(rows: list[Doc], cfg: Doc, tasks: Doc, splits: Doc) -> str:
    """Write the release gate line from `(rows, cfg, tasks, splits)` alone.

    This function computes the band, the completeness of the run, the
    registered A/A control of each harness, the reading per tag, and the
    evidence of the line. The caller passes no gate input.

    Returns:
        The release gate line of `wv_splits_gate.release_gate`.
    """
    band = wv_score.band_of(cfg)
    harnesses = harness_arms(cfg)
    controls = aa_controls(
        wv_score.track_costs(rows, wv_score.GATED), harnesses, sorted(tasks["tracks"]), band
    )
    tag_costs = wv_splits.tag_costs(rows, splits)
    readings = {
        h: wv_score.read_tracks(tag_costs, h, TOOLKIT, BASE, wv_score.Rule(band, wv_score.GATED))
        for h in harnesses
    }
    return wv_splits_gate.release_gate(
        readings,
        TOOLKIT,
        control_holds=all(control["holds"] for control in controls.values()),
        complete=run_state(rows, cfg, tasks).complete,
        extra=gate_extra(rows, harnesses, splits, band, controls),
    )
