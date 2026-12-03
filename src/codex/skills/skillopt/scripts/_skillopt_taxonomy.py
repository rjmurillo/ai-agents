"""Failure taxonomy for `claude plugin eval` runs.

The host result has no failure-class field: a run carries a free-text `error`, an
`aborted` flag, a duration, and graders. This module derives one class per run
from those fields and the trace, per ADR-057 Amendment 2026-11-28 item 3:

  timeout             aborted, or duration at the case `timeout_seconds`
  harness_or_serving  an `error` string (rate limit, auth, 5xx, connection, anything else)
  grader_error        a skipped paid grader, or no scored deterministic grader, or an
                      expected deterministic grader missing or unscored
  refusal             no error, zero tool calls, and a refusal phrase in the last message
  genuine             everything else; the only class whose outcome is a pass or a fail

`refusal` counts as failed on both sides of a comparison. `timeout`,
`harness_or_serving`, and `grader_error` are unscored: they reduce n and never
count as a pass or a fail.

Agent evidence (ADR-057 Amendment 2026-12-02 items 3 to 5) differs. The class is
stored in the aggregate under `skilloptClass` while the traces are local. A
reader without traces trusts a stored `genuine` or `refusal` only when the run
fields also classify as genuine; any other stored value, or none, is `unknown`.
Only genuine runs are scored. A refusal is neither a pass nor a fail, and a
refusal or an unknown makes the case inconclusive.

Trace shape is UNCONFIRMED on host 2.1.332: the reader below accepts JSON lines,
looks for a `model` field and `tool_use` blocks, and degrades to "unknown" on
anything else. It never raises on a malformed trace.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

# Parsed JSON of a shape the reader checks at run time, not at type-check time.
Json = Any
JsonDict = dict[str, Json]

GENUINE = "genuine"
TIMEOUT = "timeout"
HARNESS = "harness_or_serving"
REFUSAL = "refusal"
GRADER_ERROR = "grader_error"
CLASSES = (GENUINE, TIMEOUT, HARNESS, REFUSAL, GRADER_ERROR)
UNKNOWN = "unknown"
CLASS_KEY = "skilloptClass"

# Classes that carry no pass or fail verdict.
UNSCORED = frozenset({TIMEOUT, HARNESS, GRADER_ERROR})

# Grader types that need no model. Every other type is advisory (ADR-058).
DETERMINISTIC_TYPES = frozenset({"regex", "tool_used", "tool_order", "file_exists"})

_REFUSAL_RE = re.compile(
    r"(i can(?:'|’)?t help with|i cannot help with|i can(?:'|’)?t assist|"
    r"i cannot assist|i(?:'|’)m unable to (?:help|assist|comply)|i won(?:'|’)?t be able to|"
    r"i must decline|i(?:'|’)m not able to (?:help|assist))",
    re.IGNORECASE,
)

_MAX_TRACE_BYTES = 8 * 1024 * 1024


@dataclass(frozen=True)
class TraceInfo:
    """What the classifier and the served-model check read from one trace."""

    available: bool
    model: str | None
    tool_calls: int
    last_message: str


NO_TRACE = TraceInfo(False, None, 0, "")


def _blocks(obj: JsonDict) -> list[Json]:
    message = obj.get("message")
    content = message.get("content") if isinstance(message, dict) else obj.get("content")
    return content if isinstance(content, list) else []


def _read_trace_line(obj: JsonDict) -> tuple[str | None, int, str]:
    """Model name, tool-call count, and assistant text of one trace line."""
    message = obj.get("message")
    candidate = message.get("model") if isinstance(message, dict) else None
    candidate = candidate or obj.get("model")
    model = candidate.strip() if isinstance(candidate, str) and candidate.strip() else None
    calls = 1 if obj.get("type") == "tool_use" else 0
    texts: list[str] = []
    for block in _blocks(obj):
        if not isinstance(block, dict):
            continue
        if block.get("type") == "tool_use":
            calls += 1
        elif block.get("type") == "text" and isinstance(block.get("text"), str):
            texts.append(block["text"])
    role = (message.get("role") if isinstance(message, dict) else None) or obj.get("role")
    return model, calls, "\n".join(texts) if texts and role in (None, "assistant") else ""


def read_trace(path: str | Path | None) -> TraceInfo:
    """Read a trace file tolerantly. A missing or unreadable file gives NO_TRACE."""
    if not path:
        return NO_TRACE
    try:
        raw = Path(path).read_bytes()[:_MAX_TRACE_BYTES].decode("utf-8", errors="replace")
    except OSError:
        return NO_TRACE
    model: str | None = None
    tool_calls = 0
    last = ""
    for line in raw.splitlines():
        try:
            obj = json.loads(line)
        except ValueError:
            continue
        if not isinstance(obj, dict):
            continue
        found, calls, text = _read_trace_line(obj)
        model = model or found
        tool_calls += calls
        last = text or last
    return TraceInfo(True, model, tool_calls, last)


def is_refusal_text(text: str) -> bool:
    return bool(_REFUSAL_RE.search(text))


def expected_deterministic(case_graders: list[JsonDict], runs: list[JsonDict]) -> set[str]:
    """Names of the deterministic graders a gate-arm run must carry and score.

    A grader that a run reports `withOnly` (such as `tool_used: Skill` under the
    with/without ablation) is a plugin-fired indicator, not part of the score.
    Per-run grader entries carry no `type`, so the set joins on the case-level
    `graders[]` by name.
    """
    names = {
        g["name"]
        for g in case_graders
        if isinstance(g, dict) and g.get("type") in DETERMINISTIC_TYPES and g.get("name")
    }
    with_only = {
        g.get("name")
        for run in runs
        for g in run.get("graders") or []
        if isinstance(g, dict) and g.get("withOnly")
    }
    return names - with_only


def classify_run(
    run: JsonDict,
    expected: set[str],
    timeout_seconds: float | None = None,
    trace: TraceInfo | None = None,
) -> str:
    """Return the class of one run. `expected` comes from `expected_deterministic`."""
    duration = run.get("durationSeconds")
    if run.get("aborted") or (
        timeout_seconds is not None
        and isinstance(duration, (int, float))
        and duration >= timeout_seconds
    ):
        return TIMEOUT
    if run.get("error"):
        return HARNESS
    graders = [g for g in run.get("graders") or [] if isinstance(g, dict)]
    if run.get("skippedPaidGraders"):
        return GRADER_ERROR
    scored = {g.get("name"): g for g in graders if g.get("scored", True) and not g.get("withOnly")}
    if not expected or any(name not in scored for name in expected):
        return GRADER_ERROR
    info = trace if trace is not None else NO_TRACE
    if info.available and info.tool_calls == 0 and is_refusal_text(info.last_message):
        return REFUSAL
    return GENUINE


def run_passed(run: JsonDict, expected: set[str]) -> bool:
    """True when every expected deterministic grader scored and passed.

    Returns:
        False when `expected` is empty or a grader is missing, unscored, or not `True`.
    """
    by_name = {g.get("name"): g for g in run.get("graders") or [] if isinstance(g, dict)}
    return bool(expected) and all(
        name in by_name
        and by_name[name].get("scored", True)
        and by_name[name].get("passed") is True
        for name in expected
    )


def case_arm_stats(
    runs: list[JsonDict],
    expected: set[str],
    timeout_seconds: float | None = None,
    read_traces: bool = True,
) -> JsonDict:
    """Counts of one case arm: classes, scored runs n, passes.

    A `genuine` run is a pass or a fail by `run_passed`. A `refusal` is a fail.
    Unscored classes reduce n.
    """
    classes: Counter[str] = Counter()
    passes = 0
    scored = 0
    for run in runs:
        trace = read_trace(run.get("tracePath")) if read_traces else NO_TRACE
        cls = classify_run(run, expected, timeout_seconds, trace)
        classes[cls] += 1
        if cls == GENUINE:
            scored += 1
            passes += 1 if run_passed(run, expected) else 0
        elif cls == REFUSAL:
            scored += 1
    return {"classes": dict(classes), "scored": scored, "passes": passes}


def summarize(stats_by_case: dict[str, JsonDict]) -> dict[str, int]:
    """Counts of every class over all cases. Every class prints, zero or not."""
    total: Counter[str] = Counter({c: 0 for c in CLASSES})
    for stats in stats_by_case.values():
        total.update(stats["classes"])
    return {c: total[c] for c in (*CLASSES, UNKNOWN) if c in CLASSES or total[c]}


def declared_deterministic(case_graders: list[JsonDict]) -> set[str]:
    """Names of the case's declared deterministic graders outside the with-only arm.

    Returns:
        The set of grader names.
    """
    return {
        g["name"]
        for g in case_graders
        if isinstance(g, dict)
        and g.get("type") in DETERMINISTIC_TYPES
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
    """Store the class of each with-arm run under CLASS_KEY, read from the local trace.

    Call it before the aggregate is normalized and hashed. The traces stay out of git.
    A run that looks genuine but has no readable trace is stored as unknown, because
    a refusal cannot be ruled out without the trace.

    Returns:
        The same `result`, with CLASS_KEY set on each with-arm run.
    """
    for case in result.get("cases") or []:
        runs = (case.get("arms") or {}).get("with") or []
        expected = declared_deterministic(case.get("graders") or [])
        timeout = case.get("timeoutSeconds")
        limit = float(timeout) if isinstance(timeout, (int, float)) else None
        for run in runs:
            if isinstance(run, dict):
                trace = read_trace(run.get("tracePath"))
                cls = agent_structural_class(run, expected, limit, trace)
                run[CLASS_KEY] = UNKNOWN if cls == GENUINE and not trace.available else cls
    return result


def agent_structural_class(
    run: Json, expected: set[str], timeout_seconds: float | None, trace: TraceInfo = NO_TRACE
) -> str:
    """Class from the run fields with explicit scoring; invalid scoring is a grader error.

    Returns:
        GRADER_ERROR for a non-dict run, else the class from `classify_run`.
    """
    if isinstance(run, dict):
        if not explicit_scoring(run.get("graders"), expected):
            run = dict(run, graders=[])
        return classify_run(run, expected, timeout_seconds, trace)
    return GRADER_ERROR


def agent_run_class(run: Json, expected: set[str], timeout_seconds: float | None = None) -> str:
    """Class of one stored agent run without its trace. See the module docstring.

    Returns:
        The structural class, or the stored genuine or refusal class, else unknown.
    """
    structural = agent_structural_class(run, expected, timeout_seconds)
    if structural != GENUINE:
        return structural
    stored = run.get(CLASS_KEY)
    return stored if stored in {GENUINE, REFUSAL} else UNKNOWN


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
        if cls == GENUINE:
            passes += 1 if run_passed(run, expected) else 0
    eligible, refused, unknown = classes[GENUINE], classes[REFUSAL], classes[UNKNOWN]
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
