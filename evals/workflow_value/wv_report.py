"""Build the paired report from scored rows.

Input: `runs.jsonl` from `wv_pipeline.py rows`, the frozen `protocol.json`,
and a folder of hand-written sections (`summary.md`, `method.md`,
`limits.md`, and `status.md`; each is optional). Output: a folder of Markdown
files and a per-run CSV.

The folder holds `report.md` (header, status note, coverage, summary, verdict
per workflow track, the list of parts, limits), `splits.md` (verdict per task
tag, corrections by type), one file per harness (`claude.md`, `codex.md`), and
`record.md` (method, routing, validity, discarded attempts, token breakdown).
Every file starts with the title and the header line, so each stands alone. A
withheld report (a frozen protocol and a run that is not complete) is the one
file `report.md`.

Every number in a table comes from the rows. The cost per accepted outcome
cell shows its arithmetic: total tokens, a division sign, accepted outcomes,
and the quotient. With zero accepted outcomes the cell says so and shows no
quotient.

Usage:

    uv run --frozen python -m evals.workflow_value.wv_report --rows <runs.jsonl> \
        --protocol evals/workflow_value/protocol.json --notes <dir> \
        --out <report folder> --csv <per-task-results.csv> \
        --freeze-commit <sha> --date <YYYY-MM-DD>

The folder is created when it is absent. A run removes the report files of an earlier
run that it does not write again, and leaves every other file in the folder. With a frozen protocol, `--freeze-commit`
and `--date` are required, `--tasks` and `--splits` must match the hashes in its
`frozen` block (`wv_report_inputs`; exit 2 otherwise), and a run that is not complete gets no verdict table,
no cost table, and no gate line. With a draft protocol the report renders
everything and says it is a pilot, not a scored run. With a draft or a frozen
protocol, rows of a model that the protocol does not register give exit 2.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from . import (
    wv_report_cells,
    wv_report_gate,
    wv_report_notes,
    wv_report_sections,
    wv_splits,
    wv_splits_check,
)
from .wv_report_inputs import input_problems
from .wv_report_sections import head, split_sections
from .wv_report_tables import csv_text, parts_table, routing_table

if TYPE_CHECKING:
    from .wv_report_cells import Evidence
    from .wv_report_notes import Stamp
    from .wv_types import Doc

HERE = Path(__file__).resolve().parent
PARTS_NOTE = (
    "Sum of each token part over the scored runs, as the harness recorded it. "
    "The verdicts stay on total tokens."
)
SPLITS_FILE, RECORD_FILE, REPORT_FILE = "splits.md", "record.md", "report.md"
PART_ABOUT = {
    SPLITS_FILE: "verdict per task tag and corrections by type.",
    RECORD_FILE: (
        "method, PR babysitting routing, validity, discarded attempts, and the token breakdown."
    ),
}
HARNESS_ABOUT = "cost per accepted outcome by track, the A/A control, and the per-task table."
HARNESS_KEY = "harness "


def load_rows(path: Path) -> list[Doc]:
    return [
        json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]


def splits_problems(rows: list[Doc], splits: Doc, tasks: Doc) -> list[str]:
    """Check that `splits` fits the tasks and that every row has a tag.

    Returns:
        One line per problem, empty when the splits fit.
    """
    return wv_splits_check.validate(splits, tasks) + wv_splits.untagged(rows, splits)


class _Given(NamedTuple):
    """What the caller gave to build the report from, besides the evidence."""

    rows: list[Doc]
    cfg: Doc
    tasks: Doc
    notes: dict[str, str]
    splits: Doc | None


def _blocks(ev: Evidence, given: _Given) -> dict[str, list[str]]:
    """Build every section of the report as lines, in the order of the one-text report.

    The keys are `coverage`, `summary`, `verdict`, `splits` (with given.splits only), `method`,
    one `harness <name>` per harness, `routing`, `validity`, `discards`, `breakdown`
    (when the rows have token parts), and `limits`.

    Returns:
        The lines per section.
    """
    rows, cfg = given.rows, given.cfg
    stamp = wv_report_notes.stamp_of(cfg)
    pairs = wv_report_cells.pair_evidence(cfg, ev.tracks, sorted(given.tasks["tracks"]))
    note = {key: [given.notes.get(key, "").strip(), ""] for key in ("summary", "method", "limits")}
    blocks = {
        "coverage": ["## Coverage", "", *wv_report_notes.coverage_lines(ev.state, cfg, stamp), ""],
        "summary": note["summary"],
        "verdict": [
            *wv_report_sections.verdict_lines(ev),
            *wv_report_sections.pair_lines(ev, pairs),
        ],
    }
    if given.splits is not None:
        blocks["splits"] = split_sections(rows, given.splits, ev)
    blocks["method"] = note["method"]
    blocks |= {
        HARNESS_KEY + harness: wv_report_sections.harness_parts(ev, cfg, harness, arms)
        for harness, arms in sorted(ev.harnesses.items())
    }
    blocks["routing"] = [
        "## PR babysitting track: routing",
        "",
        routing_table(ev.scored, "babysit-pr"),
        "",
    ]
    blocks["validity"] = wv_report_sections.validity_parts(rows, ev.scored, ev.health, cfg, stamp)
    discards = wv_report_notes.discard_lines(ev.discards, cfg, stamp)
    blocks["discards"] = ["## Discarded attempts", "", *discards, ""]
    breakdown = parts_table(ev.scored)
    if breakdown:
        blocks["breakdown"] = ["## Token breakdown", "", PARTS_NOTE, "", breakdown, ""]
    blocks["limits"] = note["limits"]
    return blocks


def _text(lines: list[str]) -> str:
    return "\n".join(lines).rstrip() + "\n"


def _parts_list(files: list[str]) -> list[str]:
    """Link the other files of the report with relative links.

    Returns:
        The section "Parts" as Markdown lines.
    """
    about = [PART_ABOUT.get(name, HARNESS_ABOUT) for name in files]
    return ["## Parts", "", *[f"- [{n}]({n}): {a}" for n, a in zip(files, about, strict=True)], ""]


def render(
    rows: list[Doc], cfg: Doc, tasks: Doc, notes: dict[str, str], splits: Doc | None = None
) -> str:
    """Return the whole report as one text, in the order of the sections. It holds no status note.

    `tasks` is `tasks.json`. It names the registered tracks and the scored fixtures,
    so the report can state coverage and run the A/A control on every track. `cfg` may
    carry a stamp (`wv_report_notes.with_stamp`): the freeze commit and the date that
    every count line carries. With a frozen protocol and a run that is not complete,
    the report holds no verdict and no cost. Each verdict, each ratio, the A/A control,
    coverage, and the gate line come from `wv_report_cells.evidence`. The docstring of
    `wv_report_gate` lists what this module and the table module still add up.
    `render_parts` writes the same sections into the part files.

    Returns:
        The Markdown report, ending in one newline.
    """
    stamp = wv_report_notes.stamp_of(cfg)
    if wv_report_gate.withhold_verdict(rows, cfg, tasks):
        return wv_report_sections.withheld(rows, cfg, tasks, stamp)
    ev = wv_report_cells.evidence(rows, cfg, tasks, splits)
    blocks = _blocks(ev, _Given(rows, cfg, tasks, notes, splits))
    return _text([*head(cfg, stamp), *(line for lines in blocks.values() for line in lines)])


def _part_files(
    blocks: dict[str, list[str]], cfg: Doc, stamp: Stamp, notes: dict[str, str]
) -> dict[str, str]:
    """Group the sections into the files of the report.

    Returns:
        File name to text: `report.md`, then `splits.md` when there is a splits section,
        one file per harness, and `record.md`.
    """
    harness = {k[len(HARNESS_KEY) :]: v for k, v in blocks.items() if k.startswith(HARNESS_KEY)}
    others = [SPLITS_FILE] * ("splits" in blocks) + [f"{name}.md" for name in harness]
    status = notes.get("status", "").strip()
    main = [*head(cfg, stamp), *([status, ""] if status else [])]
    for key in ("coverage", "summary", "verdict"):
        main += blocks[key]
    main += [*_parts_list([*others, RECORD_FILE]), *blocks["limits"]]
    files = {REPORT_FILE: _text(main)}
    if "splits" in blocks:
        files |= {SPLITS_FILE: _text([*head(cfg, stamp, "splits"), *blocks["splits"]])}
    files |= {f"{n}.md": _text([*head(cfg, stamp, n), *lines]) for n, lines in harness.items()}
    kept = ("method", "routing", "validity", "discards", "breakdown")
    record = [line for key in kept if key in blocks for line in blocks[key]]
    files[RECORD_FILE] = _text([*head(cfg, stamp, "record"), *record])
    return files


def render_parts(
    rows: list[Doc], cfg: Doc, tasks: Doc, notes: dict[str, str], splits: Doc | None = None
) -> dict[str, str]:
    """Return the report as files: the same sections as `render`, grouped by topic.

    `notes` may hold a `status` text. It goes in `report.md` directly under the header
    line. A withheld report is the one file `report.md`.

    Returns:
        File name to Markdown text, `report.md` first.
    """
    stamp = wv_report_notes.stamp_of(cfg)
    if wv_report_gate.withhold_verdict(rows, cfg, tasks):
        return {REPORT_FILE: wv_report_sections.withheld(rows, cfg, tasks, stamp)}
    ev = wv_report_cells.evidence(rows, cfg, tasks, splits)
    return _part_files(_blocks(ev, _Given(rows, cfg, tasks, notes, splits)), cfg, stamp, notes)


def _drop_stale_parts(out: Path, cfg: Doc, files: dict[str, str]) -> None:
    """Remove the report files of an earlier run that this run did not write.

    The report owns `report.md`, `splits.md`, `record.md`, and one file per harness.
    Every other file in `out` stays.
    """
    owned = {REPORT_FILE, SPLITS_FILE, RECORD_FILE, *(f"{key}.md" for key in cfg["harnesses"])}
    for name in sorted(owned - files.keys()):
        (out / name).unlink(missing_ok=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--rows", type=Path, required=True)
    parser.add_argument("--protocol", type=Path, default=HERE / "protocol.json")
    parser.add_argument("--splits", type=Path, default=HERE / "splits.json")
    parser.add_argument("--tasks", type=Path, default=HERE / "tasks.json")
    parser.add_argument("--no-splits", action="store_true", help="for rows of unscored tasks")
    parser.add_argument("--notes", type=Path)
    parser.add_argument("--out", type=Path, required=True, help="folder for the report files")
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
    if args.out.is_file():
        print(f"--out must be a folder, got the file {args.out}", file=sys.stderr)
        return 2
    notes = {}
    if args.notes:
        notes = {p.stem: p.read_text(encoding="utf-8") for p in sorted(args.notes.glob("*.md"))}
    tasks = json.loads(args.tasks.read_text(encoding="utf-8"))
    used_splits = None if args.no_splits else args.splits
    found = input_problems("this report", rows, cfg, tasks, (args.tasks, used_splits))
    if found:
        print("\n".join(f"error: {line}" for line in found), file=sys.stderr)
        return 2
    splits = None
    if not args.no_splits:
        splits = json.loads(args.splits.read_text(encoding="utf-8"))
        problems = splits_problems(rows, splits, tasks)
        if problems:
            print("\n".join(["splits.json does not fit:", *problems]), file=sys.stderr)
            return 2
    files = render_parts(rows, wv_report_notes.with_stamp(cfg, stamp), tasks, notes, splits)
    args.out.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        (args.out / name).write_text(text, encoding="utf-8")
    _drop_stale_parts(args.out, cfg, files)
    if args.csv:
        args.csv.write_text(csv_text(rows), encoding="utf-8")
    print(f"wrote {len(files)} files to {args.out} from {len(rows)} rows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
