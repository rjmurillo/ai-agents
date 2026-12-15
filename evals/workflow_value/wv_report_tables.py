"""Table builders for the paired report.

Each builder takes scored rows and returns Markdown (or CSV) text. `wv_report`
calls them to assemble the report.
"""

from __future__ import annotations

import csv
import io
import itertools
import operator
import statistics
from collections import Counter
from typing import TYPE_CHECKING

from . import wv_judge

if TYPE_CHECKING:
    from collections.abc import Callable

    from .wv_types import Doc


CSV_FIELDS = (
    "harness", "track", "fixture", "rep", "arm", "attempt", "run_id", "requested_model", "served_models",
    "void", "timed_out", "skill_started", "skills", "references", "accepted", "rework_items",
    "failed_checks", "failed_rubric_items", "tokens", "provider_tokens", "threads", "cost_usd",
    "elapsed_s", "turns",
    "human_correction_minutes",
)  # fmt: skip
NOT_MEASURED = "NOT MEASURED"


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


def _skill_label(runs: list[Doc]) -> str:
    counts = Counter(tuple(r.get("started_skills") or ["none"]) for r in runs)
    return "; ".join(f"{'+'.join(names)} x{count}" for names, count in counts.most_common())


def task_table(scored: list[Doc], harness: str, arms: list[str]) -> str:
    """One row per task: each arm's result over its repetitions. `scored` holds the scored runs.

    Returns:
        The Markdown table.
    """
    wanted = [r for r in scored if r["harness"] == harness and r["arm"] in arms]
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


def routing_table(scored: list[Doc], track: str) -> str:
    """For one track: which skills started and which references loaded, per arm.

    `scored` holds the scored runs.

    Returns:
        The Markdown table.
    """
    in_track = [r for r in scored if r["track"] == track]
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


def validity_table(rows: list[Doc], scored_all: list[Doc]) -> str:
    """Per harness and arm: attempts, void attempts, timeouts, models, judge faults.

    `rows` holds every attempt. `scored_all` holds the scored runs.

    Returns:
        The Markdown table.
    """
    body = []
    for (harness, arm), attempts in _group(rows, operator.itemgetter("harness", "arm")).items():
        scored = [r for r in scored_all if (r["harness"], r["arm"]) == (harness, arm)]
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
                        if r.get("judge_fault") and r["judge_fault"] != wv_judge.NO_DELIVERABLE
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


def parts_table(scored_all: list[Doc]) -> str:
    """Per harness and arm: the sum of each recorded token part over the scored runs.

    The parts let a reader price them. The verdict stays on total tokens.

    Returns:
        The Markdown table, or an empty string when no scored run holds token parts.
    """
    scored = [r for r in scored_all if r.get("token_parts")]
    names = sorted({name for r in scored for name in r["token_parts"]})
    if not names:
        return ""
    body = []
    for (harness, arm), runs in _group(scored, operator.itemgetter("harness", "arm")).items():
        sums = [sum(int(r["token_parts"].get(name) or 0) for r in runs) for name in names]
        body.append([harness, arm, str(len(runs)), *[num(total) for total in sums]])
    return table(["Harness", "Arm", "Scored runs with parts", *names], body)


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
