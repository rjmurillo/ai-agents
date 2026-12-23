"""Score repeated past-bug reviews against an unchanged reference.

A run has one training trial and seven held-out trials. Use cases as the
independent units. A rerun of the reference estimates the noise floor. The
per-case scorer supplies descriptive statistics, never the promotion verdict.
"""

from __future__ import annotations

import math
import statistics
from collections import Counter
from typing import Any

import replay_score
import replay_split

Payload = dict[str, Any]
Rates = dict[str, float]
TRIALS = replay_score.MODEL_TRIALS
MIN_HOLDOUT = 7
MIN_PAIRED = 2

# Two-sided 95% Student t critical values. Keep in sync with skillopt.
_T = (
    12.7062, 4.3027, 3.1824, 2.7764, 2.5706, 2.4469, 2.3646, 2.3060, 2.2622, 2.2281,
    2.2010, 2.1788, 2.1604, 2.1448, 2.1314, 2.1199, 2.1098, 2.1009, 2.0930, 2.0860,
    2.0796, 2.0739, 2.0687, 2.0639, 2.0595, 2.0555, 2.0518, 2.0484, 2.0452, 2.0423,
)  # fmt: skip


def critical_value(df: int) -> float:
    """Interpolate in reciprocal degrees of freedom past the table.

    Returns:
        The two-sided 95% Student t critical value.
    """
    if df <= len(_T):
        return _T[df - 1]
    last_df, last_value = len(_T), _T[-1]
    for anchor, value in ((40, 2.0211), (60, 2.0003), (120, 1.9799)):
        if df <= anchor:
            fraction = (1 / last_df - 1 / df) / (1 / last_df - 1 / anchor)
            return last_value + fraction * (value - last_value)
        last_df, last_value = anchor, value
    return 1.96 + (last_value - 1.96) * last_df / df


def _flips(base: Rates, candidate: Rates) -> list[str]:
    return [c for c in base if base[c] == 1 and candidate[c] <= replay_score.MAJORITY_THRESHOLD]


def gate(base: Rates, null: Rates, candidate: Rates) -> Payload:
    """Compare paired rates. Equality does not clear the floor.

    Returns:
        The verdict, reasons, and paired statistics when estimable.
    """
    n = len(base)
    if n < MIN_PAIRED or base.keys() != null.keys() or base.keys() != candidate.keys():
        return {"verdict": "inconclusive", "reasons": ["need two or more complete paired cases"]}
    deviation = statistics.stdev(null[c] - base[c] for c in base)
    floor = max(critical_value(n - 1) * deviation / math.sqrt(n), 1 / n)
    delta = statistics.mean(candidate[c] - base[c] for c in base)
    beyond = abs(delta) > floor and not math.isclose(abs(delta), floor, rel_tol=1e-12)
    stable = sum(v <= replay_score.MAJORITY_THRESHOLD or v == 1 for v in base.values())
    flips = _flips(base, candidate)
    reasons = []
    if stable * 2 < n:
        verdict = "inconclusive"
        reasons.append(f"only {stable} of {n} cases have a stable baseline")
    elif flips or (beyond and delta < 0):
        verdict = "regression"
        reasons.extend(f"stable case flips: {c}" for c in flips)
        if beyond and delta < 0:
            reasons.append(f"mean drops {-delta:.4f}, above the floor {floor:.4f}")
    else:
        verdict = "accept" if beyond else "no_transfer"
    return {
        "verdict": verdict,
        "delta": round(delta, 4),
        "floor": round(floor, 4),
        "s": round(deviation, 4),
        "z": round(delta * math.sqrt(n) / deviation, 3) if deviation else None,
        "stable_cases": stable,
        "flips": flips,
        "reasons": reasons,
    }


def _incomplete(rows: list[Payload], splits: dict[str, list[str]], arms: list[str]) -> str:
    """Check the trial grid before computing any rate.

    Returns:
        The first error, or an empty string for a complete grid.
    """
    expected = {
        (case, arm, trial) for case in splits["sel"] for arm in arms for trial in range(TRIALS)
    }
    expected.update(
        (case, arm, 0) for case in splits["train"] for arm in arms if arm != "null_control"
    )
    for row in rows:
        key = row["case_id"], row["condition"], row["trial"]
        if (
            not replay_score.valid_trial(row["trial"])
            or row.get("implicit_trial")
            or key not in expected
        ):
            return f"unexpected or repeated trial {key}"
        if not (row["grade"] or {}).get("valid_review"):
            return f"missing or invalid review for {key}"
        expected.remove(key)
    if expected:
        return f"missing {len(expected)} trials, including {min(expected)}"
    return ""


def _rates(rows: list[Payload], sel: list[str], arms: list[str], metric: str) -> dict[str, Rates]:
    counts = Counter((row["condition"], row["case_id"]) for row in rows if row["grade"][metric])
    return {arm: {case: counts[arm, case] / TRIALS for case in sel} for arm in arms}


def _comparison(rates: dict[str, Rates], reference: str) -> Payload:
    ref, null, candidate = rates[reference], rates["null_control"], rates["with_skill"]
    return {
        "mean_rate": {a: round(statistics.mean(v.values()), 4) for a, v in rates.items()},
        "null_as_candidate": gate(ref, null, null),
        "with_skill": gate(ref, null, candidate),
    }


def _decision(report: Payload) -> tuple[str, str]:
    aggregate = report["aggregate"]
    candidate = aggregate["with_skill"]
    if aggregate["null_as_candidate"]["verdict"] != "no_transfer":
        return "inconclusive", "the unchanged reference did not reproduce within the noise floor"
    if candidate["verdict"] == "regression":
        return "regression", ", ".join(candidate["reasons"])
    if aggregate.get("baseline_flips") or report.get("capability_delta", 1) < 0:
        return "regression", "the update lost catches against the no-skill baseline"
    if "spam_warning" in report["warnings"]:
        return "precision_regression", "finding volume or precision failed the spam check"
    return _transfer(report, candidate["verdict"])


def _transfer(report: Payload, verdict: str) -> tuple[str, str]:
    if report.get("capability_delta") == 0:
        return "no_transfer", "the update ties the no-skill baseline"
    if verdict != "accept":
        if report["train"]["delta"] > 0:
            return (
                "memorized_overfit",
                "training improved but held-out gains did not clear the noise floor",
            )
        return "no_transfer", "held-out gains did not clear the noise floor"
    return "generalized", "held-out catch gain exceeds the noise floor"


def score(
    frozen: Payload, rows: list[Payload], *, reference: str, mode: str, require_min_corpus: bool
) -> tuple[int, Payload]:
    """Score a complete, adequately sized run.

    Returns:
        Exit status and report. Only a generalized result exits zero.

    Raises:
        replay_score.ConfigError: The reference condition is unknown.
    """
    if reference not in replay_score.REFERENCES:
        message = "aggregate reference must be baseline or current_skill"
        raise replay_score.ConfigError(message)
    splits = frozen["splits"]
    sel = splits["sel"]
    report: Payload = {
        "corpus_mode": frozen["corpus_mode"],
        "reference_condition": reference,
        "warnings": [],
        "errors": sum(r["grade"] is None for r in rows),
    }
    if frozen["corpus_mode"] != "gated" or len(frozen["cases"]) < replay_split.GATED_MIN:
        report.update(verdict="inconclusive", reason="aggregate scoring requires a gated corpus")
        report["warnings"].append("below_min_corpus")
        return 1, report
    if len(set(sel)) < MIN_HOLDOUT:
        report.update(verdict="inconclusive", reason=f"need at least {MIN_HOLDOUT} held-out cases")
        report["warnings"].append("below_min_holdout")
        return 1, report
    arms = ["baseline", "with_skill", "null_control"]
    if reference == "current_skill":
        arms.append(reference)
    problem = _incomplete(rows, splits, arms)
    if problem or not splits["train"]:
        report.update(
            verdict="incomplete", reason=problem or "need training and paired holdout cases"
        )
        return 1, report

    _, report = replay_score.score(
        frozen, rows, reference=reference, mode=mode, require_min_corpus=require_min_corpus
    )
    strict = _rates(rows, sel, arms, "caught")
    comparison = _comparison(strict, reference)
    comparison["file_hit"] = _comparison(_rates(rows, sel, arms, "file_hit"), reference)
    comparison["per_case"] = {c: {a: strict[a][c] for a in arms} for c in sel}
    if reference == "current_skill":
        comparison["baseline_flips"] = _flips(strict["baseline"], strict["with_skill"])
    if (
        any(
            row["grade"]["extra_findings"]
            for row in rows
            if row["condition"] == "with_skill" and row["case_id"] in sel
        )
        and "spam_warning" not in report["warnings"]
    ):
        report["warnings"].append("spam_warning")
    report["aggregate"] = comparison
    report["verdict"], report["reason"] = _decision(report)
    return int(report["verdict"] != "generalized"), report
