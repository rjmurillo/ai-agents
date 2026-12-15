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
import datetime as dt
import json
import re
import sys
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from . import wv_report_gate, wv_report_notes, wv_score, wv_splits
from .wv_report_notes import Stamp
from .wv_report_tables import (
    NOT_MEASURED,
    csv_text,
    num,
    parts_table,
    routing_table,
    table,
    task_table,
    validity_table,
)

if TYPE_CHECKING:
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
    if base is None:
        return "n/a"
    arm_cost, base_cost = cost.dollars_per_accepted(), base.dollars_per_accepted()
    if arm_cost is None or not base_cost:
        return "n/a"
    return f"{arm_cost / base_cost:.3f}"


def track_table(
    costs: dict[wv_score.Key, wv_score.TrackCost],
    harness: str,
    arms: list[str],
    base: str,
    band: wv_score.Band,
) -> str:
    """One row per track and arm: counts, cost per accepted outcome, verdict.

    Returns:
        The Markdown table.
    """
    body: list[list[str]] = []
    tracks = sorted({key[2] for key in costs if key[0] == harness})
    for track in tracks:
        for arm in arms:
            if (harness, arm, track) not in costs:
                continue
            cost = costs[harness, arm, track]
            verdict, ratio = "baseline", "1.000"
            if arm != base and (harness, base, track) in costs:
                reading = wv_score.read_pair(cost, costs[harness, base, track], band)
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
                    dollar_cell(cost),
                    dollar_ratio(cost, costs.get((harness, base, track))),
                    f"{cost.skill_started} of {cost.runs}",
                    str(cost.rework_items),
                    num(cost.seconds),
                    str(cost.missing_usage),
                ]
            )
    header = [
        "Track", "Arm", "Runs", "Accepted", "Tokens / accepted = tokens per accepted outcome",
        "Ratio to base", "Reading", "CLI dollars per accepted outcome", "Dollar ratio to base",
        "Runs with a skill start",
        "Rework items", "Seconds", "Runs with no usage record",
    ]  # fmt: skip
    return table(header, body)


def _verdict_cell(arm: str, reading: wv_score.Reading | None) -> str:
    if reading is None:
        return "not run"
    ratio = f"ratio {reading.ratio:.3f}" if reading.ratio is not None else "no quotient"
    return f"{arm} {reading.verdict} ({ratio}){' ' + reading.note if reading.note else ''}"


def verdict_table(
    costs: dict[wv_score.Key, wv_score.TrackCost],
    harnesses: dict[str, list[str]],
    arm: str,
    base: str,
    band: wv_score.Band,
) -> str:
    """One row per track: the verdict of `arm` against base on each harness.

    Returns:
        The Markdown table.
    """
    names = sorted(h for h, arms in harnesses.items() if arm in arms)
    readings = {h: wv_score.read_tracks(costs, h, arm, base, band) for h in names}
    tracks = sorted({t for per in readings.values() for t in per})
    body = [
        [track, *[_verdict_cell(arm, readings[h].get(track)) for h in names]] for track in tracks
    ]
    return table(["Track", *names], body)


def _aa_reading(track: str, control: Doc) -> list[str]:
    """Give the ratio and the state of one registered track in the A/A table.

    Returns:
        Two cells: the ratio, and `inside`, `outside`, `not run`, or the reading note
        of a `no reading` track, which names the reason and the floor.
    """
    readings = control["readings"]
    if track not in readings:
        return ["n/a", "not run"]
    ratio = readings[track].ratio
    state = "inside"
    if track in control["outside"]:
        state = "outside"
    elif track in control["no_reading"]:
        state = readings[track].note or "no reading"
    return [f"{ratio:.3f}" if ratio is not None else "no quotient", state]


def aa_table(
    costs: dict[wv_score.Key, wv_score.TrackCost],
    harness: str,
    pair: tuple[str, str],
    band: wv_score.Band,
    tracks: list[str],
) -> tuple[str, Doc]:
    """The A/A control: the verdict rule applied to the second base arm, per registered track.

    `pair` is the (aa, base) arm names. A registered track with no reading shows `not run`.

    Returns:
        The Markdown table, and the result of `wv_score.aa_control`.
    """
    control = wv_score.aa_control(costs, harness, pair, band, tracks)
    body = [
        [
            track,
            *[
                cpao_cell(costs[harness, arm, track])
                if (harness, arm, track) in costs
                else "not run"
                for arm in (pair[1], pair[0])
            ],
            *_aa_reading(track, control),
        ]
        for track in sorted(set(tracks))
    ]
    header = ["Track", "base", "A/A", "A/A over base", f"Reading (band {band.lo}, {band.hi})"]
    return table(header, body), control


def _relabel(text: str, label: str) -> str:
    return text.replace("| Track |", f"| {label} |", 1)


def split_sections(rows: list[Doc], cfg: Doc, splits: Doc, tasks: Doc) -> list[str]:
    """Build the two registered splits: verdict per task tag, and corrections by type.

    `tasks` is `tasks.json`. The gate line comes whole from
    `wv_report_gate.release_gate_line`; this function passes it no input but the four above.

    Returns:
        The Markdown lines of both sections.
    """
    band = wv_score.band_of(cfg)
    harnesses = wv_report_gate.harness_arms(cfg)
    costs = wv_splits.tag_costs(rows, splits)
    label = "Task tag"
    parts = ["## Verdict per task tag", "", *wv_splits.tag_intro(splits), ""]
    for arm in ("toolkit", "lean"):
        if any(arm in arms for arms in harnesses.values()):
            text = _relabel(verdict_table(costs, harnesses, arm, "base", band), label)
            parts += [f"### {arm} against base, by task tag", "", text, ""]
    parts += [wv_report_gate.release_gate_line(rows, cfg, tasks, splits), ""]
    for harness, arms in sorted(harnesses.items()):
        aa_text, control = aa_table(costs, harness, ("aa", "base"), band, list(wv_splits.TAGS))
        state = wv_report_notes.aa_heading(control)
        parts += [
            f"### {harness}: cost per accepted outcome, by task tag",
            "",
            _relabel(track_table(costs, harness, arms, "base", band), label),
            "",
            *_dollar_block(costs, harness, band),
            f"### {harness}: A/A by task tag (not the registered control): {state}",
            "",
            wv_splits.TAG_AA_NOTE,
            "",
            _relabel(aa_text, label),
            "",
        ]
    body = wv_splits.correction_rows(rows, splits)
    parts += ["## Corrections by type, per arm", "", *wv_splits.CORRECTION_INTRO, ""]
    return [*parts, table(wv_splits.CORRECTION_HEADER, body), ""]


def _dollar_block(
    costs: dict[wv_score.Key, wv_score.TrackCost], harness: str, band: wv_score.Band
) -> list[str]:
    """Return the lines on cells where dollars read differently from tokens, with a blank line.

    Returns:
        The lines, empty when no cell differs.
    """
    lines = wv_report_notes.dollar_lines(costs, harness, band)
    return [*lines, ""] if lines else []


class Context(NamedTuple):
    """What the per-harness sections of the report read."""

    rows: list[Doc]
    cfg: Doc
    costs: dict[wv_score.Key, wv_score.TrackCost]
    tracks: list[str]
    band: wv_score.Band


def _harness_parts(ctx: Context, harness: str, arms: list[str]) -> list[str]:
    """Build the section of one harness: cost per track, A/A control, per-task table.

    Returns:
        The Markdown lines.
    """
    model = ctx.cfg["harnesses"][harness]["model"]
    aa_text, control = aa_table(ctx.costs, harness, ("aa", "base"), ctx.band, ctx.tracks)
    return [
        f"## {harness}: model `{model}`", "",
        "### Cost per accepted outcome, by track", "",
        track_table(ctx.costs, harness, arms, "base", ctx.band), "",
        *_dollar_block(ctx.costs, harness, ctx.band),
        f"### A/A control: {wv_report_notes.aa_heading(control)}", "",
        aa_text, "",
        "### Per-task table", "",
        task_table(ctx.rows, harness, arms), "",
    ]  # fmt: skip


def _validity_parts(rows: list[Doc], cfg: Doc, stamp: Stamp) -> list[str]:
    """Build the validity section: the table, then the run-health counts.

    Returns:
        The Markdown lines.
    """
    where = wv_report_notes.anchor(cfg, stamp)
    health = wv_report_gate.run_health(rows, cfg)
    return [
        "## Validity", "",
        f"Counts of attempts and scored runs per harness and arm. {where}", "",
        validity_table(rows), "",
        *wv_report_notes.health_lines(health, cfg, stamp), "",
    ]  # fmt: skip


def _withheld(rows: list[Doc], cfg: Doc, tasks: Doc, stamp: Stamp) -> str:
    """Build the report of a frozen protocol and an incomplete run: no verdict, no cost.

    Returns:
        The Markdown report: header, validity, coverage, and one line that says why.
    """
    state = wv_report_gate.run_state(rows, cfg, tasks)
    parts = [f"# {cfg['title']}", "", *wv_report_notes.header_lines(cfg, stamp), ""]
    parts += _validity_parts(rows, cfg, stamp)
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
    the report holds no verdict and no cost.

    Returns:
        The Markdown report, ending in one newline.
    """
    stamp = wv_report_notes.stamp_of(cfg)
    if wv_report_gate.withhold_verdict(rows, cfg, tasks):
        return _withheld(rows, cfg, tasks, stamp)
    band = wv_score.band_of(cfg)
    harnesses = wv_report_gate.harness_arms(cfg)
    ctx = Context(rows, cfg, wv_score.track_costs(rows), sorted(tasks["tracks"]), band)
    state = wv_report_gate.run_state(rows, cfg, tasks)
    parts = [f"# {cfg['title']}", "", *wv_report_notes.header_lines(cfg, stamp), ""]
    parts += ["## Coverage", "", *wv_report_notes.coverage_lines(state, cfg, stamp), ""]
    parts += [notes.get("summary", "").strip(), ""]
    parts += ["## Verdict per workflow track", ""]
    for arm in ("toolkit", "lean"):
        if any(arm in arms for arms in harnesses.values()):
            table_text = verdict_table(ctx.costs, harnesses, arm, "base", band)
            parts += [f"### {arm} against base", "", table_text, ""]
    if splits is not None:
        parts += split_sections(rows, cfg, splits, tasks)
    parts += [notes.get("method", "").strip(), ""]
    for harness, arms in sorted(harnesses.items()):
        parts += _harness_parts(ctx, harness, arms)
    parts += ["## PR babysitting track: routing", "", routing_table(rows, "babysit-pr"), ""]
    parts += _validity_parts(rows, cfg, stamp)
    parts += ["## Discarded attempts", "", *wv_report_notes.discard_lines(rows, cfg, stamp), ""]
    breakdown = parts_table(rows)
    if breakdown:
        parts += ["## Token breakdown", "", PARTS_NOTE, "", breakdown, ""]
    parts += [notes.get("limits", "").strip(), ""]
    return "\n".join(parts).rstrip() + "\n"


def make_stamp(cfg: Doc, freeze_commit: str | None, date: str | None) -> Stamp:
    """Check the two stamp arguments and build the stamp.

    A frozen protocol needs both. A draft protocol takes today's UTC date when
    `date` is missing.

    Returns:
        The stamp.

    Raises:
        ValueError: When a frozen protocol lacks an argument, or an argument is malformed.
    """
    if wv_report_gate.is_frozen(cfg) and not (freeze_commit and date):
        msg = "a frozen protocol needs --freeze-commit and --date"
        raise ValueError(msg)
    if freeze_commit and not re.fullmatch(r"[0-9a-f]{7,40}", freeze_commit):
        msg = f"--freeze-commit must be 7 to 40 lowercase hex digits, got {freeze_commit!r}"
        raise ValueError(msg)
    if date and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        msg = f"--date must be YYYY-MM-DD, got {date!r}"
        raise ValueError(msg)
    if date:
        dt.date.fromisoformat(date)
    return Stamp(freeze_commit, date or wv_report_notes.today_stamp().date)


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
        stamp = make_stamp(cfg, args.freeze_commit, args.date)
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
        problems = wv_splits.validate(splits, tasks) + wv_splits.untagged(rows, splits)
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
