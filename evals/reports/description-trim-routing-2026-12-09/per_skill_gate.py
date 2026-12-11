#!/usr/bin/env python3
"""Apply the PLAN.md per-skill pass rule to the four final result files.

Usage: python3 per_skill_gate.py <report-dir>

Pools scored (before, after) pairs across the four cells. For each changed
skill: N = scored pairs targeting it, k = N // 12.
  own gate:       after correct >= before correct - k
  intrusion gate: after routes into the skill from other queries <= before + k
  unscored:       N == 0 fails
The `heldout-final` rows are reported on their own and excluded from both gates.

Exit codes: 0 when every changed skill passes, 1 when any fails.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import TypeAlias

JsonValue: TypeAlias = "str | int | float | bool | list[JsonValue] | dict[str, JsonValue] | None"
Row = dict[str, JsonValue]
Pair = tuple[Row, Row]

CELLS = (
    "default-claude-sonnet-5-5",
    "default-claude-opus-5-5",
    "lifted-claude-sonnet-5-5",
    "lifted-claude-opus-5-5",
)


def load(path: Path) -> dict[tuple[str, str], Row]:
    rows: dict[tuple[str, str], Row] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        key = (row["arm"], row["id"])
        if key in rows and rows[key]["outcome"] != "error" and row["outcome"] == "error":
            continue
        rows[key] = row
    return rows


def scored_pairs(rows: dict[tuple[str, str], Row]) -> tuple[list[Pair], int]:
    """Pair the before and after rows of every query in one cell.

    Args:
        rows: The deduplicated rows of one result file, keyed by arm and query id.

    Returns:
        The pairs with a non-error row in both arms, and the count of queries dropped.
    """
    ids = {key[1] for key in rows}
    both = [
        (rows["before", qid], rows["after", qid])
        for qid in ids
        if ("before", qid) in rows and ("after", qid) in rows
    ]
    pairs = [(b, a) for b, a in both if "error" not in {str(b["outcome"]), str(a["outcome"])}]
    return pairs, len(ids) - len(pairs)


def gate_row(skill: str, pairs: list[Pair]) -> tuple[str, bool]:
    """Apply the own and intrusion gates to one changed skill.

    Args:
        skill: The changed skill name.
        pairs: Every scored pair pooled across the four cells.

    Returns:
        The table line for the skill and whether it passed.
    """
    own = [p for p in pairs if p[0]["skill"] == skill and p[0]["kind"] != "heldout-final"]
    held = [p for p in pairs if p[0]["skill"] == skill and p[0]["kind"] == "heldout-final"]
    n = len(own)
    k = n // 12
    ob = sum(b["outcome"] == "correct" for b, _ in own)
    oa = sum(a["outcome"] == "correct" for _, a in own)
    other = [p for p in pairs if p[0]["skill"] != skill and p[0]["kind"] != "heldout-final"]
    ib = sum(b.get("first") == skill for b, _ in other)
    ia = sum(a.get("first") == skill for _, a in other)
    hb = sum(b["outcome"] == "correct" for b, _ in held)
    ha = sum(a["outcome"] == "correct" for _, a in held)
    ok = n > 0 and oa >= ob - k and ia <= ib + k
    line = (
        f"{skill} | {n} | {k} | {ob} | {oa} | {ib} | {ia} | {hb}/{len(held)} "
        f"| {ha}/{len(held)} | {'PASS' if ok else 'FAIL'}"
    )
    return line, ok


def main() -> int:
    base = Path(sys.argv[1])
    changed = sorted(json.loads((base / "changed.json").read_text(encoding="utf-8")))
    pairs: list[Pair] = []
    dropped = 0
    for cell in CELLS:
        rows = load(base / f"{cell}.jsonl")
        cell_pairs, cell_dropped = scored_pairs(rows)
        pairs.extend(cell_pairs)
        dropped += cell_dropped
    print(f"scored-pairs {len(pairs)} dropped-error-or-missing-pairs {dropped}")
    print(
        "skill | runs | k | own before | own after | intr before | intr after "
        "| heldout-final before | heldout-final after | result"
    )
    failed = []
    for skill in changed:
        line, ok = gate_row(skill, pairs)
        if not ok:
            failed.append(skill)
        print(line)
    print(f"failed {len(failed)} of {len(changed)}: {', '.join(failed) if failed else 'none'}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
