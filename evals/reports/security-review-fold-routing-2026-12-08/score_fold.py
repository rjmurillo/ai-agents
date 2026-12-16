"""Score the security-review fold RoutingEval rows: before arm against the removed skill, after arm against security-review."""

import collections
import json
import sys
from pathlib import Path
from typing import TypedDict


class Row(TypedDict, total=False):
    """One route_cli.py result row; only the fields this scorer reads."""

    model: str
    char_budget: int | None
    arm: str
    id: str
    skill: str
    served: list[str]
    picked: list[str]
    error: str | None


R = Path(sys.argv[1])


def aim(i: str) -> str | None:
    """Name the removed skill a query id aims at.

    Returns:
        The removed skill name, or None for a control query.
    """
    target = None
    if ":threat-" in i or i.startswith("held:threat"):
        target = "threat-modeling"
    elif ":codeql-" in i or i.startswith("held:codeql"):
        target = "codeql-scan"
    return target


def rows(folder: Path) -> list[Row]:
    """Read every result row in folder, keeping the last non-error row per key.

    Returns:
        One row per model, cap, arm, and query id.
    """
    out: list[Row] = []
    for f in sorted(folder.glob("*-claude-*.jsonl")):
        with f.open(encoding="utf-8") as handle:
            out.extend(json.loads(line) for line in handle)
    last: dict[tuple[str, int | None, str, str], Row] = {}
    for r in out:
        k = (r["model"], r["char_budget"], r["arm"], r["id"])
        if r.get("error") is None or k not in last:
            last[k] = r
    return list(last.values())


def first(r: Row) -> str | None:
    """Name the first skill a row picked.

    Returns:
        The first picked skill, or None when the row picked none.
    """
    picked = r.get("picked") or []
    return picked[0] if picked else None


def expected(r: Row) -> str:
    """Name the skill a row must pick to count as correct.

    Returns:
        The control's own skill, the removed skill in the before arm, or
        security-review in the after arm.
    """
    target = aim(r["id"])
    if target is None:
        return r["skill"]
    if r["arm"] == "before":
        return target
    return "security-review"


for pool, folder in (
    ("A first set", R),
    ("B held-out", R / "held-out"),
    ("C held-out 2", R / "held-out-2"),
    ("D held-out 3", R / "held-out-3"),
    ("E fresh held-out 4", R / "held-out-4"),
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
    scored = [(r, first(r) == expected(r)) for r in rs]
    for r, correct in scored:
        a = aim(r["id"])
        run = (r["model"].split("-")[1], str(r["char_budget"] or "default"))
        if a:
            if r["arm"] == "before" and correct:
                base += 1
                per[a, "before"] += 1
                runs[run][0] += 1
            if r["arm"] == "after" and correct:
                after += 1
                per[a, "after"] += 1
                runs[run][1] += 1
        else:
            c = ctrl[r["id"]]
            c[r["arm"]] += int(correct)
            c["n"] += int(r["arm"] == "before")
    n = sum(1 for r in rs if aim(r["id"]) and r["arm"] == "after")
    print(f"baseline {base}/{n} after {after}/{n} -> {'PASS' if after >= base - 1 else 'FAIL'}")
    for k in sorted(runs):
        print("  run", k, "before", runs[k][0], "after", runs[k][1])
    for s in ("threat-modeling", "codeql-scan"):
        print("  ", s, "before", per[s, "before"], "after", per[s, "after"])
    for i, c in sorted(ctrl.items()):
        print("  ctrl", i, f"before {c['before']}/{c['n']} after {c['after']}/{c['n']}")
    for r, correct in scored:
        if not correct:
            print(
                "  miss", (r["arm"], r["model"].split("-")[1], r["char_budget"], r["id"], first(r))
            )
