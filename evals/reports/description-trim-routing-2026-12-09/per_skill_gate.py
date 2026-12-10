"""Apply the PLAN.md per-skill pass rule to the four final result files.

Usage: python3 per_skill_gate.py <report-dir>

Pools scored (before, after) pairs across the four cells. For each changed
skill: N = scored pairs targeting it, k = N // 12.
  own gate:       after correct >= before correct - k
  intrusion gate: after routes into the skill from other queries <= before + k
  unscored:       N == 0 fails
The `heldout-final` rows are reported on their own and excluded from both gates.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

CELLS = (
    "default-claude-sonnet-5-5",
    "default-claude-opus-5-5",
    "lifted-claude-sonnet-5-5",
    "lifted-claude-opus-5-5",
)


def load(path: Path) -> dict[tuple[str, str], dict[str, Any]]:
    rows: dict[tuple[str, str], dict[str, Any]] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        key = (row["arm"], row["id"])
        if key in rows and rows[key]["outcome"] != "error" and row["outcome"] == "error":
            continue
        rows[key] = row
    return rows


def main() -> int:
    base = Path(sys.argv[1])
    changed = sorted(json.loads((base / "changed.json").read_text(encoding="utf-8")))
    pairs: list[tuple[dict[str, Any], dict[str, Any]]] = []
    dropped = 0
    for cell in CELLS:
        rows = load(base / f"{cell}.jsonl")
        for qid in {k[1] for k in rows}:
            b, a = rows.get(("before", qid)), rows.get(("after", qid))
            if b is None or a is None or "error" in (b["outcome"], a["outcome"]):
                dropped += 1
                continue
            pairs.append((b, a))
    print(f"scored-pairs {len(pairs)} dropped-error-or-missing-pairs {dropped}")
    print(
        "skill | runs | k | own before | own after | intr before | intr after "
        "| heldout-final before | heldout-final after | result"
    )
    failed = []
    for skill in changed:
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
        if not ok:
            failed.append(skill)
        print(
            f"{skill} | {n} | {k} | {ob} | {oa} | {ib} | {ia} | {hb}/{len(held)} "
            f"| {ha}/{len(held)} | {'PASS' if ok else 'FAIL'}"
        )
    print(f"failed {len(failed)} of {len(changed)}: {', '.join(failed) if failed else 'none'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
