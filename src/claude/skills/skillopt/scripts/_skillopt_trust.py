"""Trust checks over `claude plugin eval` results (ADR-057 Amendment 2026-11-28 item 5).

All math reads the per-run `graders[]` of the with-skill arm and never the host
`score`. Stdlib only: the Student t critical value comes from a table.

  headline_check     recompute the host aggregate from scored graders, within 1e-9
  case_fractions     per-case deterministic pass fraction in the with-skill arm
  noise_floor        max(t(0.975, df) * s / sqrt(m), 1/m) from two unchanged samples
  mechanism_probe    with-skill must beat the no-skill copy by more than a floor
  oracle_check       the oracle case scores 1.0 and its inverted copy scores 0.0
  served_model       model read from a trace, else `served_model_verified: false`
  spot_check         train baseline failures with the judge explanation and a trace excerpt

Route-only graders are excluded from the probe subset: a `tool_used` grader on
`Skill`, or a grader named `route*` or `forbidden*`. Case-level `graders[]` entries
carry `name` and `type`; the optional `tool` field is read when present.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import _skillopt_taxonomy as taxonomy
from _skillopt_patching import SkillOptError

JsonDict = dict[str, Any]

# Re-exported for callers that read these from this module.
classify_run = taxonomy.classify_run
run_passed = taxonomy.run_passed

HEADLINE_TOLERANCE = 1e-9

# Two-sided t critical values at 0.975, df 1 to 30, then anchor points for larger df.
_T975 = (
    12.7062, 4.3027, 3.1824, 2.7764, 2.5706, 2.4469, 2.3646, 2.3060, 2.2622, 2.2281,
    2.2010, 2.1788, 2.1604, 2.1448, 2.1314, 2.1199, 2.1098, 2.1009, 2.0930, 2.0860,
    2.0796, 2.0739, 2.0687, 2.0639, 2.0595, 2.0555, 2.0518, 2.0484, 2.0452, 2.0423,
)  # fmt: skip
_T975_TAIL = ((40, 2.0211), (60, 2.0003), (120, 1.9799))
_T975_INF = 1.9600


def t_critical(df: int) -> float:
    """t(0.975, df). Linear in 1/df between table anchors above df 30."""
    if df < 1:
        raise SkillOptError("degrees of freedom must be at least 1")
    if df <= 30:
        return _T975[df - 1]
    anchors = ((30, _T975[29]), *_T975_TAIL)
    for (lo, t_lo), (hi, t_hi) in zip(anchors, anchors[1:], strict=False):
        if df <= hi:
            weight = (1 / lo - 1 / df) / (1 / lo - 1 / hi)
            return t_lo + (t_hi - t_lo) * weight
    weight = (1 / 120 - 1 / df) / (1 / 120)
    return _T975_TAIL[-1][1] + (_T975_INF - _T975_TAIL[-1][1]) * weight


# --------------------------------------------------------------------------- #
# Headline
# --------------------------------------------------------------------------- #
def _run_score(run: JsonDict) -> float | None:
    scored = [
        g
        for g in run.get("graders") or []
        if isinstance(g, dict) and g.get("scored", True) and not g.get("withOnly")
    ]
    weight = sum(float(g.get("weight", 1)) for g in scored)
    if weight <= 0:
        return None
    return sum(float(g.get("weight", 1)) for g in scored if g.get("passed") is True) / weight


def headline_check(result: JsonDict) -> JsonDict:
    """Recompute case and overall scores from `graders[]`; list every mismatch.

    Covers the with-skill arm over all scored graders by weight (the host headline).
    The gate scores deterministic graders separately in `case_fractions`.
    """
    mismatches: list[str] = []
    case_scores: list[float] = []
    for case in result.get("cases") or []:
        runs = (case.get("arms") or {}).get("with") or []
        scores = [s for s in (_run_score(run) for run in runs) if s is not None]
        if not scores:
            continue
        mean = sum(scores) / len(scores)
        case_scores.append(mean)
        reported = (case.get("aggregates") or {}).get("score")
        if not isinstance(reported, (int, float)) or abs(reported - mean) > HEADLINE_TOLERANCE:
            mismatches.append(f"case {case.get('name')}: reported {reported!r}, recomputed {mean}")
    overall = sum(case_scores) / len(case_scores) if case_scores else 0.0
    reported_overall = (result.get("aggregates") or {}).get("overallScore")
    if (
        not isinstance(reported_overall, (int, float))
        or abs(reported_overall - overall) > HEADLINE_TOLERANCE
    ):
        mismatches.append(f"overall: reported {reported_overall!r}, recomputed {overall}")
    return {"ok": not mismatches, "recomputed_overall": overall, "mismatches": mismatches}


# --------------------------------------------------------------------------- #
# Per-case fractions and noise floor
# --------------------------------------------------------------------------- #
def case_fractions(
    result: JsonDict,
    timeout_by_case: dict[str, float] | None = None,
    *,
    agent: bool = False,
) -> dict[str, JsonDict]:
    """Per case in the with-skill arm: deterministic pass fraction, scored n, class counts.

    `fraction` is None when no run was scored: the case has no valid sample.
    A refusal counts as a failed scored run. Unscored classes reduce n.

    With `agent`, the stats come from `taxonomy.agent_arm_stats`, the rules the repository gate
    applies: declared graders, stored classes, the case `timeoutSeconds`, genuine runs only.
    """
    out: dict[str, JsonDict] = {}
    for case in result.get("cases") or []:
        name = str(case.get("name"))
        runs = (case.get("arms") or {}).get("with") or []
        if agent:
            expected = taxonomy.declared_deterministic(case.get("graders") or [])
            limit = case.get("timeoutSeconds")
            timeout = float(limit) if isinstance(limit, (int, float)) else None
            stats = taxonomy.agent_arm_stats(runs, expected, timeout)
        else:
            expected = taxonomy.expected_deterministic(case.get("graders") or [], runs)
            timeout = (timeout_by_case or {}).get(name)
            stats = taxonomy.case_arm_stats(runs, expected, timeout)
        stats["expected"] = sorted(expected)
        stats["fraction"] = stats["passes"] / stats["scored"] if stats["scored"] else None
        out[name] = stats
    return out


def _mean(values: list[float]) -> float:
    return sum(values) / len(values)


def noise_floor(
    sample_a: dict[str, JsonDict],
    sample_b: dict[str, JsonDict],
    gated: list[str],
    sel: list[str],
) -> JsonDict:
    """Noise floor from two unchanged-baseline samples (ADR-057 item 5).

    `d` is the per-case paired difference over gated train and sel cases with a
    valid fraction in both samples. `s` is its sample standard deviation, `m` the
    gated sel count, and `df` the pooled case count minus one. The floor is
    `max(t * s / sqrt(m), 1/m)`. Fewer than two valid pairs refuses improvement.
    """
    sel_set = set(sel)
    m = len([c for c in gated if c in sel_set])
    diffs = []
    for case in gated:
        a, b = sample_a.get(case, {}).get("fraction"), sample_b.get(case, {}).get("fraction")
        if a is not None and b is not None:
            diffs.append(a - b)
    if m < 1 or len(diffs) < 2:
        return {
            "valid": False,
            "reason": f"{len(diffs)} valid pair(s) and {m} gated sel case(s); improvement refused",
            "pairs": len(diffs),
            "m": m,
        }
    mean_d = _mean(diffs)
    s = math.sqrt(sum((d - mean_d) ** 2 for d in diffs) / (len(diffs) - 1))
    df = len(diffs) - 1
    t = t_critical(df)
    floor = max(t * s / math.sqrt(m), 1 / m)
    return {"valid": True, "floor": floor, "s": s, "m": m, "df": df, "t": t, "pairs": len(diffs)}


def agent_floor(
    sample_a: dict[str, JsonDict],
    sample_b: dict[str, JsonDict],
    gated: list[str],
    sel: list[str],
) -> JsonDict:
    """`noise_floor` over agent stats; a refusal or unknown in a gated case refuses the floor.

    Returns:
        The `noise_floor` report, invalid and listing the held cases when any case is inconclusive.
    """
    report = noise_floor(sample_a, sample_b, gated, sel)
    held = sorted(
        {c for s in (sample_a, sample_b) for c in gated if c in s and s[c].get("inconclusive")}
    )
    if held:
        reason = (
            f"{len(held)} gated case(s) hold a refusal or unknown run; the floor is inconclusive"
        )
        report = {**report, "valid": False, "reason": reason, "inconclusive": held}
    return report


def mean_fraction(sample: dict[str, JsonDict], cases: list[str]) -> float | None:
    values = [sample[c]["fraction"] for c in cases if sample.get(c, {}).get("fraction") is not None]
    return _mean(values) if values else None


def improvement_kept(gain: float, floor: JsonDict) -> bool:
    """A gain counts only when strictly above a valid floor. Ordinary regression checks skip this."""
    return bool(floor.get("valid")) and gain > float(floor["floor"])


# --------------------------------------------------------------------------- #
# Mechanism probe, oracle, served model, spot-check
# --------------------------------------------------------------------------- #
def route_only(grader: JsonDict) -> bool:
    name = str(grader.get("name") or "")
    return (grader.get("type") == "tool_used" and grader.get("tool") == "Skill") or name.startswith(
        ("route", "forbidden")
    )


def probe_subset(result: JsonDict, gated: list[str]) -> list[str]:
    """Gated cases that keep at least one non-route deterministic grader."""
    keep = []
    for case in result.get("cases") or []:
        if str(case.get("name")) not in gated:
            continue
        if any(
            g.get("type") in taxonomy.DETERMINISTIC_TYPES and not route_only(g)
            for g in case.get("graders") or []
            if isinstance(g, dict)
        ):
            keep.append(str(case.get("name")))
    return keep


def subset_fractions(
    result: JsonDict, subset: list[str], *, agent: bool = False
) -> dict[str, JsonDict]:
    """Like `case_fractions`, but over the non-route deterministic graders only.

    With `agent`, the stats come from `taxonomy.agent_arm_stats`, as in `case_fractions`.
    """
    out: dict[str, JsonDict] = {}
    for case in result.get("cases") or []:
        name = str(case.get("name"))
        if name not in subset:
            continue
        graders = [g for g in case.get("graders") or [] if isinstance(g, dict)]
        graders = [g for g in graders if not route_only(g)]
        runs = (case.get("arms") or {}).get("with") or []
        if agent:
            limit = case.get("timeoutSeconds")
            timeout = float(limit) if isinstance(limit, (int, float)) else None
            expected = taxonomy.declared_deterministic(graders)
            stats = taxonomy.agent_arm_stats(runs, expected, timeout)
        else:
            expected = taxonomy.expected_deterministic(graders, runs)
            stats = taxonomy.case_arm_stats(runs, expected)
        stats["fraction"] = stats["passes"] / stats["scored"] if stats["scored"] else None
        out[name] = stats
    return out


def mechanism_probe(
    baseline_a: JsonDict,
    baseline_b: JsonDict,
    probe: JsonDict,
    gated: list[str],
    *,
    agent: bool = False,
) -> JsonDict:
    """With-skill must beat the no-skill scratch copy by more than a subset floor.

    `baseline_a` and `baseline_b` are two unchanged-baseline results; `probe` is
    the result against the scratch plugin without the skill. All three score the
    same frozen subset, which excludes route and forbidden-route graders. An empty
    subset or fewer than two valid pairs refuses the probe. With `agent`, the agent
    scoring rules apply, and a refusal or unknown run in any of the three refuses it.
    """
    subset = probe_subset(baseline_a, gated)
    if not subset:
        return {"passed": False, "refused": True, "reason": "empty non-route subset"}
    a, b, p = (subset_fractions(r, subset, agent=agent) for r in (baseline_a, baseline_b, probe))
    both = [c for c in subset if a.get(c, {}).get("fraction") is not None
            and p.get(c, {}).get("fraction") is not None]  # fmt: skip
    floor = agent_floor(a, b, subset, subset) if agent else noise_floor(a, b, subset, subset)
    held = sorted(c for c in subset if c in p and p[c].get("inconclusive"))
    if held:
        floor = {**floor, "valid": False, "reason": f"{len(held)} probe case(s) are inconclusive"}
    if not floor["valid"] or not both:
        return {
            "passed": False,
            "refused": True,
            "reason": floor.get("reason", "no case scored in both arms"),
        }
    drop = _mean([a[c]["fraction"] for c in both]) - _mean([p[c]["fraction"] for c in both])
    return {
        "passed": drop > floor["floor"],
        "refused": False,
        "drop": drop,
        "floor": floor["floor"],
        "subset": subset,
    }


def oracle_check(oracle_result: JsonDict, known_bad_result: JsonDict) -> JsonDict:
    """Oracle must score 1.0 and its inverted copy 0.0 on the recomputed with-arm score."""

    def score(result: JsonDict) -> float | None:
        values = [
            s
            for case in result.get("cases") or []
            for run in (case.get("arms") or {}).get("with") or []
            if (s := _run_score(run)) is not None
        ]
        return _mean(values) if values else None

    oracle, bad = score(oracle_result), score(known_bad_result)
    ok = oracle is not None and bad is not None and oracle == 1.0 and bad == 0.0
    return {"ok": ok, "oracle": oracle, "known_bad": bad}


def served_model(result: JsonDict, pinned_model: str | None) -> JsonDict:
    """Read the model from traces; otherwise fall back to the pin, unverified.

    A trace with no model field is the expected case on host 2.1.332. The pass is
    then recorded with `served_model_verified: false` and never reported verified.
    """
    seen: set[str] = set()
    for case in result.get("cases") or []:
        for run in (case.get("arms") or {}).get("with") or []:
            info = taxonomy.read_trace(run.get("tracePath"))
            if info.model:
                seen.add(info.model)
    if len(seen) == 1:
        model = next(iter(seen))
        return {"served_model": model, "served_model_verified": True, "models": [model]}
    return {
        "served_model": pinned_model,
        "served_model_verified": False,
        "models": sorted(seen),
        "note": "mixed models in traces" if seen else "no model field in traces",
    }


def spot_check(
    result: JsonDict, train: list[str], limit: int = 5, excerpt: int = 400
) -> list[dict[str, str]]:
    """Up to `limit` train failures with the judge explanation beside a trace excerpt.

    Output only, for a human read. It never decides anything and never reads sel.
    """
    train_set = set(train)
    rows: list[dict[str, str]] = []
    for case in result.get("cases") or []:
        name = str(case.get("name"))
        if name not in train_set:
            continue
        for run in (case.get("arms") or {}).get("with") or []:
            failed = [
                g
                for g in run.get("graders") or []
                if isinstance(g, dict) and g.get("passed") is False
            ]
            if not failed or len(rows) >= limit:
                continue
            info = taxonomy.read_trace(run.get("tracePath"))
            rows.append(
                {
                    "case": name,
                    "grader": str(failed[0].get("name")),
                    "explanation": str(failed[0].get("explanation") or ""),
                    "trace_excerpt": info.last_message[:excerpt]
                    if info is not taxonomy.NO_TRACE
                    else "",
                }
            )
    return rows


def unscored_share(stats: dict[str, JsonDict]) -> float:
    """Share of runs in an unscored class. A high share means the pass proves little."""
    total = sum(sum(s["classes"].values()) for s in stats.values())
    bad = sum(n for s in stats.values() for c, n in s["classes"].items() if c in taxonomy.UNSCORED)
    return bad / total if total else 0.0


__all__ = [
    "HEADLINE_TOLERANCE",
    "case_fractions",
    "classify_run",
    "headline_check",
    "improvement_kept",
    "mean_fraction",
    "mechanism_probe",
    "noise_floor",
    "oracle_check",
    "run_passed",
    "served_model",
    "spot_check",
    "t_critical",
]


def read_json_file(path: str | Path) -> JsonDict:
    import json

    value = json.loads(Path(path).read_bytes().decode("utf-8"))
    if not isinstance(value, dict):
        raise SkillOptError(f"{path} must hold a JSON object")
    return value
