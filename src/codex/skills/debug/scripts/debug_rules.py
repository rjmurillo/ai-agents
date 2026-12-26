"""Rules that decide whether a debug record proves a root cause or a fix.

Pure functions over the record. Each gate returns a list of gaps, and an empty
list means the gate holds.
"""

from __future__ import annotations

import math
import shlex
from typing import Any

BEFORE = "before"
EXPERIMENT = "experiment"
AFTER = "after"
CONFIRMED = "confirmed"

# A green result must be this unlikely to be luck, given the failure rate seen so far.
MAX_LUCK = 0.05
# One failure cannot separate "always fails" from "fails sometimes".
MIN_BEFORE_RUNS = 3
# Three red runs do not prove "always". Whatever the true rate, a flake shows 3 red and then
# 2 clean runs with a probability of at most 0.035. With 1 clean run it is 0.105.
AFTER_ALL_RED = 2

Record = dict[str, Any]
Code = dict[str, str]


def _same_check(left: Record, right: Record) -> bool:
    # The timeout is part of the check: a shorter one can turn a slow run into a "hang".
    return all(left[key] == right[key] for key in ("argv", "cwd", "timeout"))


def _runs(record: Record, kind: str) -> list[Record]:
    return [run for run in record["runs"] if run["as"] == kind]


def _counted(record: Record, code: Code | None) -> Code | None:
    # Every comparison uses the list of the check's own files as it is now. A file that only
    # a later run wrote must not make an earlier run look like other code.
    return code and {name: blob for name, blob in code.items() if name not in record["ignored"]}


def _same_code(record: Record, left: Record, right: Record) -> bool:
    return _counted(record, left["code"]) == _counted(record, right["code"])


def reproduction(record: Record) -> list[Record]:
    """Collect the runs that show how often the symptom appears.

    Returns:
        Every `before` run of the check that last showed the symptom, on that code. A check
        that the script ran wins over a typed sighting, even a later one.
    """
    before = _runs(record, BEFORE)
    shown = [run for run in before if run["hits"] > 0]
    if not shown:
        return []
    last = next((run for run in reversed(shown) if not run["manual"]), shown[-1])
    return [run for run in before if _same_check(run, last) and _same_code(record, run, last)]


def runs_needed(hits: int, attempts: int) -> int:
    """Count the clean runs that make luck an unlikely explanation.

    With failure rate r, n clean runs happen by luck with probability (1 - r)^n.

    Returns:
        The smallest n that brings this under `MAX_LUCK`.

    Raises:
        ValueError: The symptom was never observed.
    """
    if hits <= 0 or attempts <= 0:
        message = "the symptom was never observed, so no run count can clear it"
        raise ValueError(message)
    if hits >= attempts:
        return AFTER_ALL_RED
    return math.ceil(math.log(MAX_LUCK) / math.log(1 - hits / attempts))


def _reproduction_gaps(record: Record) -> list[str]:
    before = reproduction(record)
    if not before:
        return ["no `before` run showed the symptom: reproduce it, or report a hypothesis only"]
    attempts = sum(run["count"] for run in before)
    if attempts >= MIN_BEFORE_RUNS or before[-1]["manual"]:
        return []
    more = f"run it at least {MIN_BEFORE_RUNS} times to learn the failure rate"
    return [f"the reproduction ran {attempts} time(s): {more}"]


def cause_gaps(record: Record) -> list[str]:
    """Check the root cause.

    Returns:
        What is missing before it counts as proven.
    """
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


def _repeats(record: Record) -> list[Record]:
    before = reproduction(record)
    return [run for run in _runs(record, AFTER) if before and _same_check(run, before[-1])]


def _no_code_change_shows(record: Record, run: Record) -> bool:
    return bool(record["fix"]["outside_tree"]) or run["code"] is None


def _after_runs(record: Record) -> list[Record]:
    # Pooling by code, and not by time, keeps a red run in view after a clean rerun and after
    # a second `fix` entry. A fix outside the tree or outside git shows no change of code, so
    # there only the runs after it count, and the verdict is never PROVEN.
    after = _repeats(record)
    fix = record["fix"]
    if after and _no_code_change_shows(record, after[-1]):
        after = [run for run in after if run["seq"] > fix["seq"]]
    return [run for run in after if _same_code(record, run, after[-1])]


def _luck_gaps(record: Record, after: list[Record]) -> list[str]:
    # The lowest rate seen sets the bar: a small sample on other code must not replace a large
    # one. The runs on trial stay out, or each clean run would raise its own bar.
    check = reproduction(record)[-1]
    trial = {run["id"] for run in after}
    past = [
        run
        for run in [*_runs(record, BEFORE), *_runs(record, AFTER)]
        if _same_check(run, check) and run["id"] not in trial
    ]
    needed = 1
    for run in past:
        same = [r for r in past if r["as"] == run["as"] and _same_code(record, run, r)]
        if run["as"] == AFTER and _no_code_change_shows(record, run):
            # Clean runs after the last red one can come from a fix that no snapshot shows, so
            # they do not make a steady failure look like a flake.
            red = max((r["seq"] for r in same if r["hits"]), default=0)
            same = [r for r in same if r["seq"] <= red]
        hits, attempts = sum(r["hits"] for r in same), sum(r["count"] for r in same)
        # One look is enough for something that a person saw every time: it is never PROVEN.
        if hits and not (check["manual"] and hits == attempts):
            needed = max(needed, runs_needed(hits, attempts))
    done = sum(run["count"] for run in after)
    if done >= needed:
        return []
    return [f"{done} clean run(s) can be luck at this failure rate: {needed} are needed"]


def changed_files(record: Record) -> list[str]:
    """Compare the code of the red run with the code of the green run.

    Returns:
        The files that differ, without those that the check itself writes.
    """
    before, after = reproduction(record), _after_runs(record)
    if not before or not after:
        return []
    red = _counted(record, before[-1]["code"]) or {}
    green = _counted(record, after[-1]["code"]) or {}
    return sorted(name for name in red.keys() | green.keys() if red.get(name) != green.get(name))


def _names(old: Code | None, new: Code | None) -> str:
    before, now = old or {}, new or {}
    names = sorted(name for name in before.keys() | now.keys() if before.get(name) != now.get(name))
    return f" ({', '.join(names)}): run `after` again"


def _code_gaps(record: Record, last: Record, code: Code | None) -> list[str]:
    gaps = []
    inside = last["code"] is not None and not record["fix"]["outside_tree"]
    if inside and not changed_files(record):
        written = ", ".join(record["ignored"])
        note = f" (not counted, because they changed during a run: {written})" if written else ""
        gaps.append(
            f"no file changed between the red and the green run{note}. If the fix is in such a "
            "file or outside git, record `fix` again with --outside-tree WHY. If you edited such a "
            "file during a run, start a new record with --record PATH"
        )
    # Here the check's own files count too: an edit in one can break what was green.
    if last["code"] != code:
        gaps.append(f"the code changed after the last green run{_names(last['code'], code)}")
    return gaps


def _after_gaps(record: Record, code: Code | None) -> list[str]:
    after = _after_runs(record)
    if not after or after[-1]["seq"] < record["fix"]["seq"]:
        check = reproduction(record)[-1]
        if check["manual"]:
            source = shlex.quote(check["argv"][-1])
            return [f"nobody looked again after the fix: `observe --as after --source {source}`"]
        same = "with the same command, folder, and timeout"
        command = shlex.join(check["argv"])
        return [f"the reproduction did not run again after the fix, {same}: {command}"]
    gaps = []
    if any(run["hits"] for run in after):
        gaps.append("the symptom still shows after the fix")
    if any(exit_code != 0 for run in after for exit_code in run["exit_codes"]):
        gaps.append("the reproduction does not exit 0 after the fix, so it failed in some way")
    return [*gaps, *_luck_gaps(record, after), *_code_gaps(record, after[-1], code)]


def done_gaps(record: Record, code: Code | None) -> list[str]:
    """Check the fix against the code as it is now.

    Returns:
        What is missing before it counts as verified.
    """
    gaps = cause_gaps(record)
    if record["fix"] is None:
        return [*gaps, "no fix is recorded"]
    return [*gaps, *_after_gaps(record, code)] if reproduction(record) else gaps


def typed_steps(record: Record, gate: str) -> list[str]:
    """Name what the script did not see, under a gate that holds.

    Returns:
        One reason for each typed observation, and for a fix that no snapshot shows.
        An empty list means that the script saw every step.
    """
    cause = record["cause"]
    cited = {item.removeprefix("run:") for item in cause["evidence"]}
    cited |= {h["run"] for h in record["hypotheses"] if h["id"] == cause["hypothesis"]}
    cited |= {run["id"] for run in reproduction(record) if run["hits"]}
    reasons = []
    if gate == "done":
        after = _after_runs(record)
        cited |= {run["id"] for run in after}
        if record["fix"]["outside_tree"]:
            reasons.append(f"the fix is outside the tree: {record['fix']['outside_tree']}")
        elif after[-1]["code"] is None:
            reasons.append("no git repository, so an edit after the green run does not show")
    typed = [run["id"] for run in record["runs"] if run["id"] in cited and run["manual"]]
    return [*reasons, *(f"{name} was observed, not run" for name in typed)]
