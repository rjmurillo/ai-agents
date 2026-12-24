"""Decide which one-shot cases count, and report the rates (issue #8331). No I/O."""

from __future__ import annotations

import hashlib
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

import _oneshot_cases_core as core

READY = "ready"
#: The model whose cold failure admits a case. A new best model needs a new run.
ADMITTING_MODEL = "claude-fable-5-2"
SPLITS = ("heldout", "derive")
UNLABELED = "unlabeled"
Row = Mapping[str, Any]


def rank(row: Row) -> str:
    """A fixed order that no result can move: the hash of the case id."""
    return hashlib.sha256(str(row["id"]).encode()).hexdigest()


def select_cases(
    corpus: Sequence[Row], split: str | None, per_pr: int, ids: Iterable[str] | None = None
) -> list[dict[str, Any]]:
    """Ready cases in rank order, at most ``per_pr`` from one pull request."""
    wanted = None if ids is None else set(ids)
    taken: Counter[int] = Counter()
    picked = []
    for row in sorted(corpus, key=rank):
        if row["status"] != READY or (split and row["split"] != split):
            continue
        if wanted is not None:
            if row["id"] in wanted:
                picked.append(dict(row))
            continue
        if taken[row["pr"]] < per_pr:
            taken[row["pr"]] += 1
            picked.append(dict(row))
    return picked


def first_attempts(rows: Iterable[Row], graders: Mapping[str, str]) -> dict[str, Row]:
    """The graded first attempt per case. A run on another grader does not count."""
    out: dict[str, Row] = {}
    for row in rows:
        if row["attempt"] != 1 or graders.get(row["id"]) != row["grader"]:
            continue
        kept = out.get(row["id"])
        if kept is None or kept["verdict"] == core.NO_RESULT:
            out[row["id"]] = row
    return out


def by_class(first: Mapping[str, Row], class_of: Mapping[str, str]) -> dict[str, Any]:
    groups: dict[str, list[str]] = defaultdict(list)
    for case_id, row in first.items():
        groups[class_of[case_id]].append(row["verdict"])
    return {name: core.rate_row(groups[name]) for name in sorted(groups)}


def run_cost(rows: Sequence[Row]) -> dict[str, Any]:
    """Totals and per-case means. ``unmeasured`` counts runs that reported no cost."""

    def total(key: str) -> float:
        return round(sum(float(row.get(key) or 0) for row in rows), 2)

    count = len(rows)
    out: dict[str, Any] = {
        "runs": count,
        "unmeasured": sum(row.get("cost_usd") is None for row in rows),
    }
    for key in ("cost_usd", "input_tokens", "output_tokens", "wall_seconds", "grade_seconds"):
        out[key] = total(key)
        out[f"{key}_per_run"] = round(total(key) / count, 2) if count else None
    return out


def model_summary(
    rows: Sequence[Row], corpus: Mapping[str, Row], class_of: Mapping[str, str]
) -> dict[str, Any]:
    first = first_attempts(rows, {case_id: row["grader"] for case_id, row in corpus.items()})
    splits = {
        split: core.rate_row(r["verdict"] for i, r in first.items() if corpus[i]["split"] == split)
        for split in SPLITS
    }
    return {
        "by_split": {**splits, "all": core.rate_row(r["verdict"] for r in first.values())},
        "by_class": by_class(first, class_of),
        "cost": run_cost(rows),
    }


def second_attempts(rows: Iterable[Row], admitted: set[str]) -> dict[str, Any]:
    """What pass counts alone buy a model on the cases that count."""
    later = [r for r in rows if r["attempt"] == 2 and r["id"] in admitted]
    return {**core.rate_row(row["verdict"] for row in later), "attempt": 2}


def summarize(
    corpus: Sequence[Row],
    runs: Mapping[str, Sequence[Row]],
    reviewer: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    """The full report: funnel, verdicts per model, the cases that count, and the discards."""
    ready = {row["id"]: row for row in corpus if row["status"] == READY}
    class_of = {i: row.get("defect_class") or UNLABELED for i, row in ready.items()}
    per_model: dict[str, list[Row]] = defaultdict(list)
    for rows in runs.values():
        for row in rows:
            if row["id"] in ready:
                per_model[row["model"]].append(row)
    graders = {case_id: row["grader"] for case_id, row in ready.items()}
    first = first_attempts(per_model.get(ADMITTING_MODEL, []), graders)
    admitted = sorted(i for i, row in first.items() if row["verdict"] == core.SAME_DEFECT)
    dropped: dict[str, list[str]] = defaultdict(list)
    for case_id, row in sorted(first.items()):
        if row["verdict"] != core.SAME_DEFECT:
            dropped[row["verdict"]].append(case_id)
    chosen = set(admitted)
    return {
        "admitting_model": ADMITTING_MODEL,
        "candidates": len(corpus),
        "screens": dict(sorted(Counter(row["status"] for row in corpus).items())),
        "ready_not_run": len(ready) - len(first),
        "admitted_count": len(admitted),
        "admitted_by_split": dict(Counter(ready[i]["split"] for i in admitted)),
        "admitted_by_class": dict(sorted(Counter(class_of[i] for i in admitted).items())),
        "admitted_pull_requests": len({ready[i]["pr"] for i in admitted}),
        "discarded_by_model_run": {name: len(ids) for name, ids in sorted(dropped.items())},
        "models": {
            name: {
                **model_summary(rows, ready, class_of),
                "on_admitted": core.rate_row(
                    r["verdict"] for i, r in first_attempts(rows, graders).items() if i in chosen
                ),
                "second_attempt": second_attempts(rows, chosen),
            }
            for name, rows in sorted(per_model.items())
        },
        "reviewer_catch_rate": dict(reviewer),
        "admitted": admitted,
        "discarded": dict(sorted(dropped.items())),
    }


def percent(row: Mapping[str, Any] | None) -> str:
    if not row or not row["n"]:
        return "no data"
    low, high = row["ci95"]
    share = 100 * row["hits"] / row["n"]
    return f"{row['hits']}/{row['n']} ({share:.0f}%, CI {100 * low:.0f}% to {100 * high:.0f}%)"


def render_tables(summary: Mapping[str, Any]) -> str:
    """Markdown for the README and the pull request."""
    lines = []
    reviewer = summary["reviewer_catch_rate"]
    model = summary["models"].get(summary["admitting_model"])
    if model:
        lines += ["| Defect class | One-shot | Repeats the reviewed defect | Reviewer catch rate |"]
        lines += ["|---|---:|---:|---:|"]
        rows = [(name, row, reviewer.get(name)) for name, row in model["by_class"].items()]
        for split in (*SPLITS, "all"):
            rows.append((f"**{split}**", model["by_split"][split], reviewer.get("all")))
        for name, row, seen in rows:
            cells = (name, percent(row["one_shot"]), percent(row["same_defect"]), percent(seen))
            lines.append(f"| {' | '.join(cells)} |")
    lines += ["", "| Dropped before any model ran | Candidates |", "|---|---:|"]
    lines += [f"| {k} | {n} |" for k, n in summary["screens"].items() if k != READY]
    return "\n".join(lines)
