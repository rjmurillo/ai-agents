"""Report values that decide a verdict: coverage, readings, the A/A control, and the gate line.

The rule of the split: every value a reader takes as a result is computed in
this module from `(rows, cfg, tasks, splits)`: the band, the run state, the
health counts, the scored rows, the costs, every reading, the dollar readings,
the A/A control, the discarded counts, and the release gate line. `evidence`
hands them over as plain values. This module is frozen with the other scoring
code. The functions that only build Markdown text from those values live in
the three report modules that are not frozen, so prose can be corrected after
the freeze without voiding a run. Those modules call no function of `wv_score`
that computes a value. They call the frozen text builders of `wv_splits`
(`tag_intro`, `correction_rows`), which count in frozen code. They read a cost
through the methods of the frozen `TrackCost`, and they add up counts that they
print in the same table.

This module holds no verdict rule of its own. Each verdict comes from
`wv_score` or `wv_splits`.
"""

from __future__ import annotations

from collections import Counter
from typing import TYPE_CHECKING, NamedTuple

from . import wv_budget, wv_judge, wv_score, wv_splits

if TYPE_CHECKING:
    from .wv_types import Doc

AA, BASE, TOOLKIT, LEAN = "aa", "base", "toolkit", "lean"
COMPARED = (TOOLKIT, LEAN)
SECOND_RATING = "second_rating"
FROZEN = "frozen"
MICRO = 1_000_000


class RunState(NamedTuple):
    """How much of the registered run exists.

    `expected` is the count of expected slots. `missing` lists the slots with
    no finished attempts. `judge_faults` counts scored rows with a judge fault.
    `void_filled` counts the filled slots whose last attempt is void: the slot
    used its attempt limit and counts as not accepted.
    """

    expected: int
    missing: list[wv_score.Slot]
    judge_faults: int
    void_filled: int = 0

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
    return RunState(len(expected), missing, faults, _void_filled(rows, expected, missing))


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


def aa_controls(
    costs: dict[wv_score.Key, wv_score.TrackCost],
    harnesses: dict[str, list[str]],
    tracks: list[str],
    band: wv_score.Band,
) -> dict[str, Doc]:
    """Run the A/A control of each harness over the registered tracks.

    Returns:
        Harness name to the result of `wv_score.aa_control`.
    """
    return {
        harness: wv_score.aa_control(costs, harness, (AA, BASE), band, tracks)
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
    arms: list[str],
    band: wv_score.Band,
    tracks: list[str],
) -> dict[str, wv_score.Reading]:
    """Read the toolkit arm, and the lean arm where it ran, against base on `tracks`.

    Returns:
        The reading per track. A lean reading carries ` (lean)` after the track name.
    """
    suffixes = {TOOLKIT: "", LEAN: " (lean)"}
    reads = {
        arm: wv_score.read_tracks(costs, harness, arm, BASE, band)
        for arm in suffixes
        if arm in arms
    }
    return {
        track + suffixes[arm]: read[track]
        for arm, read in reads.items()
        for track in tracks
        if track in read
    }


def gate_extra(
    rows: list[Doc], harnesses: dict[str, list[str]], splits: Doc, band: wv_score.Band
) -> wv_splits.GateExtra:
    """Collect the evidence that the release gate line lists.

    The track readings are the toolkit arm, and the lean arm where it ran,
    against base on each `judgment` track. The second reading is the
    `judgment` tag under the tags of the second rater.

    Returns:
        The evidence for `wv_splits.release_gate`.
    """
    costs = wv_score.track_costs(rows)
    second = wv_splits.tag_costs(rows, splits, SECOND_RATING)
    judged = judgment_tracks(splits)
    tracks = {
        harness: _track_readings(costs, harness, arms, band, judged)
        for harness, arms in sorted(harnesses.items())
    }
    reads = {
        harness: wv_score.read_tracks(second, harness, TOOLKIT, BASE, band)
        for harness in sorted(harnesses)
    }
    sensitivity = {
        h: read[wv_splits.JUDGMENT] for h, read in reads.items() if wv_splits.JUDGMENT in read
    }
    return wv_splits.GateExtra(tracks, sensitivity)


def release_gate_line(rows: list[Doc], cfg: Doc, tasks: Doc, splits: Doc) -> str:
    """Write the release gate line from `(rows, cfg, tasks, splits)` alone.

    This function computes the band, the completeness of the run, the
    registered A/A control of each harness, the reading per tag, and the
    evidence of the line. The caller passes no gate input.

    Returns:
        The release gate line of `wv_splits.release_gate`.
    """
    band = wv_score.band_of(cfg)
    harnesses = harness_arms(cfg)
    controls = aa_controls(wv_score.track_costs(rows), harnesses, sorted(tasks["tracks"]), band)
    tag_costs = wv_splits.tag_costs(rows, splits)
    readings = {h: wv_score.read_tracks(tag_costs, h, TOOLKIT, BASE, band) for h in harnesses}
    return wv_splits.release_gate(
        readings,
        TOOLKIT,
        control_holds=all(control["holds"] for control in controls.values()),
        complete=run_state(rows, cfg, tasks).complete,
        extra=gate_extra(rows, harnesses, splits, band),
    )


class DollarReading(NamedTuple):
    """The token reading and the dollar reading of one cell that differ."""

    tokens: wv_score.Reading
    dollars: wv_score.Reading


class Cells(NamedTuple):
    """The values of one family of cost tables, by track or by task tag.

    `readings` holds every non-base cell that has a base cell, keyed like `costs`.
    `aa` is the A/A control per harness. `dollars` holds only the cells where the
    dollar reading gives another verdict than the token reading.
    """

    costs: dict[wv_score.Key, wv_score.TrackCost]
    readings: dict[wv_score.Key, wv_score.Reading]
    aa: dict[str, Doc]
    dollars: dict[wv_score.Key, DollarReading]
    band: wv_score.Band


class TagEvidence(NamedTuple):
    """The values of the per-tag section: the cells and the release gate line."""

    cells: Cells
    gate_line: str


class Discards(NamedTuple):
    """The discarded attempts: the attempt count, the groups, and the void causes."""

    attempts: int
    groups: dict[wv_score.Key, tuple[int, int]]
    causes: dict[str, int]


class Evidence(NamedTuple):
    """Every value the unfrozen report modules print as a result.

    `tags` is None when the report runs without splits.
    """

    band: wv_score.Band
    state: RunState
    health: dict[tuple[str, str], Health]
    scored: list[Doc]
    discards: Discards
    harnesses: dict[str, list[str]]
    tracks: Cells
    tags: TagEvidence | None


def pair_readings(
    costs: dict[wv_score.Key, wv_score.TrackCost], band: wv_score.Band
) -> dict[wv_score.Key, wv_score.Reading]:
    """Read each non-base cell against the base cell of its harness and track.

    Returns:
        The reading per (harness, arm, track), for every cell that has a base cell.
    """
    return {
        key: wv_score.read_pair(cost, costs[key[0], BASE, key[2]], band)
        for key, cost in costs.items()
        if key[1] != BASE and (key[0], BASE, key[2]) in costs
    }


def dollar_ratio(cost: wv_score.TrackCost, base: wv_score.TrackCost | None) -> float | None:
    """Divide the dollars per accepted outcome of an arm by those of the base arm.

    Returns:
        The ratio, or None when a side has no dollar cost per accepted outcome.
    """
    if base is None:
        return None
    arm_cost, base_cost = cost.dollars_per_accepted(), base.dollars_per_accepted()
    return arm_cost / base_cost if arm_cost is not None and base_cost else None


def _in_dollars(cost: wv_score.TrackCost) -> wv_score.TrackCost:
    """Put the dollars of a cell where the scorer reads tokens, in millionths of a dollar.

    Returns:
        The cell with dollars as its cost.
    """
    micro = round(float(cost.dollars or 0.0) * MICRO)
    return cost._replace(tokens_low=micro, tokens_high=micro, missing_usage=0)


def dollar_differences(
    costs: dict[wv_score.Key, wv_score.TrackCost], band: wv_score.Band
) -> dict[wv_score.Key, DollarReading]:
    """Name each priced cell where dollars give another verdict than tokens.

    The verdict stays on tokens. The dollar reading is a second look.

    Returns:
        Both readings per cell that differs, in key order.
    """
    priced = {key: cost for key, cost in costs.items() if cost.dollars is not None}
    out: dict[wv_score.Key, DollarReading] = {}
    for key, cost in sorted(priced.items()):
        harness, arm, track = key
        if arm == BASE or (harness, BASE, track) not in priced:
            continue
        base = priced[harness, BASE, track]
        tokens = wv_score.read_pair(cost, base, band)
        dollars = wv_score.read_pair(_in_dollars(cost), _in_dollars(base), band)
        if tokens.verdict != dollars.verdict:
            out[key] = DollarReading(tokens, dollars)
    return out


def cells_of(
    costs: dict[wv_score.Key, wv_score.TrackCost],
    harnesses: dict[str, list[str]],
    band: wv_score.Band,
    names: list[str],
) -> Cells:
    """Compute every reading over one set of costs. `names` are the registered tracks or tags.

    Returns:
        The costs with their readings, A/A controls, and dollar differences.
    """
    return Cells(
        costs,
        pair_readings(costs, band),
        aa_controls(costs, harnesses, names, band),
        dollar_differences(costs, band),
        band,
    )


def discards_of(rows: list[Doc]) -> Discards:
    """Count the attempts that are not the scored run of their slot, and name their causes.

    Returns:
        The attempt count, the discarded counts per group, and the count per void cause.
    """
    kept = {id(run) for run in scored_rows(rows)}
    causes = Counter(
        str(run.get("void") or "not void").split(":", 1)[0] for run in rows if id(run) not in kept
    )
    return Discards(len(rows), wv_score.discarded(rows), dict(sorted(causes.items())))


def evidence(rows: list[Doc], cfg: Doc, tasks: Doc, splits: Doc | None) -> Evidence:
    """Compute every value the report prints as a result, from `(rows, cfg, tasks, splits)`.

    Without `splits` the tag parts are absent: `tags` is None.

    Returns:
        The evidence for the report.
    """
    band = wv_score.band_of(cfg)
    harnesses = harness_arms(cfg)
    tracks = cells_of(wv_score.track_costs(rows), harnesses, band, sorted(tasks["tracks"]))
    tags = None
    if splits is not None:
        tag_cells = cells_of(
            wv_splits.tag_costs(rows, splits), harnesses, band, list(wv_splits.TAGS)
        )
        tags = TagEvidence(tag_cells, release_gate_line(rows, cfg, tasks, splits))
    return Evidence(
        band,
        run_state(rows, cfg, tasks),
        run_health(rows, cfg),
        scored_rows(rows),
        discards_of(rows),
        harnesses,
        tracks,
        tags,
    )
