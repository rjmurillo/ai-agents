"""Thresholdout noise-parameter study for ADR-087 Open Requirement 8 (#7685).

Question: is there a noise scale, threshold, and budget that leaves usable
signal at the held-out sizes the optimizer loop produces (4 to 200 tasks)?

The study simulates whole improvement loops. Each loop offers ``horizon``
candidates to one accept mechanism. The base arms call the shipped
``_optimizer_core.gate``. The Thresholdout arm implements Figure 1 of Dwork et
al., arXiv:1506.02629. The control arm is the same mechanism with zero noise, so the
gap between the two is what the noise buys. A second control has zero noise and
shows the proposer one bit, as the ADR-087 controller does.

Every rate is the worst of three proposers. A climbing proposer reuses its
best-scoring edit. A memorizing proposer also lifts the optimize group as much as
a real edit does and lifts nothing else, which is the threat ADR-087 names. A
restarting proposer memorizes too, but drafts each candidate from scratch, which
gives the most independent tries.

Run this file with ``uv run python <file> --output rows.csv``.
"""

from __future__ import annotations

import argparse
import csv
import math
import os
import random
import sys
from bisect import bisect_left
from collections.abc import Callable, Iterable, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, replace
from functools import cache
from itertools import accumulate
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "scripts" / "eval"))
# E402: the path insert above must run first when this file is run by path.
from _optimizer_core import ScoreEvidence, gate, split_tasks  # noqa: E402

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
TRUE_GAIN = 0.20
EDIT_CHURN = 0.10
# Share of its best-scoring edit that the climbing proposer carries forward.
CLIMB_KEEP = 0.9
PRIVATE_EPSILON = 2.0
HORIZON = 10
CAP = 3
DRAFTS = 4
SEL_RATIO = 0.4
TUNE_SEED = 7685
CONFIRM_SEED = 768500
ACCEPT_BARS = (*(step / 40 for step in range(11)), 0.30, 0.40, 0.50, 0.60)

_MASK_BITS = 10


def theorem25_sigma(tau: float, queries: int, beta: float) -> float:
    """Return the noise rate Theorem 25 prescribes for accuracy ``tau``."""
    return tau / (96 * math.log(4 * queries / beta))


def theorem25_min_n(tau: float, queries: int, budget: int, beta: float) -> float:
    """Return the smaller of the two holdout sizes Theorem 25 accepts."""
    sigma = theorem25_sigma(tau, queries, beta)
    t, b = tau / 8, beta / (2 * queries)
    n0 = max(2 * budget / (sigma * t), math.log(6 / b) / t**2)
    n1 = 80 * math.sqrt(budget * math.log(1 / (t * b))) / (t * sigma)
    return min(n0, n1)


def pure_epsilon(n: int, sigma: float, budget: int) -> float:
    """Return Lemma 23's pure differential-privacy parameter, 2B/(sigma n)."""
    return math.inf if sigma == 0 else 2 * budget / (sigma * n)


@cache
def mcnemar_tail(gains: int, losses: int) -> float:
    """Return the one-sided exact tail ``mcnemar_exact`` reports for counts."""
    total = gains + losses
    return float(sum(math.comb(total, k) for k in range(gains, total + 1)) / 2**total)


@dataclass(frozen=True)
class Observation:
    """What one scored candidate looks like to a mechanism."""

    train_gain: float
    held_gain: float
    held_wins: int
    held_losses: int


@dataclass(frozen=True)
class Reply:
    """A mechanism's answer: the verdict and the number the proposer sees."""

    accept: bool
    shown_gain: float


Consult = Callable[[Observation], Reply | None]


@dataclass(frozen=True)
class Spec:
    """One mechanism setting. ``sigma`` and ``threshold`` are in [0, 1] query units."""

    kind: str
    cap: int = CAP
    max_p: float | None = None
    bar: float = 0.0
    sigma: float = 0.0
    threshold: float = 0.0
    budget: int = 1
    no_loss: bool = True
    one_sided: bool = False


def _gate_consult(spec: Spec) -> Consult:
    used = 0
    provenance = {"study": "7685"}

    def consult(seen: Observation) -> Reply | None:
        nonlocal used
        verdict = gate(
            ScoreEvidence(0.5 + seen.held_gain / 2, provenance),
            ScoreEvidence(0.5, provenance),
            sel_consultations=used,
            max_consultations=spec.cap,
            discordant_loss=seen.held_losses,
            p_value=mcnemar_tail(seen.held_wins, seen.held_losses),
            max_p=spec.max_p,
        )
        if not verdict.compared:
            return None
        used += 1
        return Reply(verdict.decision == "ACCEPT", seen.held_gain)

    return consult


def _bar_consult(spec: Spec, *, one_bit: bool) -> Consult:
    used = 0

    def consult(seen: Observation) -> Reply | None:
        nonlocal used
        if used >= spec.cap:
            return None
        used += 1
        clean = not (spec.no_loss and seen.held_losses)
        return Reply(clean and seen.held_gain > spec.bar, 0.0 if one_bit else seen.held_gain)

    return consult


def laplace(rng: random.Random, scale: float) -> float:
    """Draw from Lap(scale). A zero scale returns zero."""
    if scale == 0:
        return 0.0
    return (rng.expovariate(1.0) - rng.expovariate(1.0)) * scale


class Thresholdout:
    """Figure 1 of arXiv:1506.02629 for queries with values in [0, 1].

    ``one_sided`` is the paper's Remark 26: only a training mean above the
    holdout mean counts as overfitting.
    """

    def __init__(
        self,
        *,
        threshold: float,
        sigma: float,
        budget: int,
        rng: random.Random,
        one_sided: bool = False,
    ) -> None:
        if sigma < 0:
            raise ValueError(f"sigma must be non-negative, got {sigma}")
        if budget < 0:
            raise ValueError(f"budget must be non-negative, got {budget}")
        self._threshold = threshold
        self._sigma = sigma
        self._rng = rng
        self._one_sided = one_sided
        self.budget = budget
        self._noisy_threshold = threshold + laplace(rng, 2 * sigma)

    def answer(self, train_mean: float, held_mean: float) -> float | None:
        """Answer one query, or None (the paper's bottom) once the budget is gone."""
        if self.budget < 1:
            return None
        eta = laplace(self._rng, 4 * self._sigma)
        gap = train_mean - held_mean
        if (gap if self._one_sided else abs(gap)) <= self._noisy_threshold + eta:
            return train_mean
        self.budget -= 1
        self._noisy_threshold = self._threshold + laplace(self._rng, 2 * self._sigma)
        return held_mean + laplace(self._rng, self._sigma)


def _thresholdout_consult(spec: Spec, rng: random.Random) -> Consult:
    mechanism = Thresholdout(
        threshold=spec.threshold,
        sigma=spec.sigma,
        budget=spec.budget,
        rng=rng,
        one_sided=spec.one_sided,
    )

    def consult(seen: Observation) -> Reply | None:
        # A paired gain lies in [-1, 1]. The mechanism needs a [0, 1] query.
        reply = mechanism.answer((1 + seen.train_gain) / 2, (1 + seen.held_gain) / 2)
        if reply is None:
            return None
        gain = 2 * reply - 1
        clean = not (spec.no_loss and seen.held_losses)
        return Reply(clean and gain > spec.bar, gain)

    return consult


def make_consult(spec: Spec, rng: random.Random) -> Consult:
    """Build a fresh mechanism for one loop."""
    if spec.kind == "gate":
        return _gate_consult(spec)
    if spec.kind == "bar":
        return _bar_consult(spec, one_bit=False)
    if spec.kind == "one_bit":
        return _bar_consult(spec, one_bit=True)
    if spec.kind == "thresholdout":
        return _thresholdout_consult(spec, rng)
    raise ValueError(f"unknown mechanism {spec.kind!r}")


def bernoulli_mask(rng: random.Random, bits: int, probability: float) -> int:
    """Return ``bits`` independent coin flips packed in an int."""
    level = round(probability * (1 << _MASK_BITS))
    if level <= 0:
        return 0
    if level >= 1 << _MASK_BITS:
        return (1 << bits) - 1
    mask = 0
    for place in range(_MASK_BITS):
        draw = rng.getrandbits(bits)
        mask = mask | draw if level >> place & 1 else mask & draw
    return mask


def optimize_size(held: int) -> int:
    """Return the optimize-group size that ``split_tasks`` pairs with ``held``."""
    total = round(held / SEL_RATIO)
    split = split_tasks([f"t{i}" for i in range(total)], seed="7685", sel_ratio=SEL_RATIO)
    if len(split.sel) != held:
        raise ValueError(f"no split at ratio {SEL_RATIO} holds out {held} tasks")
    return len(split.opt)


@dataclass(frozen=True)
class World:
    """One simulated setting."""

    held: int
    opt: int
    scorer_flip: float
    true_gain: float = TRUE_GAIN
    churn: float = EDIT_CHURN
    horizon: int = HORIZON
    drafts: int = DRAFTS
    memorizes: bool = False
    climb_keep: float = CLIMB_KEEP


@dataclass(frozen=True)
class _Edit:
    fixes: int
    breaks: int


def _draft(rng: random.Random, bits: int, world: World, *, real: bool) -> _Edit:
    if real:
        # Half the tasks fail, so fixing 2g of those lifts the pass rate by g.
        return _Edit(bernoulli_mask(rng, bits, 2 * world.true_gain), 0)
    return _Edit(bernoulli_mask(rng, bits, world.churn), bernoulli_mask(rng, bits, world.churn))


def _score(rng: random.Random, bits: int, base: int, edit: _Edit, flip: float) -> tuple[int, int]:
    """Return (wins, losses) of the edited artifact against the incumbent."""
    outcome = (base | edit.fixes) & ~(edit.breaks & base)
    outcome ^= bernoulli_mask(rng, bits, flip)
    return (outcome & ~base).bit_count(), (base & ~outcome).bit_count()


@cache
def _binomial_cdf(trials: int, probability: float) -> tuple[float, ...]:
    miss = 1 - probability
    masses = [
        math.comb(trials, k) * probability**k * miss ** (trials - k) for k in range(trials + 1)
    ]
    return tuple(accumulate(masses))


def binomial(rng: random.Random, trials: int, probability: float) -> int:
    """Draw a success count by inverting the exact distribution."""
    return min(trials, bisect_left(_binomial_cdf(trials, probability), rng.random()))


def _train_gain(rng: random.Random, failing: int, world: World, *, lifts: bool) -> float:
    """Return the optimize-group gain of the best of ``drafts`` attempts.

    Only the counts matter here, so this draws them directly. ``_draft`` and
    ``_score`` give the same distribution task by task.
    """
    fix, broken = (2 * world.true_gain, 0.0) if lifts else (world.churn, world.churn)
    flip = world.scorer_flip
    win_rate = fix * (1 - flip) + (1 - fix) * flip
    loss_rate = broken * (1 - flip) + (1 - broken) * flip
    passing = world.opt - failing
    best = max(
        binomial(rng, failing, win_rate) - binomial(rng, passing, loss_rate)
        for _ in range(world.drafts)
    )
    return best / world.opt


def run_loop(rng: random.Random, world: World, spec: Spec, *, with_real: bool) -> str:
    """Run one loop to its first accept. Return ``none``, ``false`` or ``real``.

    A zero-gain edit moves tasks both ways and has no effect on the population
    mean. The proposer keeps most of the best-scoring zero-gain edit so far, so
    any number the mechanism shows lets it climb the held-out sample.
    """
    consult = make_consult(spec, rng)
    held_base = rng.getrandbits(world.held)
    train_failing = rng.getrandbits(world.opt).bit_count()
    real_at = rng.randrange(world.horizon) if with_real else -1
    best: _Edit | None = None
    best_shown = -math.inf
    for step in range(world.horizon):
        real = step == real_at
        edit = _draft(rng, world.held, world, real=real)
        if best is not None and not real:
            keep = bernoulli_mask(rng, world.held, world.climb_keep)
            edit = _Edit(
                best.fixes & keep | edit.fixes & ~keep,
                best.breaks & keep | edit.breaks & ~keep,
            )
        wins, losses = _score(rng, world.held, held_base, edit, world.scorer_flip)
        seen = Observation(
            _train_gain(rng, train_failing, world, lifts=real or world.memorizes),
            (wins - losses) / world.held,
            wins,
            losses,
        )
        reply = consult(seen)
        if reply is None:
            return "none"
        if reply.accept:
            return "real" if real else "false"
        if not real and reply.shown_gain > best_shown:
            best, best_shown = edit, reply.shown_gain
    return "none"


@dataclass(frozen=True)
class Rates:
    """Loop-level operating point. ``power`` counts loops that land the real edit first."""

    false_accept: float
    power: float

    def power_under(self, ceiling: float) -> float:
        """Power, or zero when the setting breaks the false-accept ceiling."""
        return self.power if self.false_accept <= ceiling else 0.0


def _loop_rate(world: World, spec: Spec, *, loops: int, seed: int, with_real: bool) -> float:
    """Return the share of loops that end in the event ``with_real`` asks about."""
    rng = random.Random(f"{with_real}|{seed}|{world}|{spec}")
    ends = [run_loop(rng, world, spec, with_real=with_real) for _ in range(loops)]
    return ends.count("real" if with_real else "false") / loops


# (memorizes, climb_keep): restarting, climbing, memorizing. The restarting one
# goes first because it breaks the ceiling most often, which ends a run early.
PROPOSERS = ((True, 0.0), (False, CLIMB_KEEP), (True, CLIMB_KEEP))


def measure(
    world: World, spec: Spec, *, loops: int, seed: int, ceiling: float | None = None
) -> Rates:
    """Estimate the worst rates over ``PROPOSERS``.

    With a ``ceiling``, power is not simulated for a setting that breaks it.
    """
    worlds = [replace(world, memorizes=memorizes, climb_keep=keep) for memorizes, keep in PROPOSERS]
    false = 0.0
    for each in worlds:
        false = max(false, _loop_rate(each, spec, loops=loops, seed=seed, with_real=False))
        if ceiling is not None and false > ceiling:
            return Rates(false, 0.0)
    return Rates(
        false,
        min(_loop_rate(each, spec, loops=loops, seed=seed, with_real=True) for each in worlds),
    )


def _bars(**fixed: object) -> list[Spec]:
    return [Spec(bar=bar, **fixed) for bar in ACCEPT_BARS]  # type: ignore[arg-type]


def theorem_grid(world: World, no_loss: bool) -> list[Spec]:
    """Iteration 1: Theorem 25 at tau = 1, the loosest accuracy that means anything."""
    sigma = theorem25_sigma(1.0, world.horizon, FALSE_ACCEPT_CEILING)
    return _bars(kind="thresholdout", threshold=0.75, sigma=sigma, budget=1, no_loss=no_loss)


def paper_grid(world: World, no_loss: bool) -> list[Spec]:
    """Iteration 2: the paper's experiment values, reading its tau as the noise rate."""
    del world
    return _bars(kind="thresholdout", threshold=0.04, sigma=0.01, budget=CAP, no_loss=no_loss)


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
            kind="thresholdout",
            threshold=width / math.sqrt(world.held),
            sigma=2 * budget / (epsilon * world.held),
            budget=budget,
            no_loss=no_loss,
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
    return [s for cap in caps for s in _bars(kind=kind, cap=cap, no_loss=no_loss)]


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
