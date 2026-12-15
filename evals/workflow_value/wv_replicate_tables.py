"""Tables of the replication summary: values of two runs side by side.

Each function reads the `Evidence` of a run, which `wv_report_cells.evidence`
computed for that run alone, and writes Markdown. The rows of two runs are
never pooled. No function here decides a verdict.
"""

from __future__ import annotations

import operator
from typing import TYPE_CHECKING, NamedTuple

from . import wv_report_notes
from .wv_report_gate import COMPARED
from .wv_report_tables import table
from .wv_score_types import NO_READING

if TYPE_CHECKING:
    from .wv_report_cells import Cells, Evidence
    from .wv_report_notes import Stamp
    from .wv_score_types import Reading
    from .wv_types import Doc

NOT_GIVEN = "not given by the CLI"
NO_CELL = "not run"


class Run(NamedTuple):
    """One run: its label, rows, protocol, stamp, and the evidence of its own rows."""

    label: str
    rows: list[Doc]
    cfg: Doc
    stamp: Stamp
    ev: Evidence


class Cell(NamedTuple):
    """The ratio text and the verdict of one cell in one run."""

    ratio: str
    verdict: str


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


def _cell(reading: Reading | None) -> Cell:
    if reading is not None and reading.verdict != NO_READING:
        ratio = f"{reading.ratio:.3f}" if reading.ratio is not None else "no quotient"
        return Cell(ratio, reading.verdict)
    return Cell(NO_READING, NO_READING)


def compare(first: Cells, second: Cells, arm: str) -> list[Compared]:
    """Pair the readings of one arm in both runs, one entry per harness and name.

    Returns:
        The pairs in sorted order. A reading that one run lacks reads as no reading.
    """
    keys = {key for cells in (first, second) for key in cells.readings if key[1] == arm}
    return [
        Compared(
            key[0], key[2], arm, _cell(first.readings.get(key)), _cell(second.readings.get(key))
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
    body = [
        [p.harness, p.name, p.old.ratio, p.old.verdict, p.new.ratio, p.new.verdict, p.change()]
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


def changed_sentence(runs: list[Run]) -> str:
    """State how many track verdicts changed between the runs, and name each one.

    Returns:
        One sentence with the commit and the date of each run.
    """
    pairs = [p for found in track_pairs(runs[0].ev, runs[1].ev).values() for p in found]
    changed = [p for p in pairs if p.change().startswith("yes")]
    where = _where(runs)
    head = f"{len(changed)} of {len(pairs)} verdicts changed"
    if not changed:
        return f"{head}. {where}"
    named = ", ".join(
        f"{p.harness} {p.name} {p.arm} ({p.old.verdict} to {p.new.verdict})" for p in changed
    )
    return f"{head}: {named}. {where}"


def _where(runs: list[Run]) -> str:
    """Write the anchor of each run once: its commit and its date.

    Returns:
        The anchors joined by a space.
    """
    return " ".join(dict.fromkeys(wv_report_notes.anchor(run.cfg, run.stamp) for run in runs))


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
    scored = [r for r in run.ev.scored if r["harness"] == harness and r["arm"] == arm]
    if not scored:
        return NO_CELL
    return f"{sum(1 for r in scored if r.get('accepted'))} of {len(scored)}"


def accepted_lines(runs: list[Run]) -> list[str]:
    """Build the section "Accepted outcomes": accepted of scored per harness and arm and run.

    Returns:
        The Markdown lines.
    """
    pairs = sorted({(h, a) for run in runs for h, arms in run.ev.harnesses.items() for a in arms})
    body = [[h, a, *[_accepted(run, h, a) for run in runs]] for h, a in pairs]
    header = ["Harness", "Arm", *[f"Accepted of scored, {run.label}" for run in runs]]
    return ["## Accepted outcomes", "", table(header, body), ""]


def _dollars(rows: list[Doc]) -> float | None:
    found = [float(r["cost_usd"]) for r in rows if r.get("cost_usd") is not None]
    return sum(found) if found else None


def _money(value: float | None) -> str:
    return f"${value:,.2f}" if value is not None else NOT_GIVEN


def _tokens(rows: list[Doc]) -> int:
    return sum(int(r.get("tokens") or 0) for r in rows)


def _spend_row(run: Run, harness: str, part: list[Doc]) -> list[str]:
    return [run.label, harness, f"{len(part):,}", f"{_tokens(part):,}", _money(_dollars(part))]


def spend_lines(runs: list[Run]) -> list[str]:
    """Build the section "Spend": attempts, tokens, and dollars of all rows, void rows included.

    Returns:
        The Markdown lines: a table, a total line per run, and the token multiple.
    """
    where = _where(runs)
    body = [
        _spend_row(run, harness, [r for r in run.rows if r["harness"] == harness])
        for run in runs
        for harness in sorted(run.ev.harnesses)
    ]
    totals = [_tokens(run.rows) for run in runs]
    lines = [
        f"Total, {run.label}: {len(run.rows):,} attempts, {_tokens(run.rows):,} tokens, "
        f"{_money(_dollars(run.rows))}. {wv_report_notes.anchor(run.cfg, run.stamp)}"
        for run in runs
    ]
    header = ["Run", "Harness", "Attempts", "Tokens", "Dollars"]
    multiple = f"{totals[1] / totals[0]:.2f}" if totals[0] else "n/a"
    ratio = f"Tokens of {runs[1].label} over tokens of {runs[0].label}: {multiple}. {where}"
    return ["## Spend", "", table(header, body), "", *lines, "", ratio, ""]
