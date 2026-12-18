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
    harness_arms,
    release_gate_line,
    run_health,
    run_state,
    scored_rows,
)

if TYPE_CHECKING:
    from .wv_types import Doc

MICRO = 1_000_000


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
        key: wv_score.read_pair(cost, costs[key[0], BASE, key[2]], band, "judged")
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
        tokens = wv_score.read_pair(cost, base, band, "judged")
        dollars = wv_score.read_pair(_in_dollars(cost), _in_dollars(base), band, "judged")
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
    tracks = cells_of(
        wv_score.track_costs(rows, "judged"), harnesses, band, sorted(tasks["tracks"])
    )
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
