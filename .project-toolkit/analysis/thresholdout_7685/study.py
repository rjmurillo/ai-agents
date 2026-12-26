"""Thresholdout noise-parameter study for ADR-087 Open Requirement 8 (#7685).

Question: is there a noise scale, threshold, and budget that leaves usable
signal at the held-out sizes the optimizer loop produces (4 to 200 tasks)?

The study tunes each arm on one seed and reports it on another. The control arm
is the same mechanism with zero noise and gets as many setting groups, so the gap
between the two is what the noise buys. A second control has zero noise and
shows the proposer one bit, as the ADR-087 controller does. ``sim.py`` holds the
simulator, and ``summary.py`` prints the tables.

Run it from the repository root:
``PYTHONPATH=.project-toolkit/analysis uv run python -m thresholdout_7685.study --output rows.csv``
"""

from __future__ import annotations

import argparse
import csv
import math
import os
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from itertools import starmap
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from thresholdout_7685.sim import (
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
    worst_false_accept,
)

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator, Sequence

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
MAX_TRUE_GAIN = 0.5
TUNE_SEED = 7685
CONFIRM_SEED = 768500
ACCEPT_BARS = (*(step / 40 for step in range(11)), 0.30, 0.40, 0.50, 0.60)
# The second pass tries every task step this close to the best bar.
BAR_REACH = 0.05
SHORTER = 0.8

Row = dict[str, str | float]


class Plan(NamedTuple):
    """The settings of one run."""

    sizes: Sequence[int] = HELD_OUT_SIZES
    true_gain: float = TRUE_GAIN
    horizon: int = HORIZON
    tune_loops: int = 1000
    confirm_loops: int = 10000


class Cell(NamedTuple):
    """One row of the result."""

    plan: Plan
    scorer: str
    held: int
    no_loss: bool


class Tuned(NamedTuple):
    """A setting and its rates on the tuning seed."""

    spec: Spec
    rates: Rates


def _bars(base: Spec) -> list[Spec]:
    return [base._replace(bar=bar) for bar in ACCEPT_BARS]


def theorem_grid(world: World, *, no_loss: bool) -> list[Spec]:
    """Iteration 1: Theorem 25 at tau = 1, the loosest accuracy that means anything.

    Returns:
        The settings to try.
    """
    sigma = theorem25_sigma(1.0, world.horizon, FALSE_ACCEPT_CEILING)
    return _bars(Spec("thresholdout", threshold=0.75, sigma=sigma, budget=1, no_loss=no_loss))


def paper_grid(world: World, *, no_loss: bool) -> list[Spec]:
    """Iteration 2: the paper's experiment values, reading its tau as the noise rate.

    Returns:
        The settings to try.
    """
    budget = min(CAP, world.horizon)
    return _bars(Spec("thresholdout", threshold=0.04, sigma=0.01, budget=budget, no_loss=no_loss))


def _scaled(
    world: World,
    epsilons: Iterable[float],
    widths: Sequence[float],
    budgets: Iterable[int],
    *,
    no_loss: bool,
) -> list[Spec]:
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


def private_grid(world: World, *, no_loss: bool) -> list[Spec]:
    """Iteration 3: noise set by a privacy target, threshold by sampling error.

    Returns:
        The settings to try.
    """
    return _scaled(world, (0.5, 1, 2), (0.0, 0.5, 1.0), (1, CAP), no_loss=no_loss)


def loose_grid(world: World, *, no_loss: bool) -> list[Spec]:
    """Iteration 4: spend privacy freely, up to an epsilon that protects nothing.

    Returns:
        The settings to try.
    """
    widths = (0.0, 0.5, 1.0, 2.0, 4.0)
    return _scaled(world, (5, 20, 100), widths, (1, CAP, world.horizon), no_loss=no_loss)


def reveal_grid(world: World, *, no_loss: bool) -> list[Spec]:
    """Iteration 5: a negative threshold, so nearly every query reads the holdout.

    Returns:
        The settings to try.
    """
    return _scaled(world, (20, 100, 1000), (-2.0, -1.0), (CAP, world.horizon), no_loss=no_loss)


def one_sided_grid(world: World, *, no_loss: bool) -> list[Spec]:
    """Iteration 6: Remark 26, so an unlucky training sample spends no budget.

    Returns:
        The settings to try.
    """
    specs = private_grid(world, no_loss=no_loss) + loose_grid(world, no_loss=no_loss)
    return [spec._replace(one_sided=True) for spec in specs]


ITERATIONS = (
    theorem_grid,
    paper_grid,
    private_grid,
    loose_grid,
    reveal_grid,
    one_sided_grid,
)


def plain_grid(world: World, kind: str, *, no_loss: bool) -> list[Spec]:
    """Compare the held-out mean with the accept bar on every look.

    Returns:
        The settings to try.
    """
    caps = (CAP, world.horizon)
    return [spec for cap in caps for spec in _bars(Spec(kind, cap=cap, no_loss=no_loss))]


def noise_free_grids(world: World, *, no_loss: bool) -> list[list[Spec]]:
    """Control: each grid above with sigma set to zero, plus a plain bar.

    Returns:
        One list of settings per grid.
    """
    silent = [
        [spec._replace(sigma=0.0) for spec in grid(world, no_loss=no_loss)] for grid in ITERATIONS
    ]
    return [*silent, plain_grid(world, "bar", no_loss=no_loss)]


def private_grids(world: World, *, no_loss: bool) -> list[list[Spec]]:
    """Keep the settings of each grid above whose noise gives a small epsilon.

    Returns:
        One list of settings per grid that has any.
    """
    kept = (
        [
            spec
            for spec in grid(world, no_loss=no_loss)
            if pure_epsilon(world.held, spec.sigma, spec.budget) <= PRIVATE_EPSILON
        ]
        for grid in ITERATIONS
    )
    return [specs for specs in kept if specs]


BASE_ARMS = {
    "gate": Spec("gate"),
    "gate_max_p": Spec("gate", max_p=FALSE_ACCEPT_CEILING),
}


def _rank(row: Tuned, ceiling: float) -> tuple[float, float]:
    return -row.rates.power_under(ceiling), row.rates.false_accept


def best_of(rows: Iterable[Tuned]) -> Tuned:
    """Pick the most feasible power. The lower false-accept rate breaks a tie.

    Returns:
        The best row.
    """
    return min(rows, key=lambda row: _rank(row, TUNE_CEILING))


def _finalists(world: World, specs: Iterable[Spec], loops: int) -> Iterator[Tuned]:
    safe = 0
    for spec in specs:
        rates = measure(world, spec, loops=loops, seed=TUNE_SEED, ceiling=TUNE_CEILING)
        yield Tuned(spec, rates)
        safe += rates.false_accept <= TUNE_CEILING
        if safe == FINALISTS:
            return


def tune(world: World, specs: Iterable[Spec], *, loops: int) -> Tuned:
    """Pick the setting with the most feasible power on the tuning seed.

    A short screen orders the settings. Its ceiling is loose, because a short
    run estimates the false-accept rate badly. The full run then goes down that
    order until ``FINALISTS`` settings meet the real ceiling. Stopping after a
    fixed number of tries instead lets unsafe settings fill every place.

    Returns:
        The best setting and its rates.
    """
    short = max(1, loops // SCREEN_SHARE)
    screen = [
        Tuned(spec, measure(world, spec, loops=short, seed=TUNE_SEED, ceiling=SCREEN_CEILING))
        for spec in dict.fromkeys(specs)
    ]
    screen.sort(key=lambda row: _rank(row, SCREEN_CEILING))
    rows = list(_finalists(world, (row.spec for row in screen), loops))
    if min(row.rates.false_accept for row in rows) > TUNE_CEILING:
        # Those rates stop at the first proposer over the ceiling. Only complete
        # rates can say which unsafe setting is the least unsafe.
        full = partial(worst_false_accept, world, loops=loops, seed=TUNE_SEED)
        rows = [Tuned(row.spec, Rates(full(row.spec), 0.0)) for row in rows]
    return best_of(rows)


def nearby(spec: Spec, held: int) -> list[Spec]:
    """List finer settings around one setting.

    A bar halfway between two task steps is the only kind that can change a
    zero-noise verdict. Without these bars, noise looks useful because it fills
    the gaps between coarse bars. A slightly lower limit on looks or on budget
    does the same job, so both arms get it too.

    Returns:
        The settings to try.
    """
    first = max(0, math.floor((spec.bar - BAR_REACH) * held))
    last = math.ceil((spec.bar + BAR_REACH) * held)
    bars = [(step + 0.5) / held for step in range(first, last)]
    if spec.kind == "thresholdout":
        limits = [spec, spec._replace(budget=max(1, round(SHORTER * spec.budget)))]
    else:
        limits = [spec, spec._replace(cap=max(1, round(SHORTER * spec.cap)))]
    return [limit._replace(bar=bar) for limit in limits for bar in bars]


def noise_pays(noisy: float, noise_free: float) -> bool:
    """Apply the frozen adoption rule to two feasible powers.

    Returns:
        True when noise is usable and beats its zero-noise twin by the margin.
    """
    return noisy >= POWER_FLOOR and round(noisy - noise_free, 9) >= IMPROVEMENT_MARGIN


def _outcome(name: str, rates: Rates) -> Row:
    return {
        f"{name}_false_accept": rates.false_accept,
        f"{name}_power": rates.power,
        f"{name}_usable": rates.power_under(FALSE_ACCEPT_CEILING) >= POWER_FLOOR,
    }


def _settings(name: str, spec: Spec, held: int) -> Row:
    # The seed depends on the exact setting, so a rounded one gives other rates.
    return {
        f"{name}_kind": spec.kind,
        f"{name}_cap": spec.cap,
        f"{name}_threshold": spec.threshold,
        f"{name}_sigma": spec.sigma,
        f"{name}_budget": spec.budget,
        f"{name}_accept_bar": spec.bar,
        f"{name}_one_sided": spec.one_sided,
        f"{name}_epsilon": round(pure_epsilon(held, spec.sigma, spec.budget), 2),
    }


def run_cell(cell: Cell) -> Row:
    """Tune every arm on one seed, then measure the winners on the other.

    Returns:
        The rates, the usable flags, and the chosen settings.
    """
    plan, no_loss = cell.plan, cell.no_loss
    world = World(
        cell.held,
        optimize_size(cell.held),
        SCORER_FLIP_RATES[cell.scorer],
        true_gain=plan.true_gain,
        horizon=plan.horizon,
    )

    def tuned(grids: Iterable[list[Spec]]) -> list[Tuned]:
        return [tune(world, specs, loops=plan.tune_loops) for specs in grids]

    def refined(rows: Iterable[Tuned]) -> Spec:
        best = best_of(rows)
        return best_of([best, *tuned([nearby(best.spec, cell.held)])]).spec

    steps = tuned(grid(world, no_loss=no_loss) for grid in ITERATIONS)
    chosen = {
        "thresholdout": refined(steps),
        "private": refined(tuned(private_grids(world, no_loss=no_loss))),
        "noise_free": refined(tuned(noise_free_grids(world, no_loss=no_loss))),
        "one_bit": refined(tuned([plain_grid(world, "one_bit", no_loss=no_loss)])),
    }
    rates = {
        name: measure(world, spec, loops=plan.confirm_loops, seed=CONFIRM_SEED)
        for name, spec in (BASE_ARMS | chosen).items()
    }
    parts = [
        *starmap(_outcome, rates.items()),
        *(_settings(name, spec, cell.held) for name, spec in chosen.items()),
    ]
    return {
        "horizon": plan.horizon,
        "true_gain": plan.true_gain,
        "scorer": cell.scorer,
        "held": cell.held,
        "no_loss_clause": no_loss,
        "noise_pays": noise_pays(
            rates["thresholdout"].power_under(FALSE_ACCEPT_CEILING),
            rates["noise_free"].power_under(FALSE_ACCEPT_CEILING),
        ),
        **{column: value for part in parts for column, value in part.items()},
        **{
            f"tuned_{grid.__name__}": step.rates.power_under(TUNE_CEILING)
            for grid, step in zip(ITERATIONS, steps, strict=True)
        },
    }


def run_study(plan: Plan, *, workers: int | None = None) -> list[Row]:
    """Run every scorer, size, and clause setting.

    Returns:
        One row per cell. ``workers`` does not change the result.
    """
    cells = [
        Cell(plan, scorer, held, no_loss)
        for scorer in SCORER_FLIP_RATES
        for held in plan.sizes
        for no_loss in (True, False)
    ]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(run_cell, cells))


def _parse(argv: Sequence[str] | None) -> argparse.Namespace:
    # Refuse bad input here, because a worker would report it only after a long run.
    defaults = Plan()
    parser = argparse.ArgumentParser(description="Run the ADR-087 Thresholdout study.")
    parser.add_argument("--horizon", type=int, default=defaults.horizon)
    parser.add_argument("--true-gain", type=float, default=defaults.true_gain)
    parser.add_argument("--sizes", type=int, nargs="+", default=list(defaults.sizes))
    parser.add_argument("--tune-loops", type=int, default=defaults.tune_loops)
    parser.add_argument("--confirm-loops", type=int, default=defaults.confirm_loops)
    parser.add_argument("--workers", type=int, default=os.cpu_count())
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    if min(*args.sizes, args.horizon, args.tune_loops, args.confirm_loops, args.workers) < 1:
        parser.error("every count and size must be positive")
    if not 0 < args.true_gain <= MAX_TRUE_GAIN:
        parser.error(f"--true-gain must be in (0, {MAX_TRUE_GAIN}]")
    if not args.output.parent.is_dir():
        parser.error(f"--output needs an existing folder: {args.output.parent}")
    try:
        for held in args.sizes:
            optimize_size(held)
    except ValueError as error:
        parser.error(str(error))
    return args


def main(argv: Sequence[str] | None = None) -> int:
    """Run the study and write one CSV row per cell.

    Returns:
        The process exit code.
    """
    args = _parse(argv)
    plan = Plan(
        sizes=tuple(args.sizes),
        true_gain=args.true_gain,
        horizon=args.horizon,
        tune_loops=args.tune_loops,
        confirm_loops=args.confirm_loops,
    )
    rows = run_study(plan, workers=args.workers)
    with args.output.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
