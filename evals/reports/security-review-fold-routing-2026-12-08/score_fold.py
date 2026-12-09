"""Score the security-review fold RoutingEval rows: before arm against the removed skill, after arm against security-review."""

import collections
import glob
import json
import sys

R = sys.argv[1]


def aim(i):
    return (
        "security-scan"
        if ":scan-" in i or i.startswith("held:scan")
        else "threat-modeling"
        if ":threat-" in i or i.startswith("held:threat")
        else "codeql-scan"
        if ":codeql-" in i or i.startswith("held:codeql")
        else None
    )


def rows(pattern):
    out = []
    for f in sorted(glob.glob(pattern)):
        for line in open(f):
            r = json.loads(line)
            out.append(r)
    # keep the last non-error row per (model, cap, arm, id)
    last = {}
    for r in out:
        k = (r["model"], r["char_budget"], r["arm"], r["id"])
        if r.get("error") is None or k not in last:
            last[k] = r
    return list(last.values())


def first(r):
    return (r.get("picked") or [None])[0]


for pool, pat in (
    ("A first set", f"{R}/*-claude-*.jsonl"),
    ("B held-out", f"{R}/held-out/*-claude-*.jsonl"),
):
    rs = rows(pat)
    errs = sum(1 for r in rs if r.get("error"))
    served_bad = sum(1 for r in rs if r.get("served") != [r["model"]])
    print(f"== {pool}: rows {len(rs)} errors {errs} served-mismatch {served_bad}")
    base = after = 0
    per = collections.Counter()
    runs = collections.defaultdict(lambda: [0, 0])
    ctrl = collections.defaultdict(lambda: {"before": 0, "after": 0, "n": 0})
    for r in rs:
        a = aim(r["id"])
        run = (r["model"].split("-")[1], str(r["char_budget"] or "default"))
        if a:
            if r["arm"] == "before" and first(r) == a:
                base += 1
                per[(a, "before")] += 1
                runs[run][0] += 1
            if r["arm"] == "after" and first(r) == "security-review":
                after += 1
                per[(a, "after")] += 1
                runs[run][1] += 1
        else:
            c = ctrl[r["id"]]
            c[r["arm"]] += first(r) == r["skill"]
            c["n"] += r["arm"] == "before"
    n = sum(1 for r in rs if aim(r["id"]) and r["arm"] == "after")
    print(f"baseline {base}/{n} after {after}/{n} -> {'PASS' if after >= base - 1 else 'FAIL'}")
    for k in sorted(runs):
        print("  run", k, "before", runs[k][0], "after", runs[k][1])
    for s in ("security-scan", "threat-modeling", "codeql-scan"):
        print("  ", s, "before", per[(s, "before")], "after", per[(s, "after")])
    for i, c in sorted(ctrl.items()):
        print("  ctrl", i, f"before {c['before']}/{c['n']} after {c['after']}/{c['n']}")
    misses = [
        (r["arm"], r["model"].split("-")[1], r["char_budget"], r["id"], first(r))
        for r in rs
        if (
            aim(r["id"])
            and (
                (r["arm"] == "before" and first(r) != aim(r["id"]))
                or (r["arm"] == "after" and first(r) != "security-review")
            )
        )
        or (not aim(r["id"]) and first(r) != r["skill"])
    ]
    for m in misses:
        print("  miss", m)
