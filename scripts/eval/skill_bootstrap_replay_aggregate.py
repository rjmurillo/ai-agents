#!/usr/bin/env python3
"""Live test of an aggregate mean-delta gate for the skill-bootstrap replay stage.

The per-case replay gate fails on run noise (evals/skill-bootstrap-replay/README.md,
"Higher-trial escape clause"). This script tests the aggregate gate that README
section "Aggregate gate test" pre-registered. It reuses two rules the repository
already ships and adds none:

- the ADR-057 noise floor, called from skillopt `_skillopt_trust.noise_floor`;
- the stable-case flip and the stable-baseline fraction of `compare_noise_aware`
  (scripts/validation/skill_rewrite_case_stats.py).

It grades rows with the shipped `replay_score.grade`, then reports the gate on
the null rerun and on the candidate, a permutation false-accept rate, simulated
power, a case bootstrap, and day-to-day drift. It calls no model.

Exit codes:
    0 - report written
    2 - bad arguments or input
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter
from importlib import import_module
from pathlib import Path
from typing import TYPE_CHECKING

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(
    0, str(Path(__file__).resolve().parents[2] / "src/claude/skills/skill-bootstrap/scripts")
)
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src/claude/skills/skillopt/scripts"))

import replay_score
import replay_split

from scripts.utils.resampling import sample_stream

if TYPE_CHECKING:
    import random

    from bootstrap_mine import Payload

_skillopt_trust = import_module("_skillopt_trust")

MIN_CASES = 2
Rates = dict[str, float]
Pool = dict[str, list[bool]]

TRIALS = 7
STABLE_FRACTION_NUM = 2  # ceil(m / 2) stable cases, as in compare_noise_aware
FLIP_CEILING = 0.5
LIFTS = (0.0, 0.10, 0.15, 0.20)
ARMS = ("baseline", "null_control", "with_skill")
Graded = dict[tuple[str, str], dict[int, bool]]


def trial_flags(rows: list[Payload], sel: list[str], metric: str) -> Graded:
    """Require the registered trial window for every case and arm before scoring.

    Returns:
        Review outcomes keyed by case, condition and trial.

    Raises:
        ValueError: Any case lacks a complete trial window.
    """
    flags: Graded = {(case, arm): {} for case in sel for arm in ARMS}
    for row in rows:
        key = row["case_id"], row["condition"]
        if key not in flags or row["trial"] not in range(TRIALS):
            continue
        grade = row["grade"] or {}
        if grade.get("valid_review") and not row.get("implicit_trial"):
            flags[key][row["trial"]] = grade[metric]
    for key, trials in flags.items():
        if len(trials) != TRIALS:
            message = f"{key}: expected {TRIALS} valid trials, got {len(trials)}"
            raise ValueError(message)
    return flags


def file_hits(rows: list[Payload], sel: list[str]) -> Payload:
    """Score file matches separately so a wrong class cannot improve the strict verdict.

    Returns:
        File hit rates and their separate paired comparison.
    """
    flags = trial_flags(rows, sel, "file_hit")
    arms = {arm: rates(flags, sel, arm, range(TRIALS)) for arm in ARMS}
    decision = gate(arms["baseline"], arms["null_control"], arms["with_skill"], sel)
    # The null can name the right file with a wrong class: a file hit the strict null misses.
    null = gate(arms["baseline"], arms["null_control"], arms["null_control"], sel)
    _require_clean_null(decision, null, "the file-hit null rerun gave no clean reference")
    return {
        "mean_rate": {arm: _mean(values) for arm, values in arms.items()},
        "with_skill": decision,
    }


def _require_clean_null(decision: Payload, null: Payload, reason: str) -> None:
    # Added after the 2026-12-13 registration (README, 2026-12-20 and 2026-12-22 notes).
    # No archived report had an accept to change.
    if null["verdict"] != "no_transfer" and decision["verdict"] == "accept":
        decision.update(verdict="inconclusive", reasons=[*decision["reasons"], reason])


def rates(
    graded: Graded,
    sel: list[str],
    condition: str,
    trials: range,
) -> Rates:
    """Per-case catch rate over the trial ids in `trials`; a case with no rows is left out.

    Returns:
        Mean success rate for each case with observed trials.
    """
    result: Rates = {}
    for case in sel:
        if (case, condition) not in graded:
            continue
        flags = [v for t, v in graded[case, condition].items() if t in trials]
        if flags:
            result[case] = sum(flags) / len(flags)
    return result


def _floor(base: Rates, null: Rates, sel: list[str]) -> Payload:
    wrap_a = {c: {"fraction": v} for c, v in null.items()}
    wrap_b = {c: {"fraction": v} for c, v in base.items()}
    floor: Payload = _skillopt_trust.noise_floor(wrap_a, wrap_b, sel, sel)
    return floor


def gate(base: Rates, null: Rates, cand: Rates, sel: list[str]) -> Payload:
    """The pre-registered aggregate verdict: accept, regression, no_transfer, or inconclusive.

    Returns:
        The verdict, paired effect, noise floor and stable flips.
    """
    missing = [c for c in sel if c not in base or c not in null or c not in cand]
    if missing:
        return {"verdict": "inconclusive", "reasons": [f"no rows: {', '.join(missing)}"]}
    floor = _floor(base, null, sel)
    if not floor["valid"]:
        return {"verdict": "inconclusive", "reasons": [floor["reason"]]}
    stable = [c for c in sel if not (FLIP_CEILING < base[c] < 1.0)]
    delta = sum(cand[c] - base[c] for c in sel) / len(sel)
    flips = [c for c in sel if base[c] == 1 and cand[c] <= FLIP_CEILING]
    # Summing seventh fractions can put a mathematical tie a few ULPs above the floor.
    beyond = abs(delta) > floor["floor"] and not math.isclose(
        abs(delta), floor["floor"], rel_tol=1e-12
    )
    drop = beyond and delta < 0
    reasons = []
    if len(stable) < max(1, -(-len(sel) // STABLE_FRACTION_NUM)):
        verdict = "inconclusive"
        reasons.append(f"only {len(stable)} of {len(sel)} cases have a stable baseline")
    elif drop or flips:
        verdict = "regression"
        reasons += [f"stable case flips: {c}" for c in flips]
        if drop:
            reasons.append(f"mean drops {-delta:.4f}, above the floor {floor['floor']:.4f}")
    elif beyond:
        verdict = "accept"
    else:
        verdict = "no_transfer"
    return {
        "verdict": verdict,
        "delta": round(delta, 4),
        "floor": round(floor["floor"], 4),
        "s": round(floor["s"], 4),
        "z": round(delta / (floor["s"] / math.sqrt(len(sel))), 3) if floor["s"] else None,
        "stable_cases": len(stable),
        "flips": flips,
        "reasons": reasons,
    }


def permutation(pool: Pool, sel: list[str], iterations: int, rng: random.Random) -> Payload:
    """Split each case's no-skill trials into two equal arms at random; gate one against the other.

    The floor and the delta come from the same pair, as when the candidate is a null rerun.

    Returns:
        Fraction of random partitions producing each verdict.
    """
    counts: Counter[str] = Counter()
    for _ in range(iterations):
        base: Rates = {}
        other: Rates = {}
        for case in sel:
            flags = pool[case][:]
            rng.shuffle(flags)
            half = len(flags) // 2
            base[case] = sum(flags[:half]) / half
            other[case] = sum(flags[half : 2 * half]) / half
        verdict = gate(base, other, other, sel)["verdict"]
        counts[verdict] += 1
    return {k: round(v / iterations, 4) for k, v in sorted(counts.items())}


def lifted(p: Rates, lift: float) -> Rates:
    """Raise each case toward 1.0 in proportion to its headroom so the mean rises by `lift`.

    Returns:
        Adjusted probabilities, capped by the available headroom.

    Raises:
        ValueError: The requested lift exceeds available headroom.
    """
    if lift <= 0:
        return dict(p)
    headroom = math.fsum(1 - v for v in p.values()) / len(p) if p else 0.0
    if lift > headroom and not math.isclose(lift, headroom, rel_tol=1e-12):
        message = f"lift {lift} exceeds the headroom of {headroom:.4f}"
        raise ValueError(message)
    share = min(lift / headroom, 1.0)
    return {c: v + share * (1 - v) for c, v in p.items()}


def _draw(p: Rates, trials: int, rng: random.Random) -> Rates:
    return {c: sum(rng.random() < v for _ in range(trials)) / trials for c, v in p.items()}


def power(
    p: Rates, sel: list[str], lifts: tuple[float, ...], sims: int, rng: random.Random
) -> dict[str, Payload]:
    """Verdict rates for three independent arms of TRIALS draws; lift 0 is the false accept rate.

    Returns:
        Verdict frequencies for feasible lifts and a reason for each unattainable lift.
    """
    out: dict[str, Payload] = {}
    for lift in lifts:
        try:
            target = lifted(p, lift)
        except ValueError as exc:
            out[f"{lift:.2f}"] = {"status": "unattainable", "reason": str(exc)}
            continue
        counts: Counter[str] = Counter()
        for _ in range(sims):
            verdict = gate(
                _draw(p, TRIALS, rng), _draw(p, TRIALS, rng), _draw(target, TRIALS, rng), sel
            )
            counts[verdict["verdict"]] += 1
        out[f"{lift:.2f}"] = {k: round(v / sims, 4) for k, v in sorted(counts.items())}
    return out


def bootstrap(
    base: Rates, cand: Rates, sel: list[str], iterations: int, rng: random.Random
) -> list[float]:
    """95% percentile interval of the mean delta, resampling cases.

    Returns:
        The lower and upper percentile endpoints.
    """
    deltas = sorted(
        sum(cand[c] - base[c] for c in (rng.choice(sel) for _ in sel)) / len(sel)
        for _ in range(iterations)
    )
    return [
        round(deltas[int(0.025 * iterations)], 4),
        round(deltas[int(0.975 * iterations) - 1], 4),
    ]


def _mean(r: Rates) -> float | None:
    return round(sum(r.values()) / len(r), 4) if r else None


def _reviewer_verified(rows: list[Payload], sel: list[str]) -> bool:
    # Only the held-out trial window contributes to this independent report.
    identities = {
        (row.get("model"), row.get("served_model"))
        for row in rows
        if row["case_id"] in sel and row["condition"] in ARMS and row["trial"] in range(TRIALS)
    }
    if len(identities) != 1:
        message = "held-out trials require one consistent model and served_model"
        raise ValueError(message)
    model, served = identities.pop()
    if served and not model:
        message = "served_model without a requested model"
        raise ValueError(message)
    return bool(served)


def _mark_unverified(report: Payload) -> None:
    warning = "No served_model evidence. Reviewer identity is unverified."
    report["warning"] = warning
    for decision in (
        report["with_skill"],
        report["null_as_candidate"],
        report["file_hit"]["with_skill"],
    ):
        if decision["verdict"] != "accept":
            continue
        decision.update(verdict="inconclusive")
        decision["reasons"].append(warning)


def analyse(
    frozen: Payload,
    rows: list[Payload],
    seed: int,
    iterations: int,
) -> Payload:
    sel = list(frozen["splits"]["sel"])
    if iterations < 1 or len(sel) < MIN_CASES or len(set(sel)) != len(sel):
        message = "need positive iterations and at least two distinct held-out cases"
        raise ValueError(message)
    graded = trial_flags(rows, sel, "caught")
    verified = _reviewer_verified(rows, sel)
    window = range(TRIALS)
    base, null, cand = (rates(graded, sel, arm, window) for arm in ARMS)
    pool: Pool = {
        c: [
            v
            for arm in ("baseline", "null_control")
            for t, v in graded[c, arm].items()
            if t in window
        ]
        for c in sel
    }
    pooled = {c: sum(v) / len(v) for c, v in pool.items() if v}
    rng = sample_stream(seed)
    drift = {
        arm: {
            "trials_0_1": _mean(rates(graded, sel, arm, range(2))),
            "trials_2_6": _mean(rates(graded, sel, arm, range(2, TRIALS))),
        }
        for arm in ARMS
    }
    report: Payload = {
        "trials_per_arm": {
            arm: sum(len([t for t in graded[c, arm] if t in window]) for c in sel) for arm in ARMS
        },
        "mean_rate": {
            "baseline": _mean(base),
            "null_control": _mean(null),
            "with_skill": _mean(cand),
        },
        "per_case": {
            c: {"baseline": base.get(c), "null_control": null.get(c), "with_skill": cand.get(c)}
            for c in sel
        },
        "null_as_candidate": gate(base, null, null, sel),
        "with_skill": gate(base, null, cand, sel),
        "file_hit": file_hits(rows, sel),
        "with_skill_bootstrap95": bootstrap(base, cand, sel, iterations, rng),
        "permutation": permutation(pool, sel, iterations, rng),
        "pooled_no_skill_rate": _mean(pooled),
        "power": power(pooled, sel, LIFTS, iterations, rng),
        "drift": drift,
        "seed": seed,
        "iterations": iterations,
    }
    for decision in (report["with_skill"], report["file_hit"]["with_skill"]):
        _require_clean_null(
            decision, report["null_as_candidate"], "the null rerun gave no clean reference"
        )
    if not verified:
        _mark_unverified(report)
    return report


def _read_report_inputs(args: argparse.Namespace) -> Payload:
    raw = json.loads(Path(args.frozen).read_text(encoding="utf-8"))
    frozen = replay_split.load_frozen(raw, args.frozen)
    # The split fingerprint covers the seed and IDs. Case labels carry the assignment.
    labelled = {c["id"] for c in frozen["cases"] if c["split"] == "sel"}
    if labelled != set(frozen["splits"]["sel"]):
        message = "held-out IDs disagree with frozen case labels"
        raise ValueError(message)
    cases = {c["id"]: c for c in frozen["cases"]}
    rows = replay_score.load_results(args.results, cases)
    return analyse(frozen, rows, args.seed, args.iterations)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--frozen", required=True)
    parser.add_argument("--results", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--iterations", type=int, default=10000)
    args = parser.parse_args(argv)
    try:
        report = _read_report_inputs(args)
        if "warning" in report:
            print(report["warning"], file=sys.stderr)
        Path(args.out).write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    except (OSError, ValueError, KeyError, TypeError, replay_score.ConfigError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(
        json.dumps(
            {k: report[k] for k in ("mean_rate", "null_as_candidate", "with_skill")}, indent=2
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
