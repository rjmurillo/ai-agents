"""Thresholdout noise-parameter study for ADR-087 Open Requirement 8 (#7685).

Question: is there a noise scale, threshold, and budget that leaves usable
signal at the held-out sizes the optimizer loop produces (4 to 200 tasks)?

The study simulates whole improvement loops. Each loop offers ``horizon``
candidates to one accept mechanism. The base arms call the shipped
``_optimizer_core.gate``. The Thresholdout arm implements Figure 1 of Dwork et
al., arXiv:1506.02629. Noise-free arms with the same accept bar show whether the
noise is what helps.

Run: uv run python .project-toolkit/analysis/7685-thresholdout-noise-parameter-study.py
"""

from __future__ import annotations

import argparse
import json
import math
import os
import random
import sys
from collections.abc import Callable, Iterable, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass
from functools import cache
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
POWER_FLOOR = 0.50
IMPROVEMENT_MARGIN = 0.02
TRUE_GAIN = 0.20
EDIT_CHURN = 0.10
HORIZON = 10
CAP = 3
DRAFTS = 4
SEL_RATIO = 0.4
TUNE_SEED = 7685
CONFIRM_SEED = 768500
ACCEPT_BARS = (0.0, 0.05, 0.10, 0.15, 0.20, 0.25, 0.30, 0.40, 0.50, 0.60)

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


def _bar_consult(spec: Spec) -> Consult:
    used = 0

    def consult(seen: Observation) -> Reply | None:
        nonlocal used
        if used >= spec.cap:
            return None
        used += 1
        clean = not (spec.no_loss and seen.held_losses)
        return Reply(clean and seen.held_gain > spec.bar, seen.held_gain)

    return consult


def laplace(rng: random.Random, scale: float) -> float:
    """Draw from Lap(scale). A zero scale returns zero."""
    if scale == 0:
        return 0.0
    return (rng.expovariate(1.0) - rng.expovariate(1.0)) * scale


class Thresholdout:
    """Figure 1 of arXiv:1506.02629 for queries with values in [0, 1]."""

    def __init__(self, *, threshold: float, sigma: float, budget: int, rng: random.Random) -> None:
        if sigma < 0:
            raise ValueError(f"sigma must be non-negative, got {sigma}")
        if budget < 0:
            raise ValueError(f"budget must be non-negative, got {budget}")
        self._threshold = threshold
        self._sigma = sigma
        self._rng = rng
        self.budget = budget
        self._noisy_threshold = threshold + laplace(rng, 2 * sigma)

    def answer(self, train_mean: float, held_mean: float) -> float | None:
        """Answer one query, or None (the paper's bottom) once the budget is gone."""
        if self.budget < 1:
            return None
        eta = laplace(self._rng, 4 * self._sigma)
        if abs(held_mean - train_mean) <= self._noisy_threshold + eta:
            return train_mean
        self.budget -= 1
        self._noisy_threshold = self._threshold + laplace(self._rng, 2 * self._sigma)
        return held_mean + laplace(self._rng, self._sigma)


def _thresholdout_consult(spec: Spec, rng: random.Random) -> Consult:
    mechanism = Thresholdout(
        threshold=spec.threshold, sigma=spec.sigma, budget=spec.budget, rng=rng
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
        return _bar_consult(spec)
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


def _train_gain(rng: random.Random, base: int, world: World, *, real: bool) -> float:
    """Return the optimize-group gain of the best of ``drafts`` attempts."""
    best = -world.opt
    for _ in range(world.drafts):
        edit = _draft(rng, world.opt, world, real=real)
        wins, losses = _score(rng, world.opt, base, edit, world.scorer_flip)
        best = max(best, wins - losses)
    return best / world.opt


def run_loop(rng: random.Random, world: World, spec: Spec, *, with_real: bool) -> str:
    """Run one loop to its first accept. Return ``none``, ``false`` or ``real``.

    A zero-gain edit moves tasks both ways and has no effect on the population
    mean. The proposer keeps half of the best-scoring zero-gain edit so far, so
    any number the mechanism shows lets it climb the held-out sample.
    """
    consult = make_consult(spec, rng)
    held_base = bernoulli_mask(rng, world.held, 0.5)
    train_base = bernoulli_mask(rng, world.opt, 0.5)
    real_at = rng.randrange(world.horizon) if with_real else -1
    best: _Edit | None = None
    best_shown = -math.inf
    for step in range(world.horizon):
        real = step == real_at
        edit = _draft(rng, world.held, world, real=real)
        if best is not None and not real:
            keep = rng.getrandbits(world.held)
            edit = _Edit(
                best.fixes & keep | edit.fixes & ~keep,
                best.breaks & keep | edit.breaks & ~keep,
            )
        wins, losses = _score(rng, world.held, held_base, edit, world.scorer_flip)
        seen = Observation(
            _train_gain(rng, train_base, world, real=real),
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


def measure(world: World, spec: Spec, *, loops: int, seed: int) -> Rates:
    """Estimate both rates. Each uses ``loops`` independent loops."""
    key = f"{seed}|{world}|{spec}"
    null, live = random.Random(f"null|{key}"), random.Random(f"live|{key}")
    false = sum(run_loop(null, world, spec, with_real=False) != "none" for _ in range(loops))
    hits = sum(run_loop(live, world, spec, with_real=True) == "real" for _ in range(loops))
    return Rates(false / loops, hits / loops)


def _bars(**fixed: object) -> list[Spec]:
    return [Spec(bar=bar, **fixed) for bar in ACCEPT_BARS]  # type: ignore[arg-type]


def theorem_grid(n: int, no_loss: bool) -> list[Spec]:
    """Iteration 1: Theorem 25 at tau = 1, the loosest accuracy that means anything."""
    del n
    sigma = theorem25_sigma(1.0, HORIZON, FALSE_ACCEPT_CEILING)
    return _bars(kind="thresholdout", threshold=0.75, sigma=sigma, budget=1, no_loss=no_loss)


def paper_grid(n: int, no_loss: bool) -> list[Spec]:
    """Iteration 2: the paper's experiment values, reading its tau as the noise rate."""
    del n
    return _bars(kind="thresholdout", threshold=0.04, sigma=0.01, budget=CAP, no_loss=no_loss)


def _scaled(
    n: int,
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
            threshold=width / math.sqrt(n),
            sigma=2 * budget / (epsilon * n),
            budget=budget,
            no_loss=no_loss,
        )
    ]


def private_grid(n: int, no_loss: bool) -> list[Spec]:
    """Iteration 3: noise set by a privacy target, threshold by sampling error."""
    return _scaled(n, no_loss, (0.5, 1, 2), (0.0, 0.5, 1.0), (1, CAP))


def loose_grid(n: int, no_loss: bool) -> list[Spec]:
    """Iteration 4: spend privacy freely, up to an epsilon that protects nothing."""
    return _scaled(n, no_loss, (5, 20, 100), (0.0, 0.5, 1.0), (1, CAP, HORIZON))


def reveal_grid(n: int, no_loss: bool) -> list[Spec]:
    """Iteration 5: a negative threshold, so nearly every query reads the holdout."""
    return _scaled(n, no_loss, (20, 100, 1000), (-2.0, -1.0), (CAP, HORIZON))


def bar_grid(n: int, no_loss: bool) -> list[Spec]:
    """Noise-free control: the same accept bars on the plain held-out mean."""
    del n
    return [s for cap in (CAP, HORIZON) for s in _bars(kind="bar", cap=cap, no_loss=no_loss)]


ITERATIONS = (theorem_grid, paper_grid, private_grid, loose_grid, reveal_grid)
BASE_ARMS = {
    "gate": Spec("gate"),
    "gate_max_p": Spec("gate", max_p=FALSE_ACCEPT_CEILING),
}


def tune(world: World, specs: Sequence[Spec], *, loops: int) -> tuple[Spec, Rates]:
    """Pick the setting with the most feasible power on the tuning seed."""
    scored = [(spec, measure(world, spec, loops=loops, seed=TUNE_SEED)) for spec in specs]
    return max(scored, key=lambda row: (row[1].power_under(TUNE_CEILING), -row[1].false_accept))


def _cell(job: tuple[str, int, bool, int, int, int]) -> dict[str, object]:
    regime, held, no_loss, horizon, tune_loops, confirm_loops = job
    world = World(held, optimize_size(held), SCORER_FLIP_RATES[regime], horizon=horizon)

    def confirm(spec: Spec) -> dict[str, object]:
        rates = measure(world, spec, loops=confirm_loops, seed=CONFIRM_SEED)
        return {
            "spec": asdict(spec),
            "false_accept": rates.false_accept,
            "power": rates.power,
            "feasible_power": rates.power_under(FALSE_ACCEPT_CEILING),
        }

    steps = [tune(world, grid(held, no_loss), loops=tune_loops) for grid in ITERATIONS]
    best_spec, _ = max(steps, key=lambda step: step[1].power_under(TUNE_CEILING))
    control_spec, _ = tune(world, bar_grid(held, no_loss), loops=tune_loops)
    epsilon = pure_epsilon(held, best_spec.sigma, best_spec.budget)
    return {
        "regime": regime,
        "held": held,
        "horizon": horizon,
        "no_loss_clause": no_loss,
        "iterations": [rates.power_under(TUNE_CEILING) for _, rates in steps],
        "arms": {name: confirm(spec) for name, spec in BASE_ARMS.items()}
        | {"thresholdout": confirm(best_spec) | {"epsilon": epsilon}}
        | {"noise_free": confirm(control_spec)},
    }


def run_study(
    *,
    sizes: Sequence[int] = HELD_OUT_SIZES,
    horizon: int = HORIZON,
    tune_loops: int = 2000,
    confirm_loops: int = 10000,
    workers: int | None = None,
) -> list[dict[str, object]]:
    """Run every regime, size, and clause setting. ``workers`` does not change the result."""
    jobs = [
        (regime, held, no_loss, horizon, tune_loops, confirm_loops)
        for regime in SCORER_FLIP_RATES
        for held in sizes
        for no_loss in (True, False)
    ]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(_cell, jobs))


def main(argv: Sequence[str] | None = None) -> int:
    """Run the study and print or write its JSON."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--horizon", type=int, default=HORIZON)
    parser.add_argument("--tune-loops", type=int, default=2000)
    parser.add_argument("--confirm-loops", type=int, default=10000)
    parser.add_argument("--workers", type=int, default=os.cpu_count())
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    if min(args.horizon, args.tune_loops, args.confirm_loops, args.workers) < 1:
        parser.error("--horizon, --tune-loops, --confirm-loops and --workers must be positive")
    rows = run_study(
        horizon=args.horizon,
        tune_loops=args.tune_loops,
        confirm_loops=args.confirm_loops,
        workers=args.workers,
    )
    text = json.dumps(rows, indent=2) + "\n"
    if args.output:
        args.output.write_text(text, encoding="utf-8")
    else:
        print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
