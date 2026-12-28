"""Decide which failure cases count, and sum what the runs show (issue #8336).

A case counts when the admitting model failed it on the first graded attempt and an
audit found its answer sound. A case that the model solved is retired, and the report
says how many were. The headline comes from the held-out split alone.
"""

from __future__ import annotations

from collections import Counter
from typing import TYPE_CHECKING, Any

from scripts.ci_diagnosis import grade
from scripts.ci_diagnosis.corpus import DERIVE, HELDOUT, READY, split_of

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

    from scripts.ci_diagnosis.corpus import Record

#: The default worker of the factory when the corpus was registered.
ADMITTING_MODEL = "claude-opus-5-6"
#: The number of counted cases that issue #8336 asks for.
TARGET_CASES = 25

COUNTED, RETIRED, AMBIGUOUS = "counted", "retired", "ambiguous"
UNAUDITED, OPEN = "unaudited", "open"
STANDINGS = (COUNTED, RETIRED, AMBIGUOUS, UNAUDITED, OPEN)
SOUND = "sound"


def current_runs(
    cases: Mapping[str, Record], digests: Mapping[str, str], runs: Iterable[Record]
) -> list[Record]:
    """Return the graded runs of the frozen cases. A run on an older grader is left out."""
    return [
        run
        for run in runs
        if run["id"] in cases
        and run["grader"] == digests[run["id"]]
        and run["verdict"] != grade.NO_RESULT
    ]


def admissions(runs: Iterable[Record]) -> dict[str, Record]:
    """Return the first graded attempt of the admitting model on each case."""
    first: dict[str, Record] = {}
    for run in sorted(runs, key=lambda row: row["attempt"]):
        if run["model"] == ADMITTING_MODEL:
            first.setdefault(run["id"], run)
    return first


def standing(case: Record, admission: Record | None) -> str:
    """Say where a case stands. An audit that found no single answer outranks a miss."""
    audit = case.get("audit") or {}
    if audit.get("finding") == AMBIGUOUS:
        return AMBIGUOUS
    if admission is None:
        return OPEN
    if admission["verdict"] == grade.CORRECT:
        return RETIRED
    return COUNTED if audit.get("finding") == SOUND else UNAUDITED


def rate(rows: list[Record]) -> dict[str, Any]:
    """Return the passes, the attempts, and what they cost."""
    passed = sum(row["verdict"] == grade.CORRECT for row in rows)
    return {
        "passed": passed,
        "attempts": len(rows),
        "pass_rate": round(passed / len(rows), 3) if rows else None,
        "cost_usd": round(sum(float(row.get("cost_usd") or 0) for row in rows), 2),
        "verdicts": dict(sorted(Counter(row["verdict"] for row in rows).items())),
    }


def attempts_of(runs: Iterable[Record], ids: set[str]) -> dict[str, Any]:
    """Return the rate of each model and attempt on a set of cases."""
    groups: dict[str, list[Record]] = {}
    for run in runs:
        if run["id"] in ids:
            groups.setdefault(f"{run['model']} attempt {run['attempt']}", []).append(run)
    return {name: rate(groups[name]) for name in sorted(groups)}


def tokens(runs: Iterable[Record]) -> dict[str, int]:
    """Sum each token count that the runs recorded."""
    total: Counter[str] = Counter()
    for run in runs:
        for name, value in (run.get("usage") or {}).items():
            if isinstance(value, int) and not isinstance(value, bool):
                total[name] += value
    return dict(sorted(total.items()))


def summarize(rows: list[Record], digests: Mapping[str, str], runs: list[Record]) -> dict[str, Any]:
    """Build the summary of the corpus and of every current run."""
    cases = {row["id"]: row for row in rows if row.get("status") == READY}
    kept = current_runs(cases, digests, runs)
    first = admissions(kept)
    stand = {case_id: standing(case, first.get(case_id)) for case_id, case in cases.items()}
    counted = {case_id for case_id, state in stand.items() if state == COUNTED}
    splits = {
        name: {i for i, c in cases.items() if split_of(c) == name} for name in (HELDOUT, DERIVE)
    }
    by_class = {
        name: dict(Counter(stand[i] for i, case in cases.items() if case["class"] == name))
        for name in grade.CLASSES
    }
    return {
        "target": TARGET_CASES,
        "counted": len(counted),
        "admitting_model": ADMITTING_MODEL,
        "candidates": len(rows),
        "screened_out": dict(
            sorted(Counter(r["status"] for r in rows if r["status"] != READY).items())
        ),
        "standing": {name: sum(state == name for state in stand.values()) for name in STANDINGS},
        "by_class": {name: dict(sorted(states.items())) for name, states in by_class.items()},
        "counted_by_split": {name: len(counted & ids) for name, ids in splits.items()},
        "headline_heldout_counted": attempts_of(kept, counted & splits[HELDOUT]),
        "heldout_all_cases": attempts_of(kept, splits[HELDOUT]),
        "derive_counted": attempts_of(kept, counted & splits[DERIVE]),
        "tokens": tokens(kept),
        "cost_usd": round(sum(float(run.get("cost_usd") or 0) for run in runs), 2),
        "no_result": sum(run["verdict"] == grade.NO_RESULT for run in runs),
        "old_grader_runs": sum(
            run["id"] in cases and run["grader"] != digests[run["id"]] for run in runs
        ),
    }


def render_table(summary: Mapping[str, Any]) -> str:
    """Return the counts by class as a Markdown table."""
    lines = ["| Class | " + " | ".join(STANDINGS) + " |", "|---" * (len(STANDINGS) + 1) + "|"]
    for name, states in summary["by_class"].items():
        cells = [str(states.get(state, 0)) for state in STANDINGS]
        lines.append(f"| {name} | " + " | ".join(cells) + " |")
    return "\n".join(lines)
