# taste-lint: ignore file-size, one set of cost tables and the spend section of the report.
"""Cost tables of the report, and the spend section of the replication summary.

The report tables print values that `wv_report_cells` computed. They compute no verdict.
The spend section adds up the rows of each run for display only.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, NamedTuple

from . import wv_report_cells, wv_report_notes
from .wv_report_cells import ADVISORY_LABEL
from .wv_report_gate import AA, BASE
from .wv_report_tables import NOT_MEASURED, num, table
from .wv_score_gate import cost_tokens

if TYPE_CHECKING:
    from . import wv_score
    from .wv_replicate_tables import Run
    from .wv_report_cells import Cells, PairEvidence
    from .wv_score_pairs import Pair
    from .wv_types import Doc

NOT_GIVEN = "not given by the CLI"


def cpao_cell(cost: wv_score.TrackCost) -> str:
    """Show total tokens over accepted outcomes, with the quotient.

    Returns:
        The cell text.
    """
    if cost.accepted == 0:
        return f"{num(cost.tokens_low)} tokens, 0 accepted: no quotient"
    return f"{num(cost.tokens_low)} / {cost.accepted} = {num(cost.cpao())}"


def dollar_cell(cost: wv_score.TrackCost) -> str:
    if cost.dollars is None:
        return NOT_MEASURED
    if cost.accepted == 0:
        return f"${cost.dollars:.2f}, 0 accepted: no quotient"
    return f"${cost.dollars:.2f} / {cost.accepted} = ${cost.dollars_per_accepted():.3f}"


def dollar_ratio(cost: wv_score.TrackCost, base: wv_score.TrackCost | None) -> str:
    """Show the arm's dollars per accepted outcome over the base arm's, when both exist.

    Returns:
        The ratio with three digits, or `n/a`.
    """
    ratio = wv_report_cells.dollar_ratio(cost, base)
    return f"{ratio:.3f}" if ratio is not None else "n/a"


def advisory_cell(cells: Cells, key: wv_score.Key) -> str:
    """Show the judged reading of one cell. It is not part of the gated signal.

    Returns:
        The judged accepted count, verdict, and ratio, or `n/a` when the cell has no judged reading.
    """
    if key in cells.advisory and key in cells.judged_costs:
        return judged_text(cells.advisory[key], cells.judged_costs[key])
    return "n/a"


def judged_text(reading: wv_score.Reading, cost: wv_score.TrackCost) -> str:
    """Show a judged reading with its judged accepted count.

    Returns:
        The text: the judged accepted count, the verdict, and the ratio.
    """
    ratio = f"{reading.ratio:.3f}" if reading.ratio is not None else "no quotient"
    return f"judged accepted {cost.accepted}: {reading.verdict} ({ratio})"


def track_table(cells: Cells, harness: str, arms: list[str]) -> str:
    """One row per track and arm: counts, cost per accepted outcome, verdict.

    Returns:
        The Markdown table.
    """
    costs = cells.costs
    body: list[list[str]] = []
    tracks = sorted({key[2] for key in costs if key[0] == harness})
    for track in tracks:
        for arm in arms:
            if (harness, arm, track) not in costs:
                continue
            cost = costs[harness, arm, track]
            verdict, ratio = ("baseline", "1.000") if arm == BASE else ("no base", "n/a")
            reading = cells.readings.get((harness, arm, track))
            if reading is not None:
                verdict = reading.verdict + (" (flagged)" if reading.flagged else "")
                ratio = f"{reading.ratio:.3f}" if reading.ratio is not None else "n/a"
            body.append(
                [
                    track,
                    arm,
                    str(cost.runs),
                    str(cost.accepted),
                    cpao_cell(cost),
                    ratio,
                    verdict,
                    advisory_cell(cells, (harness, arm, track)),
                    dollar_cell(cost),
                    dollar_ratio(cost, costs.get((harness, BASE, track))),
                    f"{cost.skill_started} of {cost.runs}",
                    str(cost.rework_items),
                    num(cost.seconds),
                    str(cost.missing_usage),
                ]
            )
    header = [
        "Track", "Arm", "Runs", "Accepted (gated)",
        "Tokens / accepted = tokens per accepted outcome",
        "Ratio to base", "Reading (gated)", ADVISORY_LABEL,
        "CLI dollars per accepted outcome", "Dollar ratio to base",
        "Runs with a skill start",
        "Rework items", "Seconds", "Runs with no usage record",
    ]  # fmt: skip
    return table(header, body)


def _verdict_cell(cells: Cells, arm: str, key: wv_score.Key) -> str:
    if key not in cells.readings:
        return "not run"
    reading = cells.readings[key]
    ratio = f"ratio {reading.ratio:.3f}" if reading.ratio is not None else "no quotient"
    text = f"{arm} {reading.verdict} ({ratio}){' ' + reading.note if reading.note else ''}"
    if cells.advisory:
        text += f". {ADVISORY_LABEL}: {advisory_cell(cells, key)}"
    return text


def verdict_table(cells: Cells, harnesses: dict[str, list[str]], arm: str) -> str:
    """One row per track: the verdict of `arm` against base on each harness.

    Returns:
        The Markdown table.
    """
    names = sorted(h for h, arms in harnesses.items() if arm in arms)
    readings = cells.readings
    tracks = sorted({key[2] for key in readings if key[1] == arm and key[0] in names})
    body = [
        [track, *[_verdict_cell(cells, arm, (h, arm, track)) for h in names]] for track in tracks
    ]
    return table(["Track", *names], body)


def _pair_gated_cell(reading: wv_score.Reading | None) -> str:
    if reading is None:
        return "not run"
    ratio = f"ratio {reading.ratio:.3f}" if reading.ratio is not None else "no quotient"
    flag = " (flagged)" if reading.flagged else ""
    return f"{reading.verdict}{flag} ({ratio}){' ' + reading.note if reading.note else ''}"


def _pair_judged_cell(
    evidence: PairEvidence, cells: Cells, of: tuple[str, Pair], track: str
) -> str:
    """Show the judged reading of one track of a registered pair, with the count of its arm.

    Returns:
        The judged text, or `n/a` when the track has no judged reading or no judged cost.
    """
    harness, pair = of
    reading_key = (harness, pair.arm, pair.reference, track)
    cost_key = (harness, pair.arm, track)
    if reading_key in evidence.advisory and cost_key in cells.judged_costs:
        return judged_text(evidence.advisory[reading_key], cells.judged_costs[cost_key])
    return "n/a"


def pair_table(cells: Cells, evidence: PairEvidence, harness: str, pair: Pair) -> str:
    """One row per track: the gated verdict of a registered pair and the judged verdict beside it.

    The judged accepted count comes from the arm of the pair (ADR-132 rule 2.3).

    Returns:
        The Markdown table.
    """
    key = (harness, pair.arm, pair.reference)
    tracks = sorted(k[3] for k in evidence.gated if k[:3] == key)
    body = [
        [
            track,
            _pair_gated_cell(evidence.gated.get((*key, track))),
            _pair_judged_cell(evidence, cells, (harness, pair), track),
        ]
        for track in tracks
    ]
    return table(["Track", "Reading (gated)", ADVISORY_LABEL], body)


def _aa_reading(track: str, control: Doc) -> list[str]:
    """Give the ratio and the state of one registered track in the A/A table.

    Returns:
        Two cells: the ratio, and `inside`, `outside` with the reading note when there
        is one, `not run`, or the reading note of a `no reading` track, which names the
        reason and the floor.
    """
    readings = control["readings"]
    if track not in readings:
        return ["n/a", "not run"]
    ratio, note = readings[track].ratio, readings[track].note
    state = "inside"
    if track in control["outside"]:
        state = f"outside ({note})" if note else "outside"
    elif track in control["no_reading"]:
        state = note or "no reading"
    return [f"{ratio:.3f}" if ratio is not None else "no quotient", state]


def aa_table(cells: Cells, harness: str) -> str:
    """The A/A control: the verdict rule applied to the second base arm, per registered name.

    The control comes from the gate module. A registered name with no reading shows `not run`.

    Returns:
        The Markdown table.
    """
    control = cells.aa[harness]
    registered = sorted(set(control["readings"]) | set(control["missing"]))
    body = [
        [
            track,
            *[
                cpao_cell(cells.costs[harness, arm, track])
                if (harness, arm, track) in cells.costs
                else "not run"
                for arm in (BASE, AA)
            ],
            *_aa_reading(track, control),
        ]
        for track in registered
    ]
    band = cells.band
    header = ["Track", BASE, "A/A", "A/A over base", f"Reading (band {band.lo}, {band.hi})"]
    return table(header, body)


def where(runs: list[Run]) -> str:
    """Write the anchor of each run once: its commit and its date.

    Returns:
        The anchors joined by a space.
    """
    return " ".join(dict.fromkeys(wv_report_notes.anchor(run.cfg, run.stamp) for run in runs))


class Priced(NamedTuple):
    """The rows of one harness in one run and the dollar figures that those rows carry."""

    harness: str
    rows: int
    tokens: int
    priced: int
    dollars: float


def _priced(harness: str, part: list[Doc]) -> Priced:
    found = [float(r["cost_usd"]) for r in part if r.get("cost_usd") is not None]
    return Priced(harness, len(part), total_tokens(part), len(found), sum(found))


def _money(part: Priced) -> str:
    if part.priced == 0:
        return NOT_GIVEN
    text = f"${part.dollars:,.2f}"
    if part.priced == part.rows:
        return text
    return f"{text} ({part.priced} of {part.rows} rows have a figure)"


def _total_money(parts: list[Priced]) -> str:
    """Write the dollars of a run: a bare sum only when every row of every harness has a figure.

    Returns:
        The sum, with a note of what it covers when a row has no figure, or `not given`.
    """
    if not any(part.priced for part in parts):
        return NOT_GIVEN
    text = f"${sum(part.dollars for part in parts):,.2f}"
    if all(part.priced == part.rows for part in parts):
        return text
    covered = [p.harness for p in parts if p.priced == p.rows]
    covered += [f"{p.harness} {p.priced} of {p.rows} rows" for p in parts if 0 < p.priced < p.rows]
    missing = [f"{p.harness} {NOT_GIVEN}" for p in parts if p.priced == 0]
    return f"{text} ({'; '.join([', '.join(covered) + ' only', *missing])})"


def total_tokens(rows: list[Doc]) -> int:
    return sum(cost_tokens(r) or 0 for r in rows)


def spend_lines(runs: list[Run]) -> list[str]:
    """Build the section "Spend": attempts, tokens, and dollars of all rows, void rows included.

    Returns:
        The Markdown lines: a table, the base of the counts, a total line per run, and the
        token multiple.
    """
    groups = [
        [_priced(h, [r for r in run.rows if r["harness"] == h]) for h in sorted(run.ev.harnesses)]
        for run in runs
    ]
    body = [
        [run.label, p.harness, f"{p.rows:,}", f"{p.tokens:,}", _money(p)]
        for run, group in zip(runs, groups, strict=True)
        for p in group
    ]
    voids = ", ".join(f"{run.label}: {sum(1 for r in run.rows if r.get('void'))}" for run in runs)
    base = f"Attempts and tokens count all rows, void attempts included. Void rows, {voids}."
    totals = [total_tokens(run.rows) for run in runs]
    lines = [
        f"Total, {run.label}: {len(run.rows):,} attempts, {total_tokens(run.rows):,} tokens, "
        f"{_total_money(group)}. {wv_report_notes.anchor(run.cfg, run.stamp)}"
        for run, group in zip(runs, groups, strict=True)
    ]
    header = ["Run", "Harness", "Attempts", "Tokens", "Dollars"]
    multiple = f"{totals[1] / totals[0]:.2f}" if totals[0] else "n/a"
    ratio = f"Tokens of {runs[1].label} over tokens of {runs[0].label}: {multiple}. {where(runs)}"
    return ["## Spend", "", table(header, body), "", base, "", *lines, "", ratio, ""]
