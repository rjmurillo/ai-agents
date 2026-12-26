"""Rules that decide whether a debug record proves a root cause or a fix.

Pure functions over the record dict that debug_record.py writes. Each gate
returns a list of gaps, and an empty list means the gate holds.
"""

from __future__ import annotations

import math
from typing import Any

BEFORE = "before"
EXPERIMENT = "experiment"
AFTER = "after"
CONFIRMED = "confirmed"

# A green result must be this unlikely to be luck, given the failure rate before the fix.
MAX_LUCK = 0.05
# One failure cannot separate "always fails" from "fails sometimes".
MIN_BEFORE_RUNS = 3

Record = dict[str, Any]


def _same_check(left: Record, right: Record) -> bool:
    return bool(left["argv"] == right["argv"] and left["cwd"] == right["cwd"])


def _runs(record: Record, kind: str) -> list[Record]:
    return [run for run in record["runs"] if run["as"] == kind]


def reproduction(record: Record) -> list[Record]:
    """Return every `before` run of the check that last showed the symptom."""
    before = _runs(record, BEFORE)
    shown = [run for run in before if run["hits"] > 0]
    if not shown:
        return []
    return [run for run in before if _same_check(run, shown[-1])]


def runs_needed(hits: int, attempts: int) -> int:
    """Return how many clean runs make luck an unlikely explanation.

    With failure rate r, n clean runs happen by luck with probability (1 - r)^n.
    """
    if hits <= 0 or attempts <= 0:
        raise ValueError("the symptom was never observed, so no run count can clear it")
    if hits >= attempts:
        return 1
    return math.ceil(math.log(MAX_LUCK) / math.log(1 - hits / attempts))


def _reproduction_gaps(record: Record) -> list[str]:
    before = reproduction(record)
    if not before:
        return ["no `before` run showed the symptom: reproduce it, or report a hypothesis only"]
    attempts = sum(run["count"] for run in before)
    if attempts < MIN_BEFORE_RUNS and not before[-1]["manual"]:
        return [
            f"the reproduction ran {attempts} time(s): run it at least {MIN_BEFORE_RUNS} "
            "times to learn the failure rate"
        ]
    return []


def cause_gaps(record: Record) -> list[str]:
    """Return what is missing before the root cause counts as proven."""
    gaps = _reproduction_gaps(record)
    cause = record["cause"]
    if cause is None:
        return [*gaps, "no root cause is recorded"]
    hypothesis = next((h for h in record["hypotheses"] if h["id"] == cause["hypothesis"]), None)
    if hypothesis is None or hypothesis["verdict"] != CONFIRMED:
        gaps.append(f"the root cause rests on {cause['hypothesis']}, which no experiment confirmed")
    if not cause["evidence"]:
        gaps.append("the root cause cites no evidence")
    return gaps


def _after_gaps(record: Record, before: list[Record]) -> list[str]:
    fix = record["fix"]
    after = [
        run
        for run in _runs(record, AFTER)
        if _same_check(run, before[-1]) and run["seq"] > fix["seq"]
    ]
    if not after:
        return [
            "the reproduction did not run again after the fix, with the same command and folder"
        ]
    latest = after[-1]
    # Pool every run of the same tree, so a clean rerun cannot hide a red one.
    after = [run for run in after if run["tree"] == latest["tree"]]
    gaps = []
    if any(run["hits"] for run in after):
        gaps.append("the symptom still shows after the fix")
    if any(code != 0 for run in after for code in run["exit_codes"]):
        gaps.append("the reproduction does not exit 0 after the fix, so it failed in some way")
    needed = runs_needed(sum(run["hits"] for run in before), sum(run["count"] for run in before))
    done = sum(run["count"] for run in after)
    if done < needed:
        gaps.append(f"{done} clean run(s) can be luck at this failure rate: {needed} are needed")
    unchanged = bool(latest["tree"]) and latest["tree"] == before[-1]["tree"]
    if unchanged and not fix["outside_tree"]:
        gaps.append("no tracked or new file changed between the red and the green run")
    return gaps


def done_gaps(record: Record) -> list[str]:
    """Return what is missing before the fix counts as verified."""
    gaps = cause_gaps(record)
    if record["fix"] is None:
        return [*gaps, "no fix is recorded"]
    before = reproduction(record)
    if before:
        gaps.extend(_after_gaps(record, before))
    return gaps


def is_attested(record: Record, gate: str) -> bool:
    """Return whether the gate rests on a typed observation and not on a run."""
    ids = {h["run"] for h in record["hypotheses"] if h["verdict"] == CONFIRMED}
    kinds = {BEFORE, AFTER} if gate == "done" else {BEFORE}
    return any(run["manual"] and (run["id"] in ids or run["as"] in kinds) for run in record["runs"])
