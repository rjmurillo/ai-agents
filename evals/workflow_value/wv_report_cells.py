# taste-lint: ignore file-size, one set of per-cell report values and their evidence.
"""Report values per cell: the readings, the dollar readings, the discards, and `evidence`.

The run state, the A/A control, and the gate line are computed in
`wv_report_gate`. `evidence` here hands every value to the report modules that
only print. This module is frozen with the other scoring code.
"""

from __future__ import annotations

from collections import Counter
from typing import TYPE_CHECKING, NamedTuple

from . import wv_score, wv_splits
from .wv_report_gate import (
    BASE,
    Health,
    RunState,
    aa_controls,
    acceptance_of,
    harness_arms,
    release_gate_line,
    run_health,
    run_state,
    scored_rows,
)
from .wv_score_pairs import Pair, read_pairs, registered_pairs

if TYPE_CHECKING:
    from .wv_types import Doc

MICRO = 1_000_000
ADVISORY_LABEL = "Advisory: not part of the gated signal"


class Scope(NamedTuple):
    """The tracks or tags that `cells_of` reads, and whether they have a registered A/A control.

    A scope with `registered` set holds the tracks of the registered A/A control, and a reading
    with no control verdict is withheld (ADR-132 rule 2.5). Tags have no registered control:
    the A/A table of a tag is for information only.
    """

    names: list[str]
    registered: bool = True


class DollarReading(NamedTuple):
    """The token reading and the dollar reading of one cell that differ."""

    tokens: wv_score.Reading
    dollars: wv_score.Reading


class Cells(NamedTuple):
    """The values of one family of cost tables, by track or by task tag.

    `costs` and `readings` count the gated acceptance (ADR-132 rule 2.2).
    `readings` holds every non-base cell that has a base cell, keyed like `costs`.
    On the registered tracks, a reading whose A/A control gives no verdict reads
    `no reading` with a note (rule 2.5). `advisory` holds the judged reading of the
    same cells, which the report prints under the label `ADVISORY_LABEL` (rule 2.3);
    `judged_costs` holds their totals.
    `aa` is the A/A control per harness. `dollars` holds only the cells where the
    dollar reading gives another verdict than the token reading. `cost_only` holds
    the (harness, name) pairs where gated acceptance is 100 percent in every arm
    (rule 2.4).
    """

    costs: dict[wv_score.Key, wv_score.TrackCost]
    readings: dict[wv_score.Key, wv_score.Reading]
    aa: dict[str, Doc]
    dollars: dict[wv_score.Key, DollarReading]
    band: wv_score.Band
    advisory: dict[wv_score.Key, wv_score.Reading]
    cost_only: frozenset[tuple[str, str]]
    judged_costs: dict[wv_score.Key, wv_score.TrackCost]


PairKey = tuple[str, str, str, str]


class PairEvidence(NamedTuple):
    """The registered pairs of the protocol and their readings (ADR-132 rules 2.2, 2.3, 2.5).

    `pairs` is the registration per harness. `gated` and `advisory` are keyed by
    (harness, arm, reference, track). Both pass through the A/A withholding of the
    harness, so a failed control leaves every pair of that harness with no verdict.
    """

    pairs: dict[str, list[Pair]]
    gated: dict[PairKey, wv_score.Reading]
    advisory: dict[PairKey, wv_score.Reading]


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

    The reading counts under the acceptance that `costs` carry.

    Returns:
        The reading per (harness, arm, track), for every cell that has a base cell.
    """
    acceptance = acceptance_of(costs)
    return {
        key: wv_score.read_pair(cost, costs[key[0], BASE, key[2]], band, acceptance)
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
        acceptance = cost.acceptance
        tokens = wv_score.read_pair(cost, base, band, acceptance)
        dollars = wv_score.read_pair(_in_dollars(cost), _in_dollars(base), band, acceptance)
        if tokens.verdict != dollars.verdict:
            out[key] = DollarReading(tokens, dollars)
    return out


def cost_only_pairs(
    costs: dict[wv_score.Key, wv_score.TrackCost],
) -> frozenset[tuple[str, str]]:
    """Name each (harness, track or tag) where every arm has gated acceptance of 100 percent.

    An arm with no run does not count as accepted in full. Only costs that count
    the gated acceptance can qualify.

    Returns:
        The pairs where the verdict compares cost only (ADR-132 rule 2.4).
    """
    full: dict[tuple[str, str], bool] = {}
    for (harness, _, name), cost in costs.items():
        stands = cost.acceptance == wv_score.GATED and cost.runs > 0 and cost.accepted == cost.runs
        full[harness, name] = full.get((harness, name), True) and stands
    return frozenset(pair for pair, every in full.items() if every)


def cells_of(
    costs: dict[wv_score.Key, wv_score.TrackCost],
    harnesses: dict[str, list[str]],
    band: wv_score.Band,
    scope: Scope,
    *,
    judged: dict[wv_score.Key, wv_score.TrackCost] | None = None,
) -> Cells:
    """Compute every reading over one set of costs. `scope` names the tracks or tags to read.

    `costs` count the gated acceptance. `judged` holds the same cells counted
    under the judged acceptance, for the advisory readings. The scope says whether
    a reading with no control verdict is withheld.

    Returns:
        The costs with their readings, A/A controls, advisory readings, and dollar differences.
    """
    names, registered = scope
    controls = aa_controls(costs, harnesses, names, band)
    raw = pair_readings(costs, band)
    advisory = pair_readings(judged, band) if judged is not None else {}
    dollars = dollar_differences(costs, band)
    readings = raw
    if registered:
        readings = wv_score.withhold_verdicts(raw, controls, set(names))
        advisory = wv_score.withhold_verdicts(advisory, controls, set(names))
        withheld = {key for key, reading in readings.items() if reading is not raw[key]}
        dollars = {key: pair for key, pair in dollars.items() if key not in withheld}
    return Cells(
        costs, readings, controls, dollars, band, advisory, cost_only_pairs(costs), judged or {}
    )


def _read_registered(
    costs: dict[wv_score.Key, wv_score.TrackCost],
    pairs: dict[str, list[Pair]],
    rule: wv_score.Rule,
    cells: Cells,
    names: list[str],
) -> dict[PairKey, wv_score.Reading]:
    """Read every registered pair under one rule, then withhold by the A/A control.

    Returns:
        The readings keyed by (harness, arm, reference, track).
    """
    out: dict[PairKey, wv_score.Reading] = {}
    for harness, held in pairs.items():
        for (arm, reference), by_track in read_pairs(costs, harness, held, rule).items():
            keyed = {(harness, arm, track): reading for track, reading in by_track.items()}
            kept = wv_score.withhold_verdicts(keyed, cells.aa, set(names))
            out |= {(harness, arm, reference, key[2]): reading for key, reading in kept.items()}
    return out


def pair_evidence(cfg: Doc, cells: Cells, names: list[str]) -> PairEvidence | None:
    """Read each registered pair in the gated acceptance and in the judged acceptance.

    The reading functions are the ones the base tables use. `Evidence` does not hold
    this value: the run-1 golden test pins the field set of `Evidence`. A protocol with no
    `pairs` field (runs 1 and 2) has no pair evidence.

    Returns:
        The pair evidence, or None when the protocol registers no pairs.
    """
    if not cfg.get("pairs"):
        return None
    pairs = registered_pairs(cfg)
    gated = _read_registered(
        cells.costs, pairs, wv_score.Rule(cells.band, wv_score.GATED), cells, names
    )
    judged = _read_registered(
        cells.judged_costs, pairs, wv_score.Rule(cells.band, wv_score.JUDGED), cells, names
    )
    return PairEvidence(pairs, gated, judged)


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
    tracks = cells_of(
        wv_score.track_costs(rows, wv_score.GATED),
        harnesses,
        band,
        Scope(sorted(tasks["tracks"])),
        judged=wv_score.track_costs(rows, wv_score.JUDGED),
    )
    tags = None
    if splits is not None:
        tag_cells = cells_of(
            wv_splits.tag_costs(rows, splits),
            harnesses,
            band,
            Scope(list(wv_splits.TAGS), registered=False),
            judged=wv_splits.tag_costs(rows, splits, acceptance=wv_score.JUDGED),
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
