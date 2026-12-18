"""Tables of the replication summary: values of two runs side by side.

Each function reads the `Evidence` of a run, which `wv_report_cells.evidence`
computed for that run alone, and writes Markdown. The rows of two runs are
never pooled. No function here decides a verdict or a ratio. They add up counts
for display.
"""

from __future__ import annotations

import operator
from typing import TYPE_CHECKING, NamedTuple

from . import wv_report_notes
from .wv_report_cells import ADVISORY_LABEL
from .wv_report_cost import where
from .wv_report_gate import COMPARED
from .wv_report_tables import table
from .wv_score_types import NO_READING

if TYPE_CHECKING:
    from .wv_report_cells import Cells, Evidence
    from .wv_report_notes import Stamp
    from .wv_score_types import Reading
    from .wv_types import Doc

NO_CELL = "not run"


class Run(NamedTuple):
    """One run: its label, rows, protocol, stamp, and the evidence of its own rows."""

    label: str
    rows: list[Doc]
    cfg: Doc
    stamp: Stamp
    ev: Evidence


class Cell(NamedTuple):
    """The ratio text and the gated verdict of one cell in one run.

    `advisory` is the judged verdict of the cell (ADR-132 rule 2.3).
    """

    ratio: str
    verdict: str
    advisory: str = NO_READING


class Compared(NamedTuple):
    """One cell in both runs. `old` is the first run, `new` the second."""

    harness: str
    name: str
    arm: str
    old: Cell
    new: Cell

    def change(self) -> str:
        """Say whether the verdict changed.

        Returns:
            `no reading` when neither run has one, `no` when the verdicts match,
            else `yes: <old> to <new>`.
        """
        if self.old.verdict == self.new.verdict:
            return "no reading" if self.old.verdict == NO_READING else "no"
        return f"yes: {self.old.verdict} to {self.new.verdict}"


def _cell(reading: Reading | None, advisory: Reading | None = None) -> Cell:
    judged = advisory.verdict if advisory is not None else NO_READING
    if reading is not None and reading.verdict != NO_READING:
        ratio = f"{reading.ratio:.3f}" if reading.ratio is not None else "no quotient"
        return Cell(ratio, reading.verdict, judged)
    return Cell(NO_READING, NO_READING, judged)


def compare(first: Cells, second: Cells, arm: str) -> list[Compared]:
    """Pair the readings of one arm in both runs, one entry per harness and name.

    Returns:
        The pairs in sorted order. A reading that one run lacks reads as no reading.
    """
    keys = {key for cells in (first, second) for key in cells.readings if key[1] == arm}
    return [
        Compared(
            key[0],
            key[2],
            arm,
            _cell(first.readings.get(key), first.advisory.get(key)),
            _cell(second.readings.get(key), second.advisory.get(key)),
        )
        for key in sorted(keys, key=operator.itemgetter(0, 2))
    ]


def change_table(pairs: list[Compared], labels: tuple[str, str], name_header: str) -> str:
    """Write the table of one arm: both ratios, both verdicts, and the change.

    Returns:
        The Markdown table.
    """
    first, second = labels
    header = ["Harness", name_header, f"Ratio, {first}", f"Verdict, {first}"]
    header += [f"Ratio, {second}", f"Verdict, {second}", "Verdict changed"]
    header += [f"{ADVISORY_LABEL}, judged verdict, {first}"]
    header += [f"{ADVISORY_LABEL}, judged verdict, {second}"]
    body = [
        [
            p.harness,
            p.name,
            p.old.ratio,
            p.old.verdict,
            p.new.ratio,
            p.new.verdict,
            p.change(),
            p.old.advisory,
            p.new.advisory,
        ]
        for p in pairs
    ]
    return table(header, body)


def _arm_tables(
    pairs_of: dict[str, list[Compared]], labels: tuple[str, str], name_header: str
) -> list[str]:
    lines: list[str] = []
    for arm, pairs in pairs_of.items():
        if pairs:
            lines += [f"### {arm} against base", "", change_table(pairs, labels, name_header), ""]
    return lines


def track_pairs(first: Evidence, second: Evidence) -> dict[str, list[Compared]]:
    """Pair the track readings of both runs, per compared arm.

    Returns:
        Arm name to the pairs.
    """
    return {arm: compare(first.tracks, second.tracks, arm) for arm in COMPARED}


def tag_pairs(first: Evidence, second: Evidence) -> dict[str, list[Compared]]:
    """Pair the task tag readings of both runs, per compared arm. Empty without tag evidence.

    Returns:
        Arm name to the pairs.
    """
    if first.tags is not None and second.tags is not None:
        return {arm: compare(first.tags.cells, second.tags.cells, arm) for arm in COMPARED}
    return {}


def replication_lines(runs: list[Run]) -> list[str]:
    """Build the two sections "Replication by track" and "Replication by task tag".

    Returns:
        The Markdown lines. The tag section is absent without tag evidence.
    """
    labels = (runs[0].label, runs[1].label)
    first, second = runs[0].ev, runs[1].ev
    lines = ["## Replication by track", ""]
    lines += _arm_tables(track_pairs(first, second), labels, "Track")
    tags = tag_pairs(first, second)
    if tags:
        lines += ["## Replication by task tag", ""]
        lines += _arm_tables(tags, labels, "Task tag")
    return lines


def _changes(name: str, found: dict[str, list[Compared]]) -> str:
    """Write one sentence: the verdicts that changed, per compared arm, with each one named.

    A cell with no reading in both runs is left out of the count and counted apart.

    Returns:
        The sentence, with the count per arm and the name of each changed verdict.
    """
    seen = {arm: [p for p in group if p.change() != NO_READING] for arm, group in found.items()}
    changed = [p for group in seen.values() for p in group if p.change().startswith("yes")]
    per_arm = ", ".join(f"{arm} {len(group)}" for arm, group in seen.items())
    text = f"{name}: {len(changed)} of {sum(len(g) for g in seen.values())} verdicts changed ({per_arm})"
    if changed:
        text += ": " + ", ".join(
            f"{p.harness} {p.name} {p.arm} ({p.old.verdict} to {p.new.verdict})" for p in changed
        )
    empty = sum(len(group) for group in found.values()) - sum(len(g) for g in seen.values())
    return (
        text + "." + (f" Cells with no reading in either run, left out: {empty}." if empty else "")
    )


def changed_sentence(runs: list[Run]) -> str:
    """State how many verdicts changed between the runs, for tracks and for task tags.

    Returns:
        One sentence per kind, then the commit of each run and the summary date.
    """
    first, second = runs[0].ev, runs[1].ev
    sentences = [_changes("Tracks", track_pairs(first, second))]
    if tags := tag_pairs(first, second):
        sentences.append(_changes("Task tags", tags))
    return " ".join([*sentences, where(runs)])


def _ratios(control: Doc) -> list[float]:
    return [r.ratio for r in control["readings"].values() if r.ratio is not None]


def _aa_row(harness: str, run: Run) -> list[str]:
    if harness not in run.ev.tracks.aa:
        return [harness, run.label, NO_CELL, "n/a", "n/a"]
    control = run.ev.tracks.aa[harness]
    found = _ratios(control)
    low, high = (f"{min(found):.3f}", f"{max(found):.3f}") if found else ("n/a", "n/a")
    return [harness, run.label, wv_report_notes.aa_heading(control), low, high]


def aa_lines(runs: list[Run]) -> list[str]:
    """Build the section "A/A control": per harness and run, the state and the ratio range.

    Returns:
        The Markdown lines.
    """
    names = sorted({h for run in runs for h in run.ev.harnesses})
    body = [_aa_row(harness, run) for harness in names for run in runs]
    header = ["Harness", "Run", "Control", "Lowest A/A ratio", "Highest A/A ratio"]
    return ["## A/A control", "", table(header, body), ""]


def _accepted(run: Run, harness: str, arm: str) -> str:
    """Write the gated accepted count of one arm, with the judged count beside it.

    The counts are the sums of the cells that `wv_report_cells` computed.

    Returns:
        `<gated> of <scored> (judged <judged>)`, or the no-cell text.
    """
    cells = run.ev.tracks
    mine = [key for key in cells.costs if key[:2] == (harness, arm)]
    if not mine:
        return NO_CELL
    gated = sum(cells.costs[key].accepted for key in mine)
    judged = sum(cells.judged_costs[key].accepted for key in mine)
    scored = sum(cells.costs[key].runs for key in mine)
    return f"{gated} of {scored} (judged {judged})"


def _cost_only(runs: list[Run]) -> list[str]:
    """Say per run on how many harness and track pairs the gated verdict compares cost only.

    A pair qualifies when gated acceptance is 100 percent in every arm (ADR-132 rule 2.4).
    The pairs come from `wv_report_cells`.

    Returns:
        One sentence per run that has such a pair.
    """
    lines = []
    for run in runs:
        cells = run.ev.tracks
        total = len({(key[0], key[2]) for key in cells.costs})
        if cells.cost_only:
            lines.append(
                f"In {run.label}, gated acceptance is 100 percent in every arm on "
                f"{len(cells.cost_only)} of {total} harness and track pairs, "
                "so the gated verdict of each of those tracks compares cost only."
            )
    return lines


def accepted_lines(runs: list[Run]) -> list[str]:
    """Build the section "Accepted outcomes": accepted of scored per harness and arm and run.

    Returns:
        The Markdown lines.
    """
    pairs = sorted({(h, a) for run in runs for h, arms in run.ev.harnesses.items() for a in arms})
    body = [[h, a, *[_accepted(run, h, a) for run in runs]] for h, a in pairs]
    header = ["Harness", "Arm", *[f"Gated accepted of scored, {run.label}" for run in runs]]
    return ["## Accepted outcomes", "", table(header, body), "", *_cost_only(runs), ""]
