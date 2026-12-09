"""Score the security-review fold RoutingEval rows: before arm against the removed skill, after arm against security-review."""

import collections
import json
import sys
from pathlib import Path
from typing import Any

Row = dict[str, Any]

R = Path(sys.argv[1])


def aim(i: str) -> str | None:
    """Return the removed skill a query id aims at, or None for a control."""
    if ":threat-" in i or i.startswith("held:threat"):
        return "threat-modeling"
    if ":codeql-" in i or i.startswith("held:codeql"):
        return "codeql-scan"
    return None


def rows(folder: Path) -> list[Row]:
    """Read every result row in folder, keeping the last non-error row per key."""
    out: list[Row] = []
    for f in sorted(folder.glob("*-claude-*.jsonl")):
        with f.open(encoding="utf-8") as handle:
            out.extend(json.loads(line) for line in handle)
    last: dict[tuple[str, Any, str, str], Row] = {}
    for r in out:
        k = (r["model"], r["char_budget"], r["arm"], r["id"])
        if r.get("error") is None or k not in last:
            last[k] = r
    return list(last.values())


def first(r: Row) -> str | None:
    """Return the first skill a row picked, or None."""
    picked: list[str] = r.get("picked") or [None]
    return picked[0]


for pool, folder in (
    ("A first set", R),
    ("B held-out", R / "held-out"),
    ("C held-out 2", R / "held-out-2"),
    ("D fresh held-out 3", R / "held-out-3"),
):
    rs = rows(folder)
    if not rs:
        print(f"== {pool}: no rows in this round")
        continue
    errs = sum(1 for r in rs if r.get("error"))
    served_bad = sum(1 for r in rs if r.get("served") != [r["model"]])
    print(f"== {pool}: rows {len(rs)} errors {errs} served-mismatch {served_bad}")
    base = after = 0
    per: collections.Counter[tuple[str, str]] = collections.Counter()
    runs: dict[tuple[str, str], list[int]] = collections.defaultdict(lambda: [0, 0])
    ctrl: dict[str, dict[str, int]] = collections.defaultdict(
        lambda: {"before": 0, "after": 0, "n": 0}
    )
    for r in rs:
        a = aim(r["id"])
        run = (r["model"].split("-")[1], str(r["char_budget"] or "default"))
        if a:
            if r["arm"] == "before" and first(r) == a:
                base += 1
                per[a, "before"] += 1
                runs[run][0] += 1
            if r["arm"] == "after" and first(r) == "security-review":
                after += 1
                per[a, "after"] += 1
                runs[run][1] += 1
        else:
            c = ctrl[r["id"]]
            c[r["arm"]] += int(first(r) == r["skill"])
            c["n"] += int(r["arm"] == "before")
    n = sum(1 for r in rs if aim(r["id"]) and r["arm"] == "after")
    print(f"baseline {base}/{n} after {after}/{n} -> {'PASS' if after >= base - 1 else 'FAIL'}")
    for k in sorted(runs):
        print("  run", k, "before", runs[k][0], "after", runs[k][1])
    for s in ("threat-modeling", "codeql-scan"):
        print("  ", s, "before", per[s, "before"], "after", per[s, "after"])
    for i, c in sorted(ctrl.items()):
        print("  ctrl", i, f"before {c['before']}/{c['n']} after {c['after']}/{c['n']}")
    for r in rs:
        target = aim(r["id"])
        expected = (
            r["skill"] if target is None else target if r["arm"] == "before" else "security-review"
        )
        if first(r) != expected:
            print(
                "  miss", (r["arm"], r["model"].split("-")[1], r["char_budget"], r["id"], first(r))
            )
