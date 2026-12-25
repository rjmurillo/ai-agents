"""Thresholdout noise-parameter study for ADR-087 Open Requirement 8 (#7685).

Question: is there a noise scale, threshold, and budget that leaves usable
signal at the held-out sizes the optimizer loop produces (4 to 200 tasks)?

The study tunes each arm on one seed and reports it on another. The control arm
is the same mechanism with zero noise, so the gap between the two is what the
noise buys. A second control has zero noise and shows the proposer one bit, as
the ADR-087 controller does. ``thresholdout_sim_7685.py`` holds the simulator.

Run this file with ``uv run python <file> --output rows.csv``.
"""

from __future__ import annotations

import argparse
import csv
import math
import os
from collections.abc import Iterable, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path

from thresholdout_sim_7685 import (
    CAP,
    HORIZON,
    TRUE_GAIN,
    Rates,
    Spec,
    World,
    measure,
    optimize_size,
    pure_epsilon,
    theorem25_sigma,
)

# Frozen protocol. Changing a value here changes the question, not the answer.
HELD_OUT_SIZES = (4, 8, 12, 20, 40, 80, 120, 200)
SCORER_FLIP_RATES = {"noisy": 5 / 24, "deterministic": 0.0}
FALSE_ACCEPT_CEILING = 0.05
# Tuning uses a stricter ceiling, so picking the best of many noisy estimates
# does not choose a setting that breaks the real ceiling on fresh seeds.
TUNE_CEILING = 0.04
SCREEN_CEILING = 0.08
SCREEN_SHARE = 10
FINALISTS = 24
POWER_FLOOR = 0.50
IMPROVEMENT_MARGIN = 0.02
PRIVATE_EPSILON = 2.0
TUNE_SEED = 7685
CONFIRM_SEED = 768500
ACCEPT_BARS = (*(step / 40 for step in range(11)), 0.30, 0.40, 0.50, 0.60)


def _bars(base: Spec) -> list[Spec]:
    return [replace(base, bar=bar) for bar in ACCEPT_BARS]


def theorem_grid(world: World, no_loss: bool) -> list[Spec]:
    """Iteration 1: Theorem 25 at tau = 1, the loosest accuracy that means anything."""
    sigma = theorem25_sigma(1.0, world.horizon, FALSE_ACCEPT_CEILING)
    return _bars(Spec("thresholdout", threshold=0.75, sigma=sigma, budget=1, no_loss=no_loss))


def paper_grid(world: World, no_loss: bool) -> list[Spec]:
    """Iteration 2: the paper's experiment values, reading its tau as the noise rate."""
    del world
    return _bars(Spec("thresholdout", threshold=0.04, sigma=0.01, budget=CAP, no_loss=no_loss))


def _scaled(
    world: World,
    no_loss: bool,
    epsilons: Iterable[float],
    widths: Iterable[float],
    budgets: Iterable[int],
) -> list[Spec]:
    widths = tuple(widths)
    epsilons = tuple(epsilons)
    return [
        spec
        for budget in budgets
        for epsilon in epsilons
        for width in widths
        for spec in _bars(
            Spec(
                "thresholdout",
                threshold=width / math.sqrt(world.held),
                sigma=2 * budget / (epsilon * world.held),
                budget=budget,
                no_loss=no_loss,
            )
        )
    ]


def private_grid(world: World, no_loss: bool) -> list[Spec]:
    """Iteration 3: noise set by a privacy target, threshold by sampling error."""
    return _scaled(world, no_loss, (0.5, 1, 2), (0.0, 0.5, 1.0), (1, CAP))


def loose_grid(world: World, no_loss: bool) -> list[Spec]:
    """Iteration 4: spend privacy freely, up to an epsilon that protects nothing."""
    return _scaled(world, no_loss, (5, 20, 100), (0.0, 0.5, 1.0, 2.0, 4.0), (1, CAP, world.horizon))


def reveal_grid(world: World, no_loss: bool) -> list[Spec]:
    """Iteration 5: a negative threshold, so nearly every query reads the holdout."""
    return _scaled(world, no_loss, (20, 100, 1000), (-2.0, -1.0), (CAP, world.horizon))


def one_sided_grid(world: World, no_loss: bool) -> list[Spec]:
    """Iteration 6: Remark 26, so an unlucky training sample spends no budget."""
    specs = private_grid(world, no_loss) + loose_grid(world, no_loss)
    return [replace(spec, one_sided=True) for spec in specs]


ITERATIONS = (
    theorem_grid,
    paper_grid,
    private_grid,
    loose_grid,
    reveal_grid,
    one_sided_grid,
)


def plain_grid(world: World, no_loss: bool, kind: str) -> list[Spec]:
    """Compare the held-out mean with the accept bar on every look."""
    caps = (CAP, world.horizon)
    return [s for cap in caps for s in _bars(Spec(kind, cap=cap, no_loss=no_loss))]


def noise_free_grid(world: World, no_loss: bool) -> list[Spec]:
    """Control: every distinct setting above with sigma set to zero, plus a plain bar."""
    silent = {replace(s, sigma=0.0): None for grid in ITERATIONS for s in grid(world, no_loss)}
    return [*silent, *plain_grid(world, no_loss, "bar")]


def private_specs(world: World, no_loss: bool) -> list[Spec]:
    """Every distinct setting above whose noise still gives a small epsilon."""
    pool = {s: None for grid in ITERATIONS for s in grid(world, no_loss)}
    return [s for s in pool if pure_epsilon(world.held, s.sigma, s.budget) <= PRIVATE_EPSILON]


BASE_ARMS = {
    "gate": Spec("gate"),
    "gate_max_p": Spec("gate", max_p=FALSE_ACCEPT_CEILING),
}


def tune(world: World, specs: Sequence[Spec], *, loops: int) -> tuple[Spec, Rates]:
    """Pick the setting with the most feasible power on the tuning seed.

    A short screen orders the settings. Its ceiling is loose, because a short
    run estimates the false-accept rate badly. The full run then goes down that
    order until ``FINALISTS`` settings meet the real ceiling. Stopping after a
    fixed number of tries instead lets unsafe settings fill every place.
    """

    def rank(row: tuple[Spec, Rates], ceiling: float) -> tuple[float, float]:
        return -row[1].power_under(ceiling), row[1].false_accept

    def score(spec: Spec, count: int, ceiling: float) -> tuple[Spec, Rates]:
        return spec, measure(world, spec, loops=count, seed=TUNE_SEED, ceiling=ceiling)

    short = max(1, loops // SCREEN_SHARE)
    screen = [score(spec, short, SCREEN_CEILING) for spec in specs]
    screen.sort(key=lambda row: rank(row, SCREEN_CEILING))
    tried: list[tuple[Spec, Rates]] = []
    safe = 0
    for spec, _ in screen:
        tried.append(score(spec, loops, TUNE_CEILING))
        safe += tried[-1][1].false_accept <= TUNE_CEILING
        if safe == FINALISTS:
            break
    return min(tried, key=lambda row: rank(row, TUNE_CEILING))


def noise_pays(noisy: float, noise_free: float) -> bool:
    """Apply the frozen adoption rule to two feasible powers."""
    return noisy >= POWER_FLOOR and noisy - noise_free >= IMPROVEMENT_MARGIN


def _cell(job: tuple[str, int, bool, float, int, int, int]) -> dict[str, object]:
    """Tune and confirm one cell. Return a flat row."""
    regime, held, no_loss, true_gain, horizon, tune_loops, confirm_loops = job
    world = World(
        held, optimize_size(held), SCORER_FLIP_RATES[regime], true_gain=true_gain, horizon=horizon
    )

    steps = [tune(world, grid(world, no_loss), loops=tune_loops) for grid in ITERATIONS]
    best, _ = max(steps, key=lambda step: step[1].power_under(TUNE_CEILING))
    private, _ = tune(world, private_specs(world, no_loss), loops=tune_loops)
    control, _ = tune(world, noise_free_grid(world, no_loss), loops=tune_loops)
    row: dict[str, object] = {
        "horizon": horizon,
        "true_gain": true_gain,
        "scorer": regime,
        "held": held,
        "no_loss_clause": no_loss,
    }
    one_bit, _ = tune(world, plain_grid(world, no_loss, "one_bit"), loops=tune_loops)
    feasible: dict[str, float] = {}
    arms = BASE_ARMS | {
        "thresholdout": best,
        "private": private,
        "noise_free": control,
        "one_bit": one_bit,
    }
    for name, spec in arms.items():
        rates = measure(world, spec, loops=confirm_loops, seed=CONFIRM_SEED)
        row[f"{name}_false_accept"] = rates.false_accept
        row[f"{name}_power"] = rates.power
        feasible[name] = rates.power_under(FALSE_ACCEPT_CEILING)
        row[f"{name}_usable"] = feasible[name] >= POWER_FLOOR
    row["noise_pays"] = noise_pays(feasible["thresholdout"], feasible["noise_free"])
    for name, spec in (("thresholdout", best), ("private", private)):
        row |= {
            f"{name}_threshold": round(spec.threshold, 4),
            f"{name}_sigma": round(spec.sigma, 5),
            f"{name}_budget": spec.budget,
            f"{name}_accept_bar": spec.bar,
            f"{name}_one_sided": spec.one_sided,
            f"{name}_epsilon": round(pure_epsilon(held, spec.sigma, spec.budget), 2),
        }
    for grid, (_, rates) in zip(ITERATIONS, steps, strict=True):
        row[f"tuned_{grid.__name__}"] = rates.power_under(TUNE_CEILING)
    return row


def run_study(
    *,
    sizes: Sequence[int] = HELD_OUT_SIZES,
    true_gain: float = TRUE_GAIN,
    horizon: int = HORIZON,
    tune_loops: int = 1000,
    confirm_loops: int = 10000,
    workers: int | None = None,
) -> list[dict[str, object]]:
    """Run every regime, size, and clause setting. ``workers`` does not change the result."""
    jobs = [
        (regime, held, no_loss, true_gain, horizon, tune_loops, confirm_loops)
        for regime in SCORER_FLIP_RATES
        for held in sizes
        for no_loss in (True, False)
    ]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(_cell, jobs))


def main(argv: Sequence[str] | None = None) -> int:
    """Run the study and write one CSV row per cell."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--horizon", type=int, default=HORIZON)
    parser.add_argument("--true-gain", type=float, default=TRUE_GAIN)
    parser.add_argument("--sizes", type=int, nargs="+", default=list(HELD_OUT_SIZES))
    parser.add_argument("--tune-loops", type=int, default=1000)
    parser.add_argument("--confirm-loops", type=int, default=10000)
    parser.add_argument("--workers", type=int, default=os.cpu_count())
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    if min(*args.sizes, args.horizon, args.tune_loops, args.confirm_loops, args.workers) < 1:
        parser.error("every count and size must be positive")
    if not 0 < args.true_gain <= 0.5:
        parser.error("--true-gain must be in (0, 0.5]")
    rows = run_study(
        sizes=args.sizes,
        true_gain=args.true_gain,
        horizon=args.horizon,
        tune_loops=args.tune_loops,
        confirm_loops=args.confirm_loops,
        workers=args.workers,
    )
    with args.output.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
