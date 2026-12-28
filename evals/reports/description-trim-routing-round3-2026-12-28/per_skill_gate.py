#!/usr/bin/env python3
"""Apply the round 3 PLAN.md per-skill pass rule to the three result files.

Usage: python3 per_skill_gate.py <report-dir>

The rule, the loader and the pairing are the functions of the round 2 script.
Only the cell list differs: round 3 has three cells on the current models.

Exit codes: 0 when every changed skill passes, 1 when any fails.
"""

from __future__ import annotations

import json
import runpy
import sys
from pathlib import Path

CELLS = (
    "lifted-claude-sonnet-5-6",
    "lifted-claude-opus-5-6",
    "default-claude-sonnet-5-6",
)

_ROUND2 = Path(__file__).resolve().parent.parent / "description-trim-routing-round2-2026-12-10"
round2 = runpy.run_path(str(_ROUND2 / "per_skill_gate.py"))
load_cell = round2["load_cell"]
scored_pairs = round2["scored_pairs"]
evaluate = round2["evaluate"]


def main() -> int:
    """Print the gate table.

    Returns:
        0 when every changed skill passes, 1 when any fails.
    """
    base = Path(sys.argv[1])
    changed = sorted(json.loads((base / "changed.json").read_text(encoding="utf-8")))
    pairs = []
    dropped = 0
    for cell in CELLS:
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
