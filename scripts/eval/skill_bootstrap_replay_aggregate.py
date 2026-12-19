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
import random
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
for _path in (
    ROOT / "src" / "claude" / "skills" / "skill-bootstrap" / "scripts",
    ROOT / "src" / "claude" / "skills" / "skillopt" / "scripts",
):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

import replay_score  # noqa: E402
import replay_split  # noqa: E402
from _skillopt_trust import noise_floor  # noqa: E402

Rates = dict[str, float]
Pool = dict[str, list[bool]]

TRIALS = 7
STABLE_FRACTION_NUM = 2  # ceil(m / 2) stable cases, as in compare_noise_aware
FLIP_CEILING = 0.5
LIFTS = (0.0, 0.10, 0.15, 0.20)
ARMS = ("baseline", "null_control", "with_skill")
Graded = dict[tuple[str, str], dict[int, bool]]


def trial_flags(rows: list[dict[str, Any]], sel: list[str], metric: str) -> Graded:
    """Require the registered trial window for every case and arm before scoring."""
    flags: Graded = {(case, arm): {} for case in sel for arm in ARMS}
    for row in rows:
        key = row["case_id"], row["condition"]
        if key in flags and row["grade"] is not None and row["trial"] in range(TRIALS):
            flags[key][row["trial"]] = row["grade"][metric]
    for key, trials in flags.items():
        if len(trials) != TRIALS:
            raise ValueError(f"{key}: expected {TRIALS} valid trials, got {len(trials)}")
    return flags


def file_hits(rows: list[dict[str, Any]], sel: list[str]) -> dict[str, Any]:
    """Score file matches separately so a wrong class cannot improve the strict verdict."""
    flags = trial_flags(rows, sel, "file_hit")
    arms = {arm: rates(flags, sel, arm, range(TRIALS)) for arm in ARMS}
    return {
        "mean_rate": {arm: _mean(values) for arm, values in arms.items()},
        "with_skill": gate(arms["baseline"], arms["null_control"], arms["with_skill"], sel),
    }


def rates(
    graded: Graded,
    sel: list[str],
    condition: str,
    trials: range,
) -> Rates:
    """Per-case catch rate over the trial ids in `trials`; a case with no rows is left out."""
    result: Rates = {}
    for case in sel:
        flags = [v for t, v in graded.get((case, condition), {}).items() if t in trials]
        if flags:
            result[case] = sum(flags) / len(flags)
    return result


def _floor(base: Rates, null: Rates, sel: list[str]) -> dict[str, Any]:
    wrap_a = {c: {"fraction": v} for c, v in null.items()}
    wrap_b = {c: {"fraction": v} for c, v in base.items()}
    floor: dict[str, Any] = noise_floor(wrap_a, wrap_b, sel, sel)
    return floor


def gate(base: Rates, null: Rates, cand: Rates, sel: list[str]) -> dict[str, Any]:
    """The pre-registered aggregate verdict: accept, regression, no_transfer, or inconclusive."""
    missing = [c for c in sel if c not in base or c not in null or c not in cand]
    if missing:
        return {"verdict": "inconclusive", "reasons": [f"no rows: {', '.join(missing)}"]}
    floor = _floor(base, null, sel)
    if not floor["valid"]:
        return {"verdict": "inconclusive", "reasons": [floor["reason"]]}
    stable = [c for c in sel if not (FLIP_CEILING < base[c] < 1.0)]
    delta = sum(cand[c] - base[c] for c in sel) / len(sel)
    flips = [c for c in sel if base[c] == 1.0 and cand[c] <= FLIP_CEILING]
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


def permutation(pool: Pool, sel: list[str], iterations: int, rng: random.Random) -> dict[str, Any]:
    """Split each case's no-skill trials into two equal arms at random; gate one against the other.

    The floor and the delta come from the same pair, as when the candidate is a null rerun.
    """
    counts: dict[str, int] = {}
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
        counts[verdict] = counts.get(verdict, 0) + 1
    return {k: round(v / iterations, 4) for k, v in sorted(counts.items())}


def lifted(p: Rates, lift: float) -> Rates:
    """Raise each case toward 1.0 in proportion to its headroom so the mean rises by `lift`."""
    headroom = sum(1 - v for v in p.values())
    if lift <= 0 or headroom == 0:
        return dict(p)
    share = lift * len(p) / headroom
    if share > 1:
        raise ValueError(f"lift {lift} exceeds the headroom of {headroom / len(p):.4f}")
    return {c: v + share * (1 - v) for c, v in p.items()}


def _draw(p: Rates, trials: int, rng: random.Random) -> Rates:
    return {c: sum(rng.random() < v for _ in range(trials)) / trials for c, v in p.items()}


def power(
    p: Rates, sel: list[str], lifts: tuple[float, ...], sims: int, rng: random.Random
) -> dict[str, dict[str, float]]:
    """Verdict rates for three independent arms of TRIALS draws; lift 0 is the false accept rate."""
    out: dict[str, dict[str, float]] = {}
    for lift in lifts:
        target = lifted(p, lift)
        counts: dict[str, int] = {}
        for _ in range(sims):
            verdict = gate(
                _draw(p, TRIALS, rng), _draw(p, TRIALS, rng), _draw(target, TRIALS, rng), sel
            )
            counts[verdict["verdict"]] = counts.get(verdict["verdict"], 0) + 1
        out[f"{lift:.2f}"] = {k: round(v / sims, 4) for k, v in sorted(counts.items())}
    return out


def bootstrap(
    base: Rates, cand: Rates, sel: list[str], iterations: int, rng: random.Random
) -> list[float]:
    """95% percentile interval of the mean delta, resampling cases."""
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


def analyse(
    frozen: dict[str, Any], rows: list[dict[str, Any]], seed: int, iterations: int
) -> dict[str, Any]:
    sel = list(frozen["splits"]["sel"])
    if iterations < 1 or len(sel) < 2 or len(set(sel)) != len(sel):
        raise ValueError("need positive iterations and at least two distinct held-out cases")
    graded = trial_flags(rows, sel, "caught")
    window = range(TRIALS)
    base, null, cand = (rates(graded, sel, arm, window) for arm in ARMS)
    pool: Pool = {
        c: [
            v
            for arm in ("baseline", "null_control")
            for t, v in graded.get((c, arm), {}).items()
            if t in window
        ]
        for c in sel
    }
    pooled = {c: sum(v) / len(v) for c, v in pool.items() if v}
    rng = random.Random(seed)
    drift = {
        arm: {
            "trials_0_1": _mean(rates(graded, sel, arm, range(2))),
            "trials_2_6": _mean(rates(graded, sel, arm, range(2, TRIALS))),
        }
        for arm in ARMS
    }
    return {
        "trials_per_arm": {
            arm: sum(len([t for t in graded.get((c, arm), {}) if t in window]) for c in sel)
            for arm in ARMS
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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--frozen", required=True)
    parser.add_argument("--results", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--iterations", type=int, default=10000)
    args = parser.parse_args(argv)
    try:
        raw = json.loads(Path(args.frozen).read_text(encoding="utf-8"))
        frozen = replay_split.load_frozen(raw, args.frozen)
        # The split fingerprint covers the seed and IDs. Case labels carry the assignment.
        labelled = {c["id"] for c in frozen["cases"] if c["split"] == "sel"}
        if labelled != set(frozen["splits"]["sel"]):
            raise ValueError("held-out IDs disagree with frozen case labels")
        cases = {c["id"]: c for c in frozen["cases"]}
        rows = replay_score.load_results(args.results, cases)
        report = analyse(frozen, rows, args.seed, args.iterations)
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
