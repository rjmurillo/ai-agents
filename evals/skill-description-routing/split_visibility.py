"""Split scored routing rows by skill-listing visibility.

Usage:
  uv run python split_visibility.py --queries queries.json \
    --visibility listing-visibility.json --out visibility-split.json results.jsonl ...

Each result file must hold one model at one listing cap. The split counts only
pairs with a non-error row in both arms, matching score.py.
"""

from __future__ import annotations

import argparse
import collections
import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import score


def budget_label(row: dict[str, Any]) -> str:
    budget = row.get("char_budget")
    return str(budget) if budget else "default"


def visibility_state(visibility: dict[str, Any], arm: str, budget: str, skill: str) -> str:
    cell = visibility["arms"][arm][budget]
    entries = cell["entries"]
    if skill not in entries:
        return "missing"
    return "description" if entries[skill] else "name_only"


def add_outcome(bucket: dict[str, int], outcome: str) -> None:
    bucket["n"] += 1
    bucket[outcome] += 1


def finish_outcomes(bucket: dict[str, int]) -> dict[str, Any]:
    n = bucket["n"]
    return {
        "n": n,
        "correct": bucket["correct"],
        "correct_rate": round(bucket["correct"] / n, 4) if n else None,
        "wrong": bucket["wrong"],
        "none": bucket["none"],
    }


def new_outcome_bucket() -> dict[str, int]:
    return {"n": 0, "correct": 0, "wrong": 0, "none": 0}


def pair_visibility_state(before_state: str, after_state: str) -> str:
    if before_state == "description" and after_state == "description":
        return "both_description"
    if before_state == "description":
        return "before_only_description"
    if after_state == "description":
        return "after_only_description"
    if before_state == "name_only" and after_state == "name_only":
        return "both_name_only"
    return "other_or_missing"


def scored_pairs(
    rows: dict[tuple[str, str, str], dict[str, Any]], query_ids: list[str], model: str
) -> tuple[list[tuple[dict[str, Any], dict[str, Any]]], dict[str, int]]:
    pairs = []
    excluded: collections.Counter[str] = collections.Counter()
    for qid in query_ids:
        before = rows.get((model, "before", qid))
        after = rows.get((model, "after", qid))
        if before is None or after is None:
            excluded["missing"] += 1
        elif "error" in (before["outcome"], after["outcome"]):
            excluded["error"] += 1
        else:
            pairs.append((before, after))
    return pairs, dict(excluded)


def split_file(
    path: str, queries: list[dict[str, Any]], visibility: dict[str, Any]
) -> dict[str, Any]:
    raw_rows = [json.loads(line) for line in open(path, encoding="utf-8")]
    if not raw_rows:
        raise ValueError(f"{path} held no rows")
    models = sorted({str(row["model"]) for row in raw_rows})
    budgets = sorted({budget_label(row) for row in raw_rows})
    if len(models) != 1 or len(budgets) != 1:
        raise ValueError(f"{path} mixes models or caps: {models}, {budgets}")
    rows = score.load([path])
    model = models[0]
    budget = budgets[0]
    query_ids = [row["id"] for row in queries]
    pairs, excluded = scored_pairs(rows, query_ids, model)

    by_arm: dict[str, dict[str, dict[str, int]]] = {
        arm: collections.defaultdict(new_outcome_bucket) for arm in ("before", "after")
    }
    pair_states: dict[str, dict[str, Any]] = collections.defaultdict(
        lambda: {"n": 0, "before": new_outcome_bucket(), "after": new_outcome_bucket()}
    )
    for before, after in pairs:
        skill = before["skill"]
        states = {
            arm: visibility_state(visibility, arm, budget, skill)
            for arm, _row in (("before", before), ("after", after))
        }
        for arm, row in (("before", before), ("after", after)):
            add_outcome(by_arm[arm][states[arm]], row["outcome"])
        pair_state = pair_visibility_state(states["before"], states["after"])
        pair_states[pair_state]["n"] += 1
        add_outcome(pair_states[pair_state]["before"], before["outcome"])
        add_outcome(pair_states[pair_state]["after"], after["outcome"])

    return {
        "file": path,
        "model": model,
        "char_budget": budget,
        "scored_pairs": len(pairs),
        "excluded_pairs": excluded,
        "by_arm_visibility": {
            arm: {state: finish_outcomes(bucket) for state, bucket in sorted(states.items())}
            for arm, states in by_arm.items()
        },
        "by_pair_visibility": {
            state: {
                "n": block["n"],
                "before": finish_outcomes(block["before"]),
                "after": finish_outcomes(block["after"]),
            }
            for state, block in sorted(pair_states.items())
        },
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--queries", required=True)
    parser.add_argument("--visibility", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("results", nargs="+")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    queries = json.load(open(args.queries, encoding="utf-8"))
    visibility = json.load(open(args.visibility, encoding="utf-8"))
    cells = [split_file(path, queries, visibility) for path in args.results]
    report = {"schema": "skill-listing-visibility-split-v1", "cells": cells}
    out = Path(args.out)
    out.write_text(
        json.dumps(report, ensure_ascii=False, separators=(",", ":"), sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
