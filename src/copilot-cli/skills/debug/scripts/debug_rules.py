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
Code = dict[str, str]


def _same_check(left: Record, right: Record) -> bool:
    # The timeout is part of the check: a shorter one can turn a slow run into a "hang".
    return all(left[key] == right[key] for key in ("argv", "cwd", "timeout"))


def _runs(record: Record, kind: str) -> list[Record]:
    return [run for run in record["runs"] if run["as"] == kind]


def counted(record: Record, code: Code | None) -> Code | None:
    """Return the snapshot without the files that the check itself writes.

    Every comparison uses the list as it is now. A file that only a later run
    wrote must not make an earlier run look like other code.
    """
    if code is None:
        return None
    return {name: blob for name, blob in code.items() if name not in record["ignored"]}


def _same_code(record: Record, left: Record, right: Record) -> bool:
    return counted(record, left["code"]) == counted(record, right["code"])


def reproduction(record: Record) -> list[Record]:
    """Return every `before` run of the check that last showed the symptom, on that code."""
    before = _runs(record, BEFORE)
    shown = [run for run in before if run["hits"] > 0]
    if not shown:
        return []
    last = shown[-1]
    return [run for run in before if _same_check(run, last) and _same_code(record, run, last)]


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


def _after_runs(record: Record) -> list[Record]:
    """Return every `after` run of the reproduction on the code that ran last.

    Pooling by code, and not by time, keeps a red run in view after a clean rerun
    and after a second `fix` entry. A fix outside the tree changes no code, so
    there only the runs after it count, and the verdict is never PROVEN.
    """
    before = reproduction(record)
    if not before:
        return []
    after = [run for run in _runs(record, AFTER) if _same_check(run, before[-1])]
    fix = record["fix"]
    if fix["outside_tree"]:
        after = [run for run in after if run["seq"] > fix["seq"]]
    return [run for run in after if _same_code(record, run, after[-1])]


def _after_gaps(record: Record, before: list[Record], code: Code | None) -> list[str]:
    fix = record["fix"]
    after = _after_runs(record)
    if not after or after[-1]["seq"] < fix["seq"]:
        return [
            "the reproduction did not run again after the fix, with the same command, "
            "folder, and timeout"
        ]
    gaps = []
    if any(run["hits"] for run in after):
        gaps.append("the symptom still shows after the fix")
    if any(code != 0 for run in after for code in run["exit_codes"]):
        gaps.append("the reproduction does not exit 0 after the fix, so it failed in some way")
    needed = runs_needed(sum(run["hits"] for run in before), sum(run["count"] for run in before))
    done = sum(run["count"] for run in after)
    if done < needed:
        gaps.append(f"{done} clean run(s) can be luck at this failure rate: {needed} are needed")
    verified = after[-1]["code"]
    if verified is not None and not fix["outside_tree"]:
        if _same_code(record, after[-1], before[-1]):
            written = ", ".join(record["ignored"])
            note = f" (not counted, because the check writes them: {written})" if written else ""
            gaps.append(f"no file changed between the red and the green run{note}")
    if counted(record, verified) != counted(record, code):
        gaps.append("the code changed after the last green run: run `after` again")
    return gaps


def done_gaps(record: Record, code: Code | None) -> list[str]:
    """Return what is missing before the fix counts as verified on the current *code*."""
    gaps = cause_gaps(record)
    if record["fix"] is None:
        return [*gaps, "no fix is recorded"]
    before = reproduction(record)
    if before:
        gaps.extend(_after_gaps(record, before, code))
    return gaps


def is_attested(record: Record, gate: str) -> bool:
    """Return whether a gate that holds rests on something the script did not see.

    That is a typed observation, or a fix that no snapshot shows, because it is outside the tree or outside git.
    """
    cause = record["cause"]
    cited = {item.removeprefix("run:") for item in cause["evidence"]}
    cited |= {h["run"] for h in record["hypotheses"] if h["id"] == cause["hypothesis"]}
    used = [run for run in record["runs"] if run["id"] in cited]
    used += [run for run in reproduction(record) if run["hits"]]
    if gate == "done":
        after = _after_runs(record)
        used += after
        if record["fix"]["outside_tree"] or after[-1]["code"] is None:
            return True
    return any(run["manual"] for run in used)
