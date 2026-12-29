#!/usr/bin/env python3
"""Apply the round 3 PLAN.md per-skill pass rule to the three result files.

Usage: python3 per_skill_gate.py <report-dir>

The rule, the loader, the pairing and the table are the round 2 script. Only the
cell list differs: round 3 has three cells on the current models.

Exit codes: 0 when every changed skill passes, 1 when any fails.
"""

from __future__ import annotations

import runpy
from pathlib import Path

CELLS = (
    "lifted-claude-sonnet-5-6",
    "lifted-claude-opus-5-6",
    "default-claude-sonnet-5-6",
)

_ROUND2 = Path(__file__).resolve().parent.parent / "description-trim-routing-round2-2026-12-10"

if __name__ == "__main__":
    main = runpy.run_path(str(_ROUND2 / "per_skill_gate.py"))["main"]
    main.__globals__["PRIOR_CELLS"] = CELLS
    raise SystemExit(main())
