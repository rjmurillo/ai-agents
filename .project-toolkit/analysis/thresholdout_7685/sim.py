"""Loop simulator for the ADR-087 Thresholdout study (#7685).

It simulates whole improvement loops. Each loop offers ``horizon`` candidates
to one accept mechanism. The base arms call the shipped
``_optimizer_core.gate``. The Thresholdout arm implements Figure 1 of Dwork et
al., arXiv:1506.02629.

Every rate is the worst of three proposers. A climbing proposer reuses its
best-scoring edit. A memorizing proposer also lifts the optimize group as much as
a real edit does and lifts nothing else, which is the threat ADR-087 names. A
restarting proposer memorizes too, but drafts each candidate from scratch, which
gives the most independent tries.

``study.py`` holds the frozen protocol and the settings.

The random numbers are seeded, so the noise protects nothing. Use this code for
simulation only. It follows the live gate: when a gate change breaks its tests,
update the study or retire it.
"""

from __future__ import annotations

import importlib
import math
from bisect import bisect_left
from collections.abc import Callable
from functools import cache
from hashlib import sha512
from itertools import accumulate
from typing import TYPE_CHECKING, NamedTuple

from scripts.utils.resampling import sample_stream

if TYPE_CHECKING:
    from random import Random

core = importlib.import_module("scripts.eval._optimizer_core")

TRUE_GAIN = 0.20
EDIT_CHURN = 0.10
# Share of its best-scoring edit that the climbing proposer carries forward.
CLIMB_KEEP = 0.9
HORIZON = 10
CAP = 3
DRAFTS = 4
SEL_RATIO = 0.4

_MASK_BITS = 10


def theorem25_sigma(tau: float, queries: int, beta: float) -> float:
    """Return the noise rate Theorem 25 prescribes for accuracy ``tau``.

    Returns:
        The noise rate sigma.
    """
    return tau / (96 * math.log(4 * queries / beta))


def theorem25_min_n(tau: float, queries: int, budget: int, beta: float) -> float:
    """Return the smaller of the two holdout sizes Theorem 25 accepts.

    Returns:
        A task count, before rounding.
    """
    sigma = theorem25_sigma(tau, queries, beta)
    t, b = tau / 8, beta / (2 * queries)
    n0 = max(2 * budget / (sigma * t), math.log(6 / b) / t**2)
    n1 = 80 * math.sqrt(budget * math.log(1 / (t * b))) / (t * sigma)
    return min(n0, n1)


def pure_epsilon(n: int, sigma: float, budget: int) -> float:
    """Return Lemma 23's pure differential-privacy parameter, 2B/(sigma n).

    Returns:
        Epsilon, or infinity without noise.
    """
    return math.inf if sigma == 0 else 2 * budget / (sigma * n)


@cache
def mcnemar_tail(gains: int, losses: int) -> float:
    """Return the one-sided exact tail ``mcnemar_exact`` reports for counts.

    Returns:
        The p-value.
    """
    total = gains + losses
    return float(sum(math.comb(total, k) for k in range(gains, total + 1)) / 2**total)


class Observation(NamedTuple):
    """What one scored candidate looks like to a mechanism."""

    train_gain: float
    held_gain: float
    held_wins: int
    held_losses: int


class Reply(NamedTuple):
    """A mechanism's answer: the verdict and the number the proposer sees."""

    accept: bool
    shown_gain: float


Consult = Callable[[Observation], Reply | None]


class Spec(NamedTuple):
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
        verdict = core.gate(
            core.ScoreEvidence(0.5 + seen.held_gain / 2, provenance),
            core.ScoreEvidence(0.5, provenance),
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


def laplace(rng: Random, scale: float) -> float:
    """Draw from Lap(scale). A zero scale returns zero.

    Returns:
        One draw.
    """
    if scale == 0:
        return 0.0
    return (rng.expovariate(1.0) - rng.expovariate(1.0)) * scale


class Thresholdout:
    """Figure 1 of arXiv:1506.02629 for queries with values in [0, 1].

    ``one_sided`` is the paper's Remark 26: only a training mean above the
    holdout mean counts as overfitting. This follows the remark's text. The
    remark's formula has the two means the other way round.
    """

    def __init__(
        self,
        *,
        threshold: float,
        sigma: float,
        budget: int,
        rng: Random,
        one_sided: bool = False,
    ) -> None:
        if min(sigma, budget) < 0:
            message = f"sigma and budget must be non-negative, got {sigma} and {budget}"
            raise ValueError(message)
        self._threshold = threshold
        self._sigma = sigma
        self._rng = rng
        self._one_sided = one_sided
        self._budget = budget
        self._noisy_threshold = threshold + laplace(rng, 2 * sigma)

    @property
    def budget(self) -> int:
        """Holdout answers left."""
        return self._budget

    @property
    def noisy_threshold(self) -> float:
        """The threshold after its current noise draw."""
        return self._noisy_threshold

    def answer(self, train_mean: float, held_mean: float) -> float | None:
        """Answer one query.

        Returns:
            The answer, or None (the paper's bottom) once the budget is gone.
        """
        if self._budget < 1:
            return None
        eta = laplace(self._rng, 4 * self._sigma)
        # Rounding removes float error, so a gap equal to the threshold is no trip.
        gap = round(train_mean - held_mean, 12)
        if (gap if self._one_sided else abs(gap)) <= self._noisy_threshold + eta:
            return train_mean
        self._budget -= 1
        self._noisy_threshold = self._threshold + laplace(self._rng, 2 * self._sigma)
        return held_mean + laplace(self._rng, self._sigma)


def _thresholdout_consult(spec: Spec, rng: Random) -> Consult:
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
        # Rounding removes float error, so a gain equal to the bar stays equal.
        gain = round(2 * reply - 1, 12)
        clean = not (spec.no_loss and seen.held_losses)
        return Reply(clean and gain > spec.bar, gain)

    return consult


def make_consult(spec: Spec, rng: Random) -> Consult:
    """Build a fresh mechanism for one loop.

    Returns:
        A function that answers one scored candidate at a time.

    Raises:
        ValueError: The setting names no known mechanism.
    """
    builders: dict[str, Callable[[], Consult]] = {
        "gate": lambda: _gate_consult(spec),
        "bar": lambda: _bar_consult(spec, one_bit=False),
        "one_bit": lambda: _bar_consult(spec, one_bit=True),
        "thresholdout": lambda: _thresholdout_consult(spec, rng),
    }
    if spec.kind not in builders:
        message = f"unknown mechanism {spec.kind!r}"
        raise ValueError(message)
    return builders[spec.kind]()


def bernoulli_mask(rng: Random, bits: int, probability: float) -> int:
    """Return ``bits`` independent coin flips packed in an int.

    Returns:
        The packed flips.
    """
    level = round(probability * (1 << _MASK_BITS))
    if not 0 < level < 1 << _MASK_BITS:
        return (1 << bits) - 1 if level > 0 else 0
    mask = 0
    for place in range(_MASK_BITS):
        draw = rng.getrandbits(bits)
        mask = mask | draw if level >> place & 1 else mask & draw
    return mask


def optimize_size(held: int) -> int:
    """Return the optimize-group size that ``split_tasks`` pairs with ``held``.

    Returns:
        The number of optimize tasks.

    Raises:
        ValueError: No split at the ratio holds out that many tasks.
    """
    total = round(held / SEL_RATIO)
    split = core.split_tasks([f"t{i}" for i in range(total)], seed="7685", sel_ratio=SEL_RATIO)
    drawn = len(split.sel)
    if drawn != held:
        message = f"no split at ratio {SEL_RATIO} holds out {held} tasks"
        raise ValueError(message)
    return len(split.opt)


class World(NamedTuple):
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


class Edit(NamedTuple):
    """The tasks an edit fixes and breaks, one bit per task."""

    fixes: int
    breaks: int


def draft(rng: Random, bits: int, world: World, *, real: bool) -> Edit:
    """Draw one candidate edit.

    Returns:
        The real edit, or a zero-gain edit that moves tasks both ways.
    """
    if real:
        # Half the tasks fail, so fixing 2g of those lifts the pass rate by g.
        # The real edit breaks no task, which favors the no-loss clause.
        return Edit(bernoulli_mask(rng, bits, 2 * world.true_gain), 0)
    return Edit(bernoulli_mask(rng, bits, world.churn), bernoulli_mask(rng, bits, world.churn))


def score(rng: Random, bits: int, base: int, edit: Edit, flip: float) -> tuple[int, int]:
    """Return (wins, losses) of the edited artifact against the incumbent.

    Returns:
        The wins and the losses.
    """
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


def binomial(rng: Random, trials: int, probability: float) -> int:
    """Draw a success count by inverting the exact distribution.

    Returns:
        The number of successes.
    """
    return min(trials, bisect_left(_binomial_cdf(trials, probability), rng.random()))


def train_gain(rng: Random, failing: int, world: World, *, lifts: bool) -> float:
    """Return the optimize-group gain of the best of ``drafts`` attempts.

    Only the counts matter here, so this draws them directly. ``draft`` and
    ``score`` give the same distribution task by task.

    Returns:
        The gain in pass rate.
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


def run_loop(rng: Random, world: World, spec: Spec, *, with_real: bool) -> str:
    """Run one loop to its first accept.

    A zero-gain edit moves tasks both ways and has no effect on the population
    mean. The proposer keeps most of the best-scoring zero-gain edit so far, so
    any number the mechanism shows lets it climb the held-out sample.

    Returns:
        ``real`` or ``false`` for the first accepted edit, or ``none``.
    """
    consult = make_consult(spec, rng)
    held_base = rng.getrandbits(world.held)
    train_failing = rng.getrandbits(world.opt).bit_count()
    real_at = rng.randrange(world.horizon) if with_real else -1
    best: Edit | None = None
    best_shown = -math.inf
    for step in range(world.horizon):
        real = step == real_at
        edit = draft(rng, world.held, world, real=real)
        if best is not None and not real:
            keep = bernoulli_mask(rng, world.held, world.climb_keep)
            edit = Edit(
                best.fixes & keep | edit.fixes & ~keep,
                best.breaks & keep | edit.breaks & ~keep,
            )
        wins, losses = score(rng, world.held, held_base, edit, world.scorer_flip)
        seen = Observation(
            train_gain(rng, train_failing, world, lifts=real or world.memorizes),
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


class Rates(NamedTuple):
    """Loop-level operating point. ``power`` counts loops that land the real edit first."""

    false_accept: float
    power: float

    def power_under(self, ceiling: float) -> float:
        """Score the setting against a false-accept ceiling.

        Returns:
            The power, or zero when the setting breaks the ceiling.
        """
        return self.power if self.false_accept <= ceiling else 0.0


def loop_rate(world: World, spec: Spec, *, loops: int, seed: int, with_real: bool) -> float:
    """Return the share of loops that end in the event ``with_real`` asks about.

    Returns:
        A rate between 0 and 1.
    """
    key = f"{with_real}|{seed}|{world}|{spec}".encode()
    # The same number that ``random.Random`` makes from a text seed.
    rng = sample_stream(int.from_bytes(key + sha512(key).digest()))
    ends = [run_loop(rng, world, spec, with_real=with_real) for _ in range(loops)]
    return ends.count("real" if with_real else "false") / loops


# (memorizes, climb_keep): restarting, climbing, memorizing. The restarting one
# goes first because it breaks the ceiling most often, which ends a run early.
PROPOSERS = ((True, 0.0), (False, CLIMB_KEEP), (True, CLIMB_KEEP))


def worst_false_accept(
    world: World, spec: Spec, *, loops: int, seed: int, ceiling: float = 1.0
) -> float:
    """Return the highest false-accept rate over ``PROPOSERS``.

    Returns:
        The rate. A rate over the ceiling ends the search, so it is a lower bound.
    """
    worst = 0.0
    for memorizes, keep in PROPOSERS:
        each = world._replace(memorizes=memorizes, climb_keep=keep)
        worst = max(worst, loop_rate(each, spec, loops=loops, seed=seed, with_real=False))
        if worst > ceiling:
            break
    return worst


def measure(world: World, spec: Spec, *, loops: int, seed: int, ceiling: float = 1.0) -> Rates:
    """Estimate the worst rates over ``PROPOSERS``.

    Power is not simulated for a setting that breaks the ceiling.

    Returns:
        The highest false-accept rate and the lowest power.
    """
    false = worst_false_accept(world, spec, loops=loops, seed=seed, ceiling=ceiling)
    if false > ceiling:
        return Rates(false, 0.0)
    worlds = [world._replace(memorizes=memorizes, climb_keep=keep) for memorizes, keep in PROPOSERS]
    return Rates(
        false,
        min(loop_rate(each, spec, loops=loops, seed=seed, with_real=True) for each in worlds),
    )
