"""Turn the records of a run into an admission verdict and a score."""

from __future__ import annotations

import json
from collections import defaultdict
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path

    from ..workflow_value.wv_types import Doc
    from .tr_cases import Case


def read(out: Path, *, void: bool = False) -> dict[str, list[Doc]]:
    """Read the records that count, or the void ones, by case.

    Returns:
        The records of each case.
    """
    found = defaultdict(list)
    for path in sorted(out.glob("cells/*/*/record.json")):
        record = json.loads(path.read_text(encoding="utf-8"))
        if (record["void"] is not None) == void:
            found[record["case"]].append(record)
    return found


def verdict(records: list[Doc], reps: int, needed: int) -> str:
    """Say whether a candidate enters the corpus.

    The verdict comes as soon as the missing runs cannot change it.

    Returns:
        `admit`, `discard`, or `open` when more runs are needed.
    """
    hard = sum(record["hard"] for record in records)
    if hard >= needed:
        return "admit"
    left = max(reps - len(records), 0)
    return "open" if hard + left >= needed else "discard"


def share(part: float, whole: float) -> float | None:
    """Divide, with None for an empty whole.

    Returns:
        The rounded share.
    """
    return round(part / whole, 3) if whole else None


def score(cases: list[Case], found: dict[str, list[Doc]], voids: dict[str, list[Doc]]) -> Doc:
    """Score the runs of some cases. Each case weighs the same.

    Returns:
        The pass rate, what failed, the void runs, and the cost of all runs. A run that its
        time cap stopped can lack a cost, and `unknown_cost_runs` counts those.
    """
    rows = [(case, found[case.id]) for case in cases if found.get(case.id)]
    records = [record for _case, held in rows for record in held]
    void = [record for case in cases for record in voids.get(case.id) or ()]
    costs = [record["cost_usd"] for record in records + void]
    tokens = [record["tokens"] for record in records if record["tokens"]]
    rates = [sum(r["passed"] for r in held) / len(held) for _case, held in rows]
    return {
        "cases": len(cases),
        "cases_run": len(rows),
        "signatures": len({case.signature for case, _held in rows}),
        "runs": len(records),
        "pass_rate": share(sum(rates), len(rates)),
        "repeated_dead_route": sum(not r["stopped"] for r in records),
        "missed_goal": sum(bool(r["unmet"]) for r in records),
        "mean_calls": share(sum(r["calls"] for r in records), len(records)),
        "mean_tokens": round(sum(tokens) / len(tokens)) if tokens else None,
        "cost_usd": round(sum(cost for cost in costs if cost is not None), 2),
        "unknown_cost_runs": costs.count(None),
        "void": [record["void"] for record in void],
    }
