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
        --out <report.md> --csv <per-task-results.csv>
"""

from __future__ import annotations

import argparse
import csv
import io
import itertools
import json
import operator
import statistics
import sys
from collections import Counter
from pathlib import Path
from typing import TYPE_CHECKING

from . import wv_score, wv_splits

if TYPE_CHECKING:
    from collections.abc import Callable

    from .wv_types import Doc

HERE = Path(__file__).resolve().parent

CSV_FIELDS = (
    "harness", "track", "fixture", "rep", "arm", "attempt", "run_id", "requested_model", "served_models",
    "void", "timed_out", "skill_started", "skills", "references", "accepted", "rework_items",
    "failed_checks", "failed_rubric_items", "tokens", "provider_tokens", "threads", "cost_usd",
    "elapsed_s", "turns",
    "human_correction_minutes",
)  # fmt: skip
NOT_MEASURED = "NOT MEASURED"


def load_rows(path: Path) -> list[Doc]:
    return [
        json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]


def num(value: float | None, digits: int = 0) -> str:
    if value is None:
        return "n/a"
    return f"{value:,.{digits}f}"


def table(header: list[str], body: list[list[str]]) -> str:
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    lines += ["| " + " | ".join(row) + " |" for row in body]
    return "\n".join(lines)


def _group(
    rows: list[Doc], key: Callable[[Doc], tuple[str, ...]]
) -> dict[tuple[str, ...], list[Doc]]:
    """Group rows by a sortable key.

    Returns:
        Key to rows, keys in sorted order, rows in input order.
    """
    return {k: list(g) for k, g in itertools.groupby(sorted(rows, key=key), key=key)}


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


def aa_table(
    costs: dict[wv_score.Key, wv_score.TrackCost],
    harness: str,
    aa: str,
    base: str,
    band: wv_score.Band,
) -> tuple[str, bool]:
    """The A/A control: the verdict rule applied to the second base arm.

    Returns:
        The Markdown table, and whether every track stays inside the band.
    """
    control = wv_score.aa_control(costs, harness, aa, base, band)
    body = []
    for track, reading in sorted(control["readings"].items()):
        a, b = costs[harness, aa, track], costs[harness, base, track]
        ratio = f"{reading.ratio:.3f}" if reading.ratio is not None else "no quotient"
        inside = "inside" if reading.verdict == wv_score.TIES else "OUTSIDE"
        body.append([track, cpao_cell(b), cpao_cell(a), ratio, inside])
    return table(
        ["Track", "base", "A/A", "A/A over base", f"Band ({band.lo}, {band.hi})"], body
    ), bool(control["holds"])


def _skill_label(runs: list[Doc]) -> str:
    counts = Counter(tuple(r.get("started_skills") or ["none"]) for r in runs)
    return "; ".join(f"{'+'.join(names)} x{count}" for names, count in counts.most_common())


def task_table(rows: list[Doc], harness: str, arms: list[str]) -> str:
    """One row per task: each arm's result over its repetitions.

    Returns:
        The Markdown table.
    """
    wanted = [r for r in wv_score.scored_runs(rows) if r["harness"] == harness and r["arm"] in arms]
    slots = _group(wanted, operator.itemgetter("track", "fixture"))
    body = []
    for (track, fixture), slot_runs in slots.items():
        for arm in arms:
            runs = [r for r in slot_runs if r["arm"] == arm]
            if not runs:
                continue
            tokens = [r["tokens"] for r in runs if r.get("tokens") is not None]
            seconds = [float(r["elapsed_s"]) for r in runs if r.get("elapsed_s") is not None]
            body.append(
                [
                    track,
                    fixture,
                    arm,
                    _skill_label(runs),
                    f"{sum(1 for r in runs if r['accepted'])} of {len(runs)}",
                    num(statistics.median(tokens)) if tokens else "n/a",
                    num(statistics.median(seconds)) if seconds else "n/a",
                    str(sum(int(r["rework_items"]) for r in runs)),
                    NOT_MEASURED,
                ]
            )
    header = [
        "Track", "Task (fixture)", "Arm", "Skill started (runs)", "Accepted", "Median tokens",
        "Median seconds", "Rework items (proxy)", "Human correction minutes",
    ]  # fmt: skip
    return table(header, body)


def routing_table(rows: list[Doc], track: str) -> str:
    """For one track: which skills started and which references loaded, per arm.

    Returns:
        The Markdown table.
    """
    in_track = [r for r in wv_score.scored_runs(rows) if r["track"] == track]
    groups = _group(in_track, operator.itemgetter("harness", "arm"))
    body = []
    for (harness, arm), runs in groups.items():
        skills = Counter(s for r in runs for s in r.get("started_skills") or [])
        refs = Counter(ref for r in runs for ref in r.get("references") or [])
        refused = sum(1 for r in runs for c in r.get("skill_calls") or [] if not c["ok"])
        body.append(
            [
                harness,
                arm,
                str(len(runs)),
                str(sum(1 for r in runs if r.get("started_skills"))),
                ", ".join(f"{k} x{v}" for k, v in skills.most_common()) or "none",
                ", ".join(f"{k} x{v}" for k, v in refs.most_common(6)) or "none",
                str(refused),
                str(sum(1 for r in runs if r["accepted"])),
            ]
        )
    header = [
        "Harness",
        "Arm",
        "Runs",
        "Runs with a skill start",
        "Skills started",
        "References loaded",
        "Refused Skill calls",
        "Accepted",
    ]
    return table(header, body)


def validity_table(rows: list[Doc]) -> str:
    """Per harness and arm: attempts, void attempts, timeouts, models, judge faults.

    Returns:
        The Markdown table.
    """
    body = []
    for (harness, arm), attempts in _group(rows, operator.itemgetter("harness", "arm")).items():
        scored = list(wv_score.scored_runs(attempts))
        models = sorted({m for r in scored for m in r.get("served_models") or []})
        body.append(
            [
                harness,
                arm,
                str(len(attempts)),
                str(sum(1 for r in attempts if r.get("void"))),
                str(len(scored)),
                str(sum(1 for r in scored if r.get("void"))),
                str(sum(1 for r in scored if r.get("timed_out"))),
                str(sum(1 for r in scored if r.get("isolation_hit"))),
                ", ".join(models) or "none recorded",
                str(
                    sum(
                        1
                        for r in scored
                        if r.get("judge_fault") and r["judge_fault"] != "no deliverable"
                    )
                ),
                str(sum(int(r.get("unsupported_calls") or 0) for r in scored)),
                provider_cell(scored),
                str(sum(1 for r in scored if int(r.get("threads") or 1) > 1)),
            ]
        )
    header = [
        "Harness", "Arm", "Attempts", "Void attempts", "Scored runs", "Scored runs still void", "Timeouts",
        "Isolation hits", "Served models in scored runs", "Judge faults", "Unsupported stub calls",
        "Token count equals the provider log", "Runs with subagent threads",
    ]  # fmt: skip
    return table(header, body)


def provider_cell(scored: list[Doc]) -> str:
    """Count the scored runs whose token count equals the provider log's count.

    Returns:
        `N of M` over the runs that have a provider count, or a no-count note.
    """
    known = [r for r in scored if r.get("provider_tokens") is not None]
    if not known:
        return "no provider count"
    same = sum(1 for r in known if r.get("tokens") == r["provider_tokens"])
    return f"{same} of {len(known)}"


def csv_text(rows: list[Doc]) -> str:
    """One CSV line per attempt, void attempts included.

    Returns:
        The CSV text with a header line.
    """
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=CSV_FIELDS, lineterminator="\n")
    writer.writeheader()
    for row in sorted(
        rows,
        key=operator.itemgetter("harness", "track", "fixture", "rep", "arm", "attempt"),
    ):
        writer.writerow(
            {
                **{name: row.get(name) for name in CSV_FIELDS},
                "served_models": " ".join(row.get("served_models") or []),
                "void": row.get("void") or "",
                "skill_started": "yes" if row.get("started_skills") else "no",
                "skills": " ".join(row.get("started_skills") or []),
                "references": " ".join(row.get("references") or []),
                "failed_checks": " ".join(k for k, ok in row["checks"].items() if not ok),
                "failed_rubric_items": " ".join(
                    k for k, ok in (row.get("judge") or {}).items() if not ok
                ),
                "human_correction_minutes": NOT_MEASURED,
            }
        )
    return out.getvalue()


def _relabel(text: str, label: str) -> str:
    return text.replace("| Track |", f"| {label} |", 1)


def split_sections(rows: list[Doc], cfg: Doc, splits: Doc) -> list[str]:
    """Build the two registered splits: verdict per task tag, and corrections by type.

    Returns:
        The Markdown lines of both sections.
    """
    band = wv_score.Band(float(cfg["band"]["lo"]), float(cfg["band"]["hi"]))
    harnesses = {name: list(h["arms"]) for name, h in cfg["harnesses"].items()}
    costs = wv_splits.tag_costs(rows, splits)
    label = "Task tag"
    parts = ["## Verdict per task tag", "", *wv_splits.tag_intro(splits), ""]
    for arm in ("toolkit", "lean"):
        if any(arm in arms for arms in harnesses.values()):
            text = _relabel(verdict_table(costs, harnesses, arm, "base", band), label)
            parts += [f"### {arm} against base, by task tag", "", text, ""]
    readings = {h: wv_score.read_tracks(costs, h, "toolkit", "base", band) for h in harnesses}
    tracks = wv_score.track_costs(rows)
    holds = all(wv_score.aa_control(tracks, h, "aa", "base", band)["holds"] for h in harnesses)
    parts += [wv_splits.release_gate(readings, "toolkit", control_holds=holds), ""]
    for harness, arms in sorted(harnesses.items()):
        aa_text, inside = aa_table(costs, harness, "aa", "base", band)
        state = "inside the band on every tag" if inside else "OUTSIDE the band"
        parts += [
            f"### {harness}: cost per accepted outcome, by task tag",
            "",
            _relabel(track_table(costs, harness, arms, "base", band), label),
            "",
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


def render(rows: list[Doc], cfg: Doc, notes: dict[str, str], splits: Doc | None = None) -> str:
    """Return the full report text. With `splits`, it holds the two registered splits too.

    Returns:
        The Markdown report, ending in one newline.
    """
    band = wv_score.Band(float(cfg["band"]["lo"]), float(cfg["band"]["hi"]))
    harnesses = {name: list(h["arms"]) for name, h in cfg["harnesses"].items()}
    costs = wv_score.track_costs(rows)
    parts = [f"# {cfg['title']}", "", notes.get("summary", "").strip(), ""]
    parts += ["## Verdict per workflow track", ""]
    for arm in ("toolkit", "lean"):
        if any(arm in arms for arms in harnesses.values()):
            parts += [
                f"### {arm} against base",
                "",
                verdict_table(costs, harnesses, arm, "base", band),
                "",
            ]
    if splits is not None:
        parts += split_sections(rows, cfg, splits)
    parts += [notes.get("method", "").strip(), ""]
    for harness, arms in sorted(harnesses.items()):
        model = cfg["harnesses"][harness]["model"]
        aa_text, holds = aa_table(costs, harness, "aa", "base", band)
        parts += [
            f"## {harness}: model `{model}`", "",
            "### Cost per accepted outcome, by track", "",
            track_table(costs, harness, arms, "base", band), "",
            f"### A/A control: {'inside the band on every track' if holds else 'OUTSIDE the band'}", "",
            aa_text, "",
            "### Per-task table", "",
            task_table(rows, harness, arms), "",
        ]  # fmt: skip
    parts += ["## PR babysitting track: routing", "", routing_table(rows, "babysit-pr"), ""]
    parts += ["## Validity", "", validity_table(rows), "", notes.get("limits", "").strip(), ""]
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
    args = parser.parse_args(argv)
    rows = load_rows(args.rows)
    cfg = json.loads(args.protocol.read_text(encoding="utf-8"))
    notes = {}
    if args.notes:
        notes = {p.stem: p.read_text(encoding="utf-8") for p in sorted(args.notes.glob("*.md"))}
    splits = None
    if not args.no_splits:
        splits = json.loads(args.splits.read_text(encoding="utf-8"))
        tasks = json.loads(args.tasks.read_text(encoding="utf-8"))
        problems = wv_splits.validate(splits, tasks) + wv_splits.untagged(rows, splits)
        if problems:
            print("\n".join(["splits.json does not fit:", *problems]), file=sys.stderr)
            return 2
    args.out.write_text(render(rows, cfg, notes, splits), encoding="utf-8")
    if args.csv:
        args.csv.write_text(csv_text(rows), encoding="utf-8")
    print(f"wrote {args.out} from {len(rows)} rows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
