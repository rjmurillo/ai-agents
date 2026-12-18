"""Section builders of the paired report: each returns the Markdown lines of one section.

`wv_report` joins these lines into one text or into the part files. A builder
reads values that `wv_report_cells` computed and writes words. It decides no
verdict.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from . import wv_report_gate, wv_report_notes, wv_splits
from .wv_report_cost import aa_table, pair_table, track_table, verdict_table
from .wv_report_gate import COMPARED
from .wv_report_tables import table, task_table, validity_table

if TYPE_CHECKING:
    from .wv_report_cells import Cells, Evidence, PairEvidence
    from .wv_report_gate import Health
    from .wv_report_notes import Stamp
    from .wv_types import Doc


def head(cfg: Doc, stamp: Stamp, part: str | None = None) -> list[str]:
    """Write the title and the header line that every file of the report starts with.

    A part file adds its name to the title, so each file stands alone.

    Returns:
        The Markdown lines: level-1 heading, blank line, header line, blank line.
    """
    title = f"{cfg['title']}: {part}" if part is not None else cfg["title"]
    return [f"# {title}", "", *wv_report_notes.header_lines(cfg, stamp), ""]


def verdict_lines(ev: Evidence) -> list[str]:
    """Build the section "Verdict per workflow track": one table per compared arm.

    Returns:
        The Markdown lines.
    """
    parts = ["## Verdict per workflow track", ""]
    for arm in COMPARED:
        if any(arm in arms for arms in ev.harnesses.values()):
            table_text = verdict_table(ev.tracks, ev.harnesses, arm)
            parts += [f"### {arm} against base", "", table_text, ""]
    only = wv_report_notes.cost_only_lines(ev.tracks)
    parts = [*parts, *only, ""] if only else parts
    return parts


def pair_lines(ev: Evidence, pairs: PairEvidence | None) -> list[str]:
    """Build the section "Verdict per registered pair": a table per pair, with its limit.

    The gated reading comes first (ADR-132 rule 2.2) and the judged reading sits beside it
    under the advisory label (rule 2.3). A harness whose A/A control fails shows no verdict
    for its pairs (rule 2.5). A protocol with no `pairs` field has no section.

    Returns:
        The Markdown lines, empty when the protocol registers no pairs.
    """
    if pairs is None:
        return []
    parts = ["## Verdict per registered pair", ""]
    for harness, held in sorted(pairs.pairs.items()):
        for pair in held:
            parts += [f"### {harness}: {pair.arm} against {pair.reference}", ""]
            if pair.limit:
                parts += [f"Limit: {pair.limit}", ""]
            parts += [pair_table(ev.tracks, pairs, harness, pair), ""]
    return parts


def _relabel(text: str, label: str) -> str:
    return text.replace("| Track |", f"| {label} |", 1)


def split_sections(rows: list[Doc], splits: Doc, ev: Evidence) -> list[str]:
    """Build the two registered splits: verdict per task tag, and corrections by type.

    The values come from `ev`, which the gate module computed. Without tag
    evidence (the report ran without splits), there are no lines.

    Returns:
        The Markdown lines of both sections.
    """
    if ev.tags is None:
        return []
    cells, harnesses = ev.tags.cells, ev.harnesses
    label = "Task tag"
    parts = ["## Verdict per task tag", "", *wv_splits.tag_intro(splits), ""]
    for arm in COMPARED:
        if any(arm in arms for arms in harnesses.values()):
            text = _relabel(verdict_table(cells, harnesses, arm), label)
            parts += [f"### {arm} against base, by task tag", "", text, ""]
    parts += [ev.tags.gate_line, ""]
    for harness, arms in sorted(harnesses.items()):
        state = wv_report_notes.aa_heading(cells.aa[harness])
        parts += [
            f"### {harness}: cost per accepted outcome, by task tag",
            "",
            _relabel(track_table(cells, harness, arms), label),
            "",
            *_dollar_block(cells, harness),
            f"### {harness}: A/A by task tag (not the registered control): {state}",
            "",
            wv_splits.TAG_AA_NOTE,
            "",
            _relabel(aa_table(cells, harness), label),
            "",
        ]
    body = wv_splits.correction_rows(rows, splits)
    parts += ["## Corrections by type, per arm", "", *wv_splits.CORRECTION_INTRO, ""]
    return [*parts, table(wv_splits.CORRECTION_HEADER, body), ""]


def _dollar_block(cells: Cells, harness: str) -> list[str]:
    """Return the lines on cells where dollars read differently from tokens, with a blank line.

    Returns:
        The lines, empty when no cell differs.
    """
    lines = wv_report_notes.dollar_lines(cells, harness)
    return [*lines, ""] if lines else []


def _cost_only_block(cells: Cells, harness: str) -> list[str]:
    """Return the cost-only lines of one harness, with a blank line.

    Returns:
        The lines, empty when no track of the harness qualifies.
    """
    lines = wv_report_notes.cost_only_lines(cells, harness)
    return [*lines, ""] if lines else []


def harness_parts(ev: Evidence, cfg: Doc, harness: str, arms: list[str]) -> list[str]:
    """Build the section of one harness: cost per track, A/A control, per-task table.

    Returns:
        The Markdown lines.
    """
    model = cfg["harnesses"][harness]["model"]
    cells = ev.tracks
    return [
        f"## {harness}: model `{model}`", "",
        "### Cost per accepted outcome, by track", "",
        track_table(cells, harness, arms), "",
        *_cost_only_block(cells, harness),
        *_dollar_block(cells, harness),
        f"### A/A control: {wv_report_notes.aa_heading(cells.aa[harness])}", "",
        aa_table(cells, harness), "",
        "### Per-task table", "",
        task_table(ev.scored, harness, arms), "",
    ]  # fmt: skip


def validity_parts(
    rows: list[Doc],
    scored: list[Doc],
    health: dict[tuple[str, str], Health],
    cfg: Doc,
    stamp: Stamp,
) -> list[str]:
    """Build the validity section: the table, then the run-health counts.

    Returns:
        The Markdown lines.
    """
    where = wv_report_notes.anchor(cfg, stamp)
    return [
        "## Validity", "",
        f"Counts of attempts and scored runs per harness and arm. {where}", "",
        validity_table(rows, scored), "",
        *wv_report_notes.health_lines(health, cfg, stamp), "",
    ]  # fmt: skip


def withheld(rows: list[Doc], cfg: Doc, tasks: Doc, stamp: Stamp) -> str:
    """Build the report of a frozen protocol and an incomplete run: no verdict, no cost.

    Returns:
        The Markdown report: header, validity, coverage, and one line that says why.
    """
    state = wv_report_gate.run_state(rows, cfg, tasks)
    health = wv_report_gate.run_health(rows, cfg)
    scored = wv_report_gate.scored_rows(rows)
    parts = head(cfg, stamp)
    parts += validity_parts(rows, scored, health, cfg, stamp)
    parts += ["## Coverage", "", *wv_report_notes.coverage_lines(state, cfg, stamp), ""]
    parts += [wv_report_notes.NOT_COMPLETE, ""]
    return "\n".join(parts).rstrip() + "\n"
