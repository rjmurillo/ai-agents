"""Build the paired report from scored rows.

Input: `runs.jsonl` from `wv_pipeline.py rows`, the frozen `protocol.json`,
and a folder of hand-written sections (`summary.md`, `method.md`,
`limits.md`; each is optional). Output: `report.md` and a per-run CSV.

Every number in a table comes from the rows. The cost per accepted outcome
cell shows its arithmetic: total tokens, a division sign, accepted outcomes,
and the quotient. With zero accepted outcomes the cell says so and shows no
quotient.

Usage:

    uv run --frozen python evals/workflow_value/wv_report.py --rows <runs.jsonl> \
        --protocol evals/workflow_value/protocol.json --notes <dir> \
        --out <report.md> --csv <per-task-results.csv> \
        --freeze-commit <sha> --date <YYYY-MM-DD>

With a frozen protocol, `--freeze-commit` and `--date` are required, and a run that
is not complete gets no verdict table, no cost table, and no gate line. With a draft
protocol the report renders everything and says it is a pilot, not a scored run.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from . import (
    wv_report_cells,
    wv_report_gate,
    wv_report_notes,
    wv_splits,
    wv_splits_check,
)
from .wv_report_cost import aa_table, track_table, verdict_table
from .wv_report_gate import COMPARED
from .wv_report_tables import (
    csv_text,
    parts_table,
    routing_table,
    table,
    task_table,
    validity_table,
)

if TYPE_CHECKING:
    from .wv_report_cells import Cells, Evidence
    from .wv_report_gate import Health
    from .wv_report_notes import Stamp
    from .wv_types import Doc

HERE = Path(__file__).resolve().parent
PARTS_NOTE = (
    "Sum of each token part over the scored runs, as the harness recorded it. "
    "The verdicts stay on total tokens."
)


def load_rows(path: Path) -> list[Doc]:
    return [
        json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]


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


def _harness_parts(ev: Evidence, cfg: Doc, harness: str, arms: list[str]) -> list[str]:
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
        *_dollar_block(cells, harness),
        f"### A/A control: {wv_report_notes.aa_heading(cells.aa[harness])}", "",
        aa_table(cells, harness), "",
        "### Per-task table", "",
        task_table(ev.scored, harness, arms), "",
    ]  # fmt: skip


def _validity_parts(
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


def _withheld(rows: list[Doc], cfg: Doc, tasks: Doc, stamp: Stamp) -> str:
    """Build the report of a frozen protocol and an incomplete run: no verdict, no cost.

    Returns:
        The Markdown report: header, validity, coverage, and one line that says why.
    """
    state = wv_report_gate.run_state(rows, cfg, tasks)
    health = wv_report_gate.run_health(rows, cfg)
    scored = wv_report_gate.scored_rows(rows)
    parts = [f"# {cfg['title']}", "", *wv_report_notes.header_lines(cfg, stamp), ""]
    parts += _validity_parts(rows, scored, health, cfg, stamp)
    parts += ["## Coverage", "", *wv_report_notes.coverage_lines(state, cfg, stamp), ""]
    parts += [wv_report_notes.NOT_COMPLETE, ""]
    return "\n".join(parts).rstrip() + "\n"


def render(
    rows: list[Doc], cfg: Doc, tasks: Doc, notes: dict[str, str], splits: Doc | None = None
) -> str:
    """Return the full report text. With `splits`, it holds the two registered splits too.

    `tasks` is `tasks.json`. It names the registered tracks and the scored fixtures,
    so the report can state coverage and run the A/A control on every track. `cfg` may
    carry a stamp (`wv_report_notes.with_stamp`): the freeze commit and the date that
    every count line carries. With a frozen protocol and a run that is not complete,
    the report holds no verdict and no cost. Each verdict, each ratio, the A/A control,
    coverage, and the gate line come from `wv_report_cells.evidence`. The docstring of
    `wv_report_gate` lists what this module and the table module still add up.

    Returns:
        The Markdown report, ending in one newline.
    """
    stamp = wv_report_notes.stamp_of(cfg)
    if wv_report_gate.withhold_verdict(rows, cfg, tasks):
        return _withheld(rows, cfg, tasks, stamp)
    ev = wv_report_cells.evidence(rows, cfg, tasks, splits)
    parts = [f"# {cfg['title']}", "", *wv_report_notes.header_lines(cfg, stamp), ""]
    parts += ["## Coverage", "", *wv_report_notes.coverage_lines(ev.state, cfg, stamp), ""]
    parts += [notes.get("summary", "").strip(), ""]
    parts += ["## Verdict per workflow track", ""]
    for arm in COMPARED:
        if any(arm in arms for arms in ev.harnesses.values()):
            table_text = verdict_table(ev.tracks, ev.harnesses, arm)
            parts += [f"### {arm} against base", "", table_text, ""]
    if splits is not None:
        parts += split_sections(rows, splits, ev)
    parts += [notes.get("method", "").strip(), ""]
    for harness, arms in sorted(ev.harnesses.items()):
        parts += _harness_parts(ev, cfg, harness, arms)
    parts += ["## PR babysitting track: routing", "", routing_table(ev.scored, "babysit-pr"), ""]
    parts += _validity_parts(rows, ev.scored, ev.health, cfg, stamp)
    parts += [
        "## Discarded attempts",
        "",
        *wv_report_notes.discard_lines(ev.discards, cfg, stamp),
        "",
    ]
    breakdown = parts_table(ev.scored)
    if breakdown:
        parts += ["## Token breakdown", "", PARTS_NOTE, "", breakdown, ""]
    parts += [notes.get("limits", "").strip(), ""]
    return "\n".join(parts).rstrip() + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--rows", type=Path, required=True)
    parser.add_argument("--protocol", type=Path, default=HERE / "protocol.json")
    parser.add_argument("--splits", type=Path, default=HERE / "splits.json")
    parser.add_argument("--tasks", type=Path, default=HERE / "tasks.json")
    parser.add_argument("--no-splits", action="store_true", help="for rows of unscored tasks")
    parser.add_argument("--notes", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--csv", type=Path)
    parser.add_argument("--freeze-commit", help="commit that froze the protocol (frozen runs)")
    parser.add_argument("--date", help="report date, YYYY-MM-DD (frozen runs)")
    args = parser.parse_args(argv)
    rows = load_rows(args.rows)
    cfg = json.loads(args.protocol.read_text(encoding="utf-8"))
    try:
        stamp = wv_report_notes.make_stamp(cfg, args.freeze_commit, args.date)
    except ValueError as err:
        print(err, file=sys.stderr)
        return 2
    notes = {}
    if args.notes:
        notes = {p.stem: p.read_text(encoding="utf-8") for p in sorted(args.notes.glob("*.md"))}
    tasks = json.loads(args.tasks.read_text(encoding="utf-8"))
    splits = None
    if not args.no_splits:
        splits = json.loads(args.splits.read_text(encoding="utf-8"))
        problems = wv_splits_check.validate(splits, tasks) + wv_splits.untagged(rows, splits)
        if problems:
            print("\n".join(["splits.json does not fit:", *problems]), file=sys.stderr)
            return 2
    args.out.write_text(
        render(rows, wv_report_notes.with_stamp(cfg, stamp), tasks, notes, splits), encoding="utf-8"
    )
    if args.csv:
        args.csv.write_text(csv_text(rows), encoding="utf-8")
    print(f"wrote {args.out} from {len(rows)} rows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
