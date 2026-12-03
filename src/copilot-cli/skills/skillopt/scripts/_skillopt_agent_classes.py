"""Agent run classes (ADR-057 Amendment 2026-12-02 items 3 to 5).

The class is stored in the aggregate under `skilloptClass` while the traces are local. A
reader without traces trusts a stored `genuine` or `refusal` only when the run
fields also classify as genuine; any other stored value, or none, is `unknown`.
Only genuine runs are scored. A refusal is neither a pass nor a fail, and a
refusal or an unknown makes the case inconclusive.

Skill runs use the classifier in `_skillopt_taxonomy`; this module holds the agent rules only.
"""

from __future__ import annotations

from collections import Counter
from typing import Any

import _skillopt_taxonomy as tx

Json = Any
JsonDict = dict[str, Json]


def declared_deterministic(case_graders: list[JsonDict]) -> set[str]:
    """Names of the case's declared deterministic graders outside the with-only arm.

    Returns:
        The set of grader names.
    """
    return {
        g["name"]
        for g in case_graders
        if isinstance(g, dict)
        and g.get("type") in tx.DETERMINISTIC_TYPES
        and isinstance(g.get("name"), str)
        and g["name"]
        and g.get("arm") != "with"
    }


def explicit_scoring(graders: Json, expected: set[str]) -> bool:
    """True when every grader has a unique name and each expected one is scored with a boolean.

    Returns:
        False when `graders` is not a list.
    """
    return isinstance(graders, list) and _graders_explicit(graders, expected)


def _graders_explicit(graders: list[Json], expected: set[str]) -> bool:
    """`explicit_scoring` for a grader list.

    Returns:
        Whether the names are unique and each expected grader is scored with a boolean.
    """
    named = [g for g in graders if isinstance(g, dict) and isinstance(g.get("name"), str)]
    names = [g["name"] for g in named if g["name"]]
    explicit = {
        g["name"]
        for g in named
        if g.get("scored") is True and not g.get("withOnly") and isinstance(g.get("passed"), bool)
    }
    return len(names) == len(graders) == len(set(names)) and expected <= explicit


def annotate_classes(result: JsonDict) -> JsonDict:
    """Store the class of each with-arm run under tx.CLASS_KEY, read from the local trace.

    Call it before the aggregate is normalized and hashed. The traces stay out of git.
    A run that looks genuine but has no readable trace is stored as unknown, because
    a refusal cannot be ruled out without the trace. A trace that names no model, no
    tool call, and no message (empty, not JSON, or no JSON objects) counts as unreadable.

    Returns:
        The same `result`, with tx.CLASS_KEY set on each with-arm run.
    """
    for case in result.get("cases") or []:
        runs = (case.get("arms") or {}).get("with") or []
        expected = declared_deterministic(case.get("graders") or [])
        timeout = case.get("timeoutSeconds")
        limit = float(timeout) if isinstance(timeout, (int, float)) else None
        for run in runs:
            if isinstance(run, dict):
                trace = tx.read_trace(run.get("tracePath"))
                cls = agent_structural_class(run, expected, limit, trace)
                readable = trace.available and bool(
                    trace.model or trace.tool_calls or trace.last_message
                )
                run[tx.CLASS_KEY] = tx.UNKNOWN if cls == tx.GENUINE and not readable else cls
    return result


def agent_structural_class(
    run: Json, expected: set[str], timeout_seconds: float | None, trace: tx.TraceInfo = tx.NO_TRACE
) -> str:
    """Class from the run fields with explicit scoring; invalid scoring is a grader error.

    Returns:
        GRADER_ERROR for a non-dict run, else the class from `classify_run`.
    """
    if isinstance(run, dict):
        if not explicit_scoring(run.get("graders"), expected):
            run = dict(run, graders=[])
        return tx.classify_run(run, expected, timeout_seconds, trace)
    return tx.GRADER_ERROR


def agent_run_class(run: Json, expected: set[str], timeout_seconds: float | None = None) -> str:
    """Class of one stored agent run without its trace. See the module docstring.

    Returns:
        The structural class, or the stored genuine or refusal class, else unknown.
    """
    structural = agent_structural_class(run, expected, timeout_seconds)
    if structural != tx.GENUINE:
        return structural
    stored = run.get(tx.CLASS_KEY)
    return stored if stored in {tx.GENUINE, tx.REFUSAL} else tx.UNKNOWN


def agent_arm_stats(
    runs: list[Json], expected: set[str], timeout_seconds: float | None = None
) -> JsonDict:
    """Counts of one agent case arm: attempted, eligible, refused, unknown, other unscored.

    `scored` equals `eligible`: the genuine runs. `inconclusive` is true when any run is a
    refusal or unknown. `explicit` is true when every run carries explicit scoring.

    Returns:
        The counts keyed by name.
    """
    classes: Counter[str] = Counter()
    passes = 0
    for run in runs:
        cls = agent_run_class(run, expected, timeout_seconds)
        classes[cls] += 1
        if cls == tx.GENUINE:
            passes += 1 if tx.run_passed(run, expected) else 0
    eligible, refused, unknown = classes[tx.GENUINE], classes[tx.REFUSAL], classes[tx.UNKNOWN]
    return {
        "classes": dict(classes),
        "scored": eligible,
        "passes": passes,
        "attempted": len(runs),
        "eligible": eligible,
        "refused": refused,
        "unknown": unknown,
        "unscored": len(runs) - eligible - refused - unknown,
        "inconclusive": bool(refused or unknown),
        "explicit": all(
            isinstance(r, dict) and explicit_scoring(r.get("graders"), expected) for r in runs
        ),
    }


def case_stats(case: JsonDict, graders: list[JsonDict]) -> tuple[set[str], JsonDict]:
    """Agent stats of the with-arm of *case*, scored on the declared *graders*.

    The case `timeoutSeconds` sets the timeout. Callers pass the case graders, or a subset.

    Returns:
        The expected grader names and the `agent_arm_stats` counts.
    """
    limit = case.get("timeoutSeconds")
    timeout = float(limit) if isinstance(limit, (int, float)) else None
    expected = declared_deterministic(graders)
    runs = (case.get("arms") or {}).get("with") or []
    return expected, agent_arm_stats(runs, expected, timeout)


def hold_inconclusive(
    report: JsonDict, samples: tuple[dict[str, JsonDict], ...], gated: list[str]
) -> JsonDict:
    """Invalidate a noise-floor *report* when a gated case holds a refusal or unknown run.

    Returns:
        *report*, or a copy that is invalid and lists the held cases.
    """
    held = sorted({c for s in samples for c in gated if c in s and s[c].get("inconclusive")})
    if not held:
        return report
    reason = f"{len(held)} gated case(s) hold a refusal or unknown run; the floor is inconclusive"
    return {**report, "valid": False, "reason": reason, "inconclusive": held}
