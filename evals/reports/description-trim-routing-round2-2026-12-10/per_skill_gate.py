#!/usr/bin/env python3
"""Apply the round 2 PLAN.md per-skill pass rule to the four result files.

Usage: python3 per_skill_gate.py <report-dir>

Loading and pairing come from the 2026-12-09 gate script. This script differs in
one rule: every row gates, including the fresh `heldout-r2` pool, whose split is
printed beside the gate columns. For each changed skill, N is the count of scored
pairs aimed at it and k = N // 12.

Exit codes: 0 when every changed skill passes, 1 when any fails.
"""

from __future__ import annotations

import json
import runpy
import sys
from pathlib import Path
from typing import TypeAlias

JsonValue: TypeAlias = "str | int | float | bool | list[JsonValue] | dict[str, JsonValue] | None"
Row = dict[str, JsonValue]
Pair = tuple[Row, Row]

_PRIOR = Path(__file__).resolve().parent.parent / "description-trim-routing-2026-12-09"


prior = runpy.run_path(str(_PRIOR / "per_skill_gate.py"))
PRIOR_CELLS = prior["CELLS"]
load_cell = prior["load"]
scored_pairs = prior["scored_pairs"]


def tally(pairs: list[Pair], pick: str) -> int:
    """Count pairs whose chosen arm routed correctly.

    Args:
        pairs: Scored (before, after) rows.
        pick: Either `before` or `after`.

    Returns:
        The number of correct rows in the chosen arm.
    """
    return sum(
        row["outcome"] == "correct" for row in (p[0 if pick == "before" else 1] for p in pairs)
    )


def evaluate(skill: str, pairs: list[Pair]) -> tuple[str, bool]:
    """Apply the own and intrusion gates to one changed skill.

    Args:
        skill: The changed skill name.
        pairs: Every scored pair pooled across the four cells.

    Returns:
        The table line and whether the skill passed.
    """
    aimed = [p for p in pairs if p[0]["skill"] == skill]
    fresh = [p for p in aimed if p[0]["kind"] == "heldout-r2"]
    elsewhere = [p for p in pairs if p[0]["skill"] != skill]
    margin = len(aimed) // 12
    own_before, own_after = tally(aimed, "before"), tally(aimed, "after")
    into_before = sum(p[0].get("first") == skill for p in elsewhere)
    into_after = sum(p[1].get("first") == skill for p in elsewhere)
    passed = bool(aimed) and own_after >= own_before - margin and into_after <= into_before + margin
    verdict = "PASS" if passed else "FAIL"
    split = f"{tally(fresh, 'before')}/{len(fresh)} | {tally(fresh, 'after')}/{len(fresh)}"
    line = (
        f"{skill} | {len(aimed)} | {margin} | {own_before} | {own_after} "
        f"| {into_before} | {into_after} | {split} | {verdict}"
    )
    return line, passed


def main() -> int:
    base = Path(sys.argv[1])
    changed = sorted(json.loads((base / "changed.json").read_text(encoding="utf-8")))
    pairs: list[Pair] = []
    dropped = 0
    for cell in PRIOR_CELLS:
        cell_pairs, cell_dropped = scored_pairs(load_cell(base / f"{cell}.jsonl"))
        pairs.extend(cell_pairs)
        dropped += cell_dropped
    print(f"scored-pairs {len(pairs)} dropped-error-or-missing-pairs {dropped}")
    print(
        "skill | runs | k | own before | own after | intr before | intr after "
        "| heldout-r2 before | heldout-r2 after | result"
    )
    results = [evaluate(skill, pairs) for skill in changed]
    for line, _ in results:
        print(line)
    failed = [skill for skill, (_, ok) in zip(changed, results, strict=True) if not ok]
    print(f"failed {len(failed)} of {len(changed)}: {', '.join(failed) if failed else 'none'}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
