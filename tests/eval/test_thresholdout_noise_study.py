"""Tests for the ADR-087 Open Requirement 8 study (#7685).

The study's conclusion rests on two things these tests pin: the Thresholdout
arm follows Figure 1 of arXiv:1506.02629, and the base arm is the shipped gate.
"""

from __future__ import annotations

import csv
import importlib
import math
import statistics
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts.utils.resampling import sample_stream
from tests.lib.expectations import expect, expect_equal

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / ".project-toolkit" / "analysis"))
sim = importlib.import_module("thresholdout_7685.sim")
study = importlib.import_module("thresholdout_7685.study")

NOISY = 5 / 24
CEILING = 0.05
USABLE = 0.5


def _seen(held: float, *, train: float = 0.0, wins: int = 1, losses: int = 0):
    return sim.Observation(train, held, wins, losses)


def _mechanism(**settings):
    defaults = {"threshold": 0.1, "sigma": 0, "budget": 1, "rng": sample_stream(0)}
    return sim.Thresholdout(**(defaults | settings))


def _consult(*args, **settings):
    return sim.make_consult(sim.Spec(*args, **settings), sample_stream(0))


def _verdict(consult, seen) -> str:
    return "accept" if consult(seen).accept else "reject"


# The mechanism


def test_agreement_returns_the_training_mean_and_spends_nothing() -> None:
    mechanism = _mechanism()
    expect_equal(mechanism.answer(0.60, 0.55), 0.60)
    expect_equal(mechanism.budget, 1)


def test_disagreement_returns_the_holdout_mean_and_spends_one() -> None:
    mechanism = _mechanism(budget=2)
    expect_equal(mechanism.answer(0.9, 0.5), 0.5)
    expect_equal(mechanism.budget, 1)


def test_one_sided_ignores_a_holdout_mean_above_training() -> None:
    mechanism = _mechanism(one_sided=True)
    expect_equal(mechanism.answer(0.5, 0.9), 0.5)
    expect_equal(mechanism.budget, 1)
    expect_equal(mechanism.answer(0.9, 0.5), 0.5)
    expect_equal(mechanism.budget, 0)


def test_an_exhausted_budget_answers_nothing_even_when_the_means_agree() -> None:
    mechanism = _mechanism()
    mechanism.answer(0.9, 0.5)
    expect_equal(mechanism.answer(0.5, 0.5), None)


def test_noise_perturbs_a_revealed_holdout_mean() -> None:
    mechanism = _mechanism(threshold=-9, sigma=0.05, budget=4000, rng=sample_stream(1))
    errors = [mechanism.answer(0.5, 0.5) - 0.5 for _ in range(4000)]
    expect_equal(statistics.fmean(errors), pytest.approx(0, abs=0.01))
    # E|Lap(s)| = s.
    expect_equal(statistics.fmean(map(abs, errors)), pytest.approx(0.05, rel=0.1))


@pytest.mark.parametrize("distance", [0.04, 0.12])
def test_the_first_trip_rate_matches_the_two_figure_1_noises(distance: float) -> None:
    sigma, trials = 0.02, 20_000
    rng = sample_stream(11)
    trips = 0
    for _ in range(trials):
        mechanism = _mechanism(threshold=distance, sigma=sigma, rng=rng)
        mechanism.answer(0.5, 0.5)
        trips += mechanism.budget == 0
    # P(X + Y > d) for X ~ Lap(a), Y ~ Lap(b), with a = 4 sigma and b = 2 sigma.
    a, b = 4 * sigma, 2 * sigma
    tail = a**2 * math.exp(-distance / a) - b**2 * math.exp(-distance / b)
    expect_equal(trips / trials, pytest.approx(tail / (2 * (a**2 - b**2)), abs=0.012))


def test_only_a_trip_redraws_the_threshold() -> None:
    mechanism = _mechanism(threshold=0.5, sigma=0.001, budget=5, rng=sample_stream(2))
    before = mechanism.noisy_threshold
    mechanism.answer(0.5, 0.5)
    expect_equal(mechanism.noisy_threshold, before)
    mechanism.answer(1.0, 0.0)
    expect(mechanism.noisy_threshold != before, "a trip must redraw the threshold")


@pytest.mark.parametrize("bad", [{"sigma": -0.1}, {"sigma": 0.1, "budget": -1}])
def test_negative_parameters_are_refused(bad: dict[str, float]) -> None:
    with pytest.raises(ValueError, match="non-negative"):
        _mechanism(**bad)


# The theory


def test_theorem_25_needs_thousands_of_tasks_at_the_loosest_accuracy() -> None:
    # n0 = max(1536 B ln(4m/beta), 64 ln(12m/beta)) / tau^2 by substitution.
    expected = 1536 * math.log(4 / 0.05)
    expect_equal(sim.theorem25_min_n(1.0, 1, 1, 0.05), pytest.approx(expected))
    expect(expected > 30 * max(study.HELD_OUT_SIZES), "far above every size here")


@pytest.mark.parametrize(("tau", "expected"), [(1.0, 30_803), (2.0, 30_803 / 4)])
def test_theorem_25_grows_with_queries_and_budget(tau: float, expected: float) -> None:
    # 1536 * 3 * ln(40 / 0.05), worked by hand.
    expect_equal(sim.theorem25_min_n(tau, 10, 3, 0.05), pytest.approx(expected, abs=1))


def test_epsilon_is_infinite_without_noise() -> None:
    expect_equal(sim.pure_epsilon(10, 0.0, 1), math.inf)
    expect_equal(sim.pure_epsilon(100, 0.02, 1), pytest.approx(1.0))


# The shipped gate


@pytest.mark.parametrize(("wins", "losses"), [(1, 0), (3, 0), (2, 1), (7, 2), (0, 3)])
def test_tail_matches_the_shipped_mcnemar(wins: int, losses: int) -> None:
    ids = [f"t{i}" for i in range(wins + losses)]
    before = {t: i >= wins for i, t in enumerate(ids)}
    after = {t: i < wins for i, t in enumerate(ids)}
    expect_equal(
        sim.core.mcnemar_exact(before, after, ids),
        (wins, losses, pytest.approx(sim.mcnemar_tail(wins, losses))),
    )


def test_gate_accepts_a_clean_gain_and_refuses_a_loss() -> None:
    consult = _consult("gate")
    expect_equal(_verdict(consult, _seen(0.2, wins=3, losses=1)), "reject")
    expect_equal(_verdict(consult, _seen(0.2, wins=2)), "accept")


def test_gate_stops_answering_at_its_cap() -> None:
    consult = _consult("gate", cap=1)
    expect_equal(_verdict(consult, _seen(0.0, wins=0)), "reject")
    expect_equal(consult(_seen(0.2)), None)


def test_max_p_refuses_a_thin_gain() -> None:
    consult = _consult("gate", max_p=0.05)
    expect_equal(_verdict(consult, _seen(0.2, wins=2)), "reject")
    expect_equal(_verdict(consult, _seen(0.2, wins=6)), "accept")


# The other arms


def test_the_noise_free_bar_is_strict_and_capped() -> None:
    consult = _consult("bar", cap=2, bar=0.2)
    expect_equal(_verdict(consult, _seen(0.2)), "reject")
    expect_equal(_verdict(consult, _seen(0.3)), "accept")
    expect_equal(consult(_seen(0.3)), None)


def test_the_one_bit_control_decides_like_the_bar_and_hides_the_gain() -> None:
    consult = _consult("one_bit", cap=3, bar=0.2)
    replies = [consult(_seen(gain)) for gain in (0.1, 0.2, 0.3)]
    expect_equal([reply.accept for reply in replies], [False, False, True])
    expect_equal({reply.shown_gain for reply in replies}, {0.0})


def test_hiding_the_gain_stops_the_climb() -> None:
    world = sim.World(held=80, opt=120, scorer_flip=0.0, horizon=50)
    shown, hidden = (
        sim.measure(world, sim.Spec(kind, cap=50, bar=0.1, no_loss=False), loops=150, seed=1)
        for kind in ("bar", "one_bit")
    )
    expect(shown.false_accept > 2 * hidden.false_accept, f"{shown} against {hidden}")


@pytest.mark.parametrize("no_loss", [True, False])
def test_the_no_loss_clause_overrides_the_noisy_answer(*, no_loss: bool) -> None:
    consult = _consult("thresholdout", threshold=-1, budget=1, no_loss=no_loss)
    seen = _seen(0.4, train=0.4, wins=5, losses=1)
    expect_equal(consult(seen).accept, not no_loss)
    expect_equal(consult(seen), None)


def test_an_unknown_mechanism_is_refused() -> None:
    with pytest.raises(ValueError, match="unknown mechanism"):
        _consult("guess")


# The simulation


def test_masks_have_the_requested_density() -> None:
    rng = sample_stream(3)
    expect_equal(sim.bernoulli_mask(rng, 50, 0.0), 0)
    expect_equal(sim.bernoulli_mask(rng, 50, 1.0), (1 << 50) - 1)
    density = sim.bernoulli_mask(rng, 100_000, NOISY).bit_count() / 100_000
    expect_equal(density, pytest.approx(NOISY, abs=0.005))


@pytest.mark.parametrize("held", study.HELD_OUT_SIZES)
def test_every_size_is_one_the_shipped_split_can_draw(held: int) -> None:
    expect(sim.optimize_size(held) >= held, "the optimize group is the larger one")


def test_a_size_the_split_cannot_draw_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    short = SimpleNamespace(sel=["t0"], opt=["t1"])
    monkeypatch.setattr(sim.core, "split_tasks", lambda *_args, **_options: short)
    with pytest.raises(ValueError, match="no split at ratio"):
        sim.optimize_size(4)


def test_a_deterministic_no_op_loop_never_accepts() -> None:
    world = sim.World(held=20, opt=30, scorer_flip=0.0, churn=0.0)
    rates = sim.measure(world, sim.Spec("gate"), loops=50, seed=1)
    expect_equal(rates.false_accept, 0.0)
    # The cap spends all three looks before most real edits arrive.
    expect_equal(rates.power, pytest.approx(0.3, abs=0.29))


def test_a_training_only_accept_rule_is_caught_by_the_memorizing_proposer() -> None:
    # The first pass of the study missed this: a threshold this high never
    # reads the holdout, so the rule accepts on the optimize score alone.
    world = sim.World(held=40, opt=60, scorer_flip=0.0)
    blind = sim.Spec("thresholdout", threshold=9.0, bar=0.15, budget=1, no_loss=False)
    climbing = sim.loop_rate(world, blind, loops=200, seed=1, with_real=False)
    expect(climbing < CEILING, f"the climbing proposer alone sees {climbing}")
    worst = sim.measure(world, blind, loops=200, seed=1).false_accept
    expect_equal(worst, pytest.approx(1, abs=0.1))


def test_the_restarting_proposer_gets_more_tries_past_a_one_bit_gate() -> None:
    # Hiding the gain pins the climbing proposer to its first edit, so on
    # its own it makes the one-bit arm look safer than it is.
    world = sim.World(held=40, opt=60, scorer_flip=0.0, horizon=50)
    spec = sim.Spec("one_bit", cap=50, bar=0.1, no_loss=False)
    restarting, climbing = (
        sim.loop_rate(world._replace(climb_keep=keep), spec, loops=300, seed=1, with_real=False)
        for keep in (0.0, sim.CLIMB_KEEP)
    )
    expect(restarting > climbing + 2 * CEILING, f"{restarting} against {climbing}")
    worst = sim.measure(world, spec, loops=300, seed=1).false_accept
    expect(worst > climbing + CEILING, f"the worst case {worst} must include restarts")


def test_a_ceiling_skips_the_power_run() -> None:
    world = sim.World(held=8, opt=12, scorer_flip=NOISY)
    rates = sim.measure(world, sim.Spec("gate"), loops=50, seed=1, ceiling=0.0)
    expect(rates.false_accept > 0, "this setting must break a zero ceiling")
    expect_equal(rates.power, 0.0)


# The study


def test_tuning_prefers_power_and_drops_a_setting_over_the_ceiling() -> None:
    world = sim.World(held=80, opt=120, scorer_flip=0.0)
    greedy = sim.Spec("bar", cap=10, bar=0.0, no_loss=False)
    useful = sim.Spec("bar", cap=10, bar=0.1)
    idle = sim.Spec("bar", cap=10, bar=0.6)
    chosen = study.tune(world, [greedy, idle, useful], loops=100)
    expect_equal(chosen.spec, useful)
    expect(chosen.rates.power > USABLE, f"{chosen.rates}")


def test_unsafe_settings_cannot_fill_every_finalist_place(monkeypatch: pytest.MonkeyPatch) -> None:
    unsafe = [sim.Spec("bar", cap=1, bar=i / 100) for i in range(study.FINALISTS + 5)]
    useful = sim.Spec("bar", cap=2, bar=0.1)
    screened = {spec: sim.Rates(0.07, 0.9) for spec in unsafe} | {useful: sim.Rates(0.03, 0.5)}
    confirmed = {spec: sim.Rates(0.10, 0.0) for spec in unsafe} | {useful: sim.Rates(0.03, 0.5)}
    tables = {10: screened, 100: confirmed}
    monkeypatch.setattr(study, "measure", lambda _world, spec, **run: tables[run["loops"]][spec])
    chosen = study.tune(None, [*unsafe, useful], loops=100)
    expect_equal((chosen.spec, chosen.rates.power), (useful, 0.5))


@pytest.mark.parametrize("lifts", [True, False])
def test_count_draws_match_the_task_by_task_model(*, lifts: bool) -> None:
    world = sim.World(held=40, opt=60, scorer_flip=NOISY, drafts=1)
    rng = sample_stream(5)
    base = (1 << 30) - 1  # 30 tasks pass, 30 fail
    fast = [sim.train_gain(rng, 30, world, lifts=lifts) for _ in range(4000)]

    def one_gain() -> float:
        wins, losses = sim.score(rng, 60, base, sim.draft(rng, 60, world, real=lifts), NOISY)
        return (wins - losses) / 60

    slow = [one_gain() for _ in range(4000)]
    expect_equal(statistics.fmean(fast), pytest.approx(statistics.fmean(slow), abs=0.006))
    expect_equal(statistics.stdev(fast), pytest.approx(statistics.stdev(slow), rel=0.06))


def test_the_control_grid_has_no_noise() -> None:
    grid = study.noise_free_grid(sim.World(held=20, opt=30, scorer_flip=0.0), no_loss=True)
    expect_equal({spec.sigma for spec in grid}, {0.0})
    expect_equal({spec.kind for spec in grid}, {"bar", "thresholdout"})
    expect_equal(len(set(grid)), len(grid))


def test_the_private_arm_covers_both_tests_and_only_small_epsilon() -> None:
    world = sim.World(held=20, opt=30, scorer_flip=0.0)
    specs = study.private_specs(world, no_loss=True)
    expect_equal({spec.one_sided for spec in specs}, {True, False})
    largest = max(sim.pure_epsilon(20, spec.sigma, spec.budget) for spec in specs)
    expect_equal(largest, pytest.approx(study.PRIVATE_EPSILON))


@pytest.mark.parametrize("horizon", [3, 50])
def test_the_grids_follow_the_loop_length(horizon: int) -> None:
    world = sim.World(held=20, opt=30, scorer_flip=0.0, horizon=horizon)
    expect_equal(max(spec.budget for spec in study.loose_grid(world, no_loss=True)), horizon)
    silent = study.noise_free_grid(world, no_loss=True)
    expect_equal(max(spec.cap for spec in silent if spec.kind == "bar"), horizon)


@pytest.mark.parametrize(
    ("noisy", "silent", "pays"),
    [(0.60, 0.55, True), (0.60, 0.59, False), (0.40, 0.10, False), (0.50, 0.48, True)],
)
def test_the_adoption_rule_needs_usable_power_and_a_margin(
    *, noisy: float, silent: float, pays: bool
) -> None:
    expect_equal(study.noise_pays(noisy, silent), pays)


@pytest.mark.parametrize(("false_accept", "power"), [(0.06, 0.0), (0.05, 0.9)])
def test_breaking_the_ceiling_zeroes_the_metric(false_accept: float, power: float) -> None:
    expect_equal(sim.Rates(false_accept, 0.9).power_under(CEILING), power)


def test_the_run_is_reproducible(tmp_path: Path) -> None:
    argv = ["--horizon", "2", "--sizes", "4", "8", "--tune-loops", "1", "--confirm-loops", "2"]
    # The worker count must not change the rows.
    outputs = {workers: tmp_path / f"{workers}.csv" for workers in ("1", "2")}
    codes = [
        study.main([*argv, "--workers", workers, "--output", str(out)])
        for workers, out in outputs.items()
    ]
    expect_equal(codes, [0, 0])
    first, second = (out.read_text(encoding="utf-8") for out in outputs.values())
    expect_equal(first, second)
    rows = list(csv.DictReader(first.splitlines()))
    cells = {(row["scorer"], row["held"], row["no_loss_clause"]) for row in rows}
    expect_equal((len(rows), len(cells)), (8, 8))
    largest = max(float(row["private_epsilon"]) for row in rows)
    expect(largest <= study.PRIVATE_EPSILON, f"private rows reach epsilon {largest}")


@pytest.mark.parametrize("bad", [["--tune-loops", "0"], ["--true-gain", "0.6"]])
def test_a_value_out_of_range_exits_2(bad: list[str], tmp_path: Path) -> None:
    with pytest.raises(SystemExit) as stop:
        study.main([*bad, "--output", str(tmp_path / "rows.csv")])
    expect_equal(stop.value.code, 2)
