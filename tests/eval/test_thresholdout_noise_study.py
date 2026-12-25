"""Tests for the ADR-087 Open Requirement 8 study harness (#7685).

The study's conclusion rests on two things these tests pin: the Thresholdout
arm follows Figure 1 of arXiv:1506.02629, and the base arm is the shipped gate.
"""

from __future__ import annotations

import csv
import importlib.util
import math
import random
import statistics
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
STUDY_PATH = REPO_ROOT / ".project-toolkit/analysis/7685-thresholdout-noise-parameter-study.py"


def _load():
    spec = importlib.util.spec_from_file_location("thresholdout_noise_study", STUDY_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


study = _load()


def _seen(train: float, held: float, wins: int = 1, losses: int = 0):
    return study.Observation(train, held, wins, losses)


class TestThresholdout:
    def test_agreement_returns_the_training_mean_and_spends_nothing(self) -> None:
        mechanism = study.Thresholdout(threshold=0.1, sigma=0, budget=1, rng=random.Random(0))
        assert mechanism.answer(0.60, 0.55) == 0.60
        assert mechanism.budget == 1

    def test_disagreement_returns_the_holdout_mean_and_spends_one(self) -> None:
        mechanism = study.Thresholdout(threshold=0.1, sigma=0, budget=2, rng=random.Random(0))
        assert mechanism.answer(0.9, 0.5) == 0.5
        assert mechanism.budget == 1

    def test_one_sided_ignores_a_holdout_mean_above_training(self) -> None:
        mechanism = study.Thresholdout(
            threshold=0.1, sigma=0, budget=1, rng=random.Random(0), one_sided=True
        )
        assert mechanism.answer(0.5, 0.9) == 0.5
        assert mechanism.answer(0.9, 0.5) == 0.5
        assert mechanism.budget == 0

    def test_an_exhausted_budget_answers_nothing_even_when_the_means_agree(self) -> None:
        mechanism = study.Thresholdout(threshold=0.1, sigma=0, budget=1, rng=random.Random(0))
        mechanism.answer(0.9, 0.5)
        assert mechanism.answer(0.5, 0.5) is None

    def test_noise_perturbs_a_revealed_holdout_mean(self) -> None:
        mechanism = study.Thresholdout(threshold=-9, sigma=0.05, budget=4000, rng=random.Random(1))
        errors = [mechanism.answer(0.5, 0.5) - 0.5 for _ in range(4000)]
        assert abs(sum(errors) / len(errors)) < 0.01
        # E|Lap(s)| = s.
        assert sum(map(abs, errors)) / len(errors) == pytest.approx(0.05, rel=0.1)

    @pytest.mark.parametrize("distance", [0.04, 0.12])
    def test_the_first_trip_rate_matches_the_two_figure_1_noises(self, distance: float) -> None:
        sigma, trials = 0.02, 20_000
        rng = random.Random(11)
        trips = 0
        for _ in range(trials):
            mechanism = study.Thresholdout(threshold=distance, sigma=sigma, budget=1, rng=rng)
            mechanism.answer(0.5, 0.5)
            trips += mechanism.budget == 0
        # P(X + Y > d) for X ~ Lap(a), Y ~ Lap(b), with a = 4 sigma and b = 2 sigma.
        a, b = 4 * sigma, 2 * sigma
        tail = a**2 * math.exp(-distance / a) - b**2 * math.exp(-distance / b)
        assert trips / trials == pytest.approx(tail / (2 * (a**2 - b**2)), abs=0.012)

    def test_only_a_trip_redraws_the_threshold(self) -> None:
        mechanism = study.Thresholdout(threshold=0.5, sigma=0.001, budget=5, rng=random.Random(2))
        before = mechanism._noisy_threshold
        mechanism.answer(0.5, 0.5)
        assert mechanism._noisy_threshold == before
        mechanism.answer(1.0, 0.0)
        assert mechanism._noisy_threshold != before

    @pytest.mark.parametrize("bad", [{"sigma": -0.1, "budget": 1}, {"sigma": 0.1, "budget": -1}])
    def test_negative_parameters_are_refused(self, bad: dict[str, float]) -> None:
        with pytest.raises(ValueError, match="non-negative"):
            study.Thresholdout(threshold=0.1, rng=random.Random(0), **bad)


class TestTheory:
    def test_theorem_25_needs_thousands_of_tasks_at_the_loosest_accuracy(self) -> None:
        # n0 = max(1536 B ln(4m/beta), 64 ln(12m/beta)) / tau^2 by substitution.
        expected = 1536 * math.log(4 / 0.05)
        assert study.theorem25_min_n(1.0, 1, 1, 0.05) == pytest.approx(expected)
        assert expected > 30 * max(study.HELD_OUT_SIZES)

    def test_theorem_25_grows_with_queries_and_budget(self) -> None:
        # 1536 * 3 * ln(40 / 0.05), worked by hand.
        assert study.theorem25_min_n(1.0, 10, 3, 0.05) == pytest.approx(30_803, abs=1)
        assert study.theorem25_min_n(2.0, 10, 3, 0.05) == pytest.approx(30_803 / 4, abs=1)

    def test_epsilon_is_infinite_without_noise(self) -> None:
        assert study.pure_epsilon(10, 0.0, 1) == math.inf
        assert study.pure_epsilon(100, 0.02, 1) == pytest.approx(1.0)


class TestBaseArm:
    @pytest.mark.parametrize(("wins", "losses"), [(1, 0), (3, 0), (2, 1), (7, 2), (0, 3)])
    def test_tail_matches_the_shipped_mcnemar(self, wins: int, losses: int) -> None:
        from _optimizer_core import mcnemar_exact

        ids = [f"t{i}" for i in range(wins + losses)]
        before = {t: i >= wins for i, t in enumerate(ids)}
        after = {t: i < wins for i, t in enumerate(ids)}
        assert mcnemar_exact(before, after, ids) == (
            wins,
            losses,
            pytest.approx(study.mcnemar_tail(wins, losses)),
        )

    def test_gate_accepts_a_clean_gain_and_refuses_a_loss(self) -> None:
        consult = study.make_consult(study.Spec("gate"), random.Random(0))
        assert consult(_seen(0, 0.2, wins=3, losses=1)).accept is False
        assert consult(_seen(0, 0.2, wins=2)).accept is True

    def test_gate_stops_answering_at_its_cap(self) -> None:
        consult = study.make_consult(study.Spec("gate", cap=1), random.Random(0))
        assert consult(_seen(0, 0.0, wins=0)) is not None
        assert consult(_seen(0, 0.2)) is None

    def test_max_p_refuses_a_thin_gain(self) -> None:
        consult = study.make_consult(study.Spec("gate", max_p=0.05), random.Random(0))
        assert consult(_seen(0, 0.2, wins=2)).accept is False
        assert consult(_seen(0, 0.2, wins=6)).accept is True


class TestOtherArms:
    def test_the_noise_free_bar_is_strict_and_capped(self) -> None:
        consult = study.make_consult(study.Spec("bar", cap=2, bar=0.2), random.Random(0))
        assert consult(_seen(0, 0.2)).accept is False
        assert consult(_seen(0, 0.3)).accept is True
        assert consult(_seen(0, 0.3)) is None

    def test_the_one_bit_control_decides_like_the_bar_and_hides_the_gain(self) -> None:
        consult = study.make_consult(study.Spec("one_bit", cap=3, bar=0.2), random.Random(0))
        replies = [consult(_seen(0, gain)) for gain in (0.1, 0.2, 0.3)]
        assert [reply.accept for reply in replies] == [False, False, True]
        assert {reply.shown_gain for reply in replies} == {0.0}

    def test_hiding_the_gain_stops_the_climb(self) -> None:
        world = study.World(held=80, opt=120, scorer_flip=0.0, horizon=50)
        shown, hidden = (
            study.measure(
                world, study.Spec(kind, cap=50, bar=0.1, no_loss=False), loops=150, seed=1
            )
            for kind in ("bar", "one_bit")
        )
        assert shown.false_accept > 0.5
        assert hidden.false_accept < 0.25

    @pytest.mark.parametrize(("no_loss", "accepted"), [(True, False), (False, True)])
    def test_the_no_loss_clause_overrides_the_noisy_answer(
        self, no_loss: bool, accepted: bool
    ) -> None:
        spec = study.Spec("thresholdout", threshold=-1, budget=1, no_loss=no_loss)
        consult = study.make_consult(spec, random.Random(0))
        assert consult(_seen(0.4, 0.4, wins=5, losses=1)).accept is accepted
        assert consult(_seen(0.4, 0.4)) is None

    def test_an_unknown_mechanism_is_refused(self) -> None:
        with pytest.raises(ValueError, match="unknown mechanism"):
            study.make_consult(study.Spec("guess"), random.Random(0))


class TestSimulation:
    def test_masks_have_the_requested_density(self) -> None:
        rng = random.Random(3)
        assert study.bernoulli_mask(rng, 50, 0.0) == 0
        assert study.bernoulli_mask(rng, 50, 1.0) == (1 << 50) - 1
        density = study.bernoulli_mask(rng, 100_000, 5 / 24).bit_count() / 100_000
        assert density == pytest.approx(5 / 24, abs=0.005)

    @pytest.mark.parametrize("held", study.HELD_OUT_SIZES)
    def test_every_size_is_one_the_shipped_split_can_draw(self, held: int) -> None:
        assert study.optimize_size(held) >= held

    def test_a_deterministic_no_op_loop_never_accepts(self) -> None:
        world = study.World(held=20, opt=30, scorer_flip=0.0, churn=0.0)
        rates = study.measure(world, study.Spec("gate"), loops=50, seed=1)
        assert rates.false_accept == 0.0
        # The cap spends all three looks before most real edits arrive.
        assert 0 < rates.power < 0.6

    def test_a_training_only_accept_rule_is_caught_by_the_memorizing_proposer(self) -> None:
        # The first pass of the study missed this: a threshold this high never
        # reads the holdout, so the rule accepts on the optimize score alone.
        world = study.World(held=40, opt=60, scorer_flip=0.0)
        blind = study.Spec("thresholdout", threshold=9.0, bar=0.15, budget=1)
        blind = study.replace(blind, no_loss=False)
        climbing = study._loop_rate(world, blind, loops=200, seed=1, with_real=False)
        assert climbing < 0.05
        assert study.measure(world, blind, loops=200, seed=1).false_accept > 0.9

    def test_the_restarting_proposer_gets_more_tries_past_a_one_bit_gate(self) -> None:
        # Hiding the gain pins the climbing proposer to its first edit, so on
        # its own it makes the one-bit arm look safer than it is.
        world = study.World(held=40, opt=60, scorer_flip=0.0, horizon=50)
        spec = study.Spec("one_bit", cap=50, bar=0.1, no_loss=False)
        rates = {
            keep: study._loop_rate(
                study.replace(world, climb_keep=keep), spec, loops=300, seed=1, with_real=False
            )
            for keep in (0.0, study.CLIMB_KEEP)
        }
        assert rates[0.0] > rates[study.CLIMB_KEEP] + 0.1
        assert study.measure(world, spec, loops=300, seed=1).false_accept >= rates[0.0] - 0.08

    def test_a_ceiling_skips_the_power_run(self) -> None:
        world = study.World(held=8, opt=12, scorer_flip=5 / 24)
        rates = study.measure(world, study.Spec("gate"), loops=50, seed=1, ceiling=0.0)
        assert rates.false_accept > 0 and rates.power == 0.0

    def test_tuning_prefers_power_and_drops_a_setting_over_the_ceiling(self) -> None:
        world = study.World(held=80, opt=120, scorer_flip=0.0)
        greedy = study.Spec("bar", cap=10, bar=0.0, no_loss=False)
        useful = study.Spec("bar", cap=10, bar=0.1)
        idle = study.Spec("bar", cap=10, bar=0.6)
        chosen, rates = study.tune(world, [greedy, idle, useful], loops=100)
        assert chosen == useful
        assert rates.power > 0.5

    def test_unsafe_settings_cannot_fill_every_finalist_place(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        unsafe = [study.Spec("bar", cap=1, bar=i / 100) for i in range(study.FINALISTS + 5)]
        useful = study.Spec("bar", cap=2, bar=0.1)

        def fake(world, spec, *, loops, seed, ceiling):
            if spec == useful:
                return study.Rates(0.03, 0.5)
            return study.Rates(0.07, 0.9) if loops < 100 else study.Rates(0.10, 0.0)

        monkeypatch.setattr(study, "measure", fake)
        chosen, rates = study.tune(None, [*unsafe, useful], loops=100)
        assert (chosen, rates.power) == (useful, 0.5)

    @pytest.mark.parametrize("lifts", [True, False])
    def test_count_draws_match_the_task_by_task_model(self, lifts: bool) -> None:
        world = study.World(held=40, opt=60, scorer_flip=5 / 24, drafts=1)
        rng = random.Random(5)
        base = (1 << 30) - 1  # 30 tasks pass, 30 fail
        fast = [study._train_gain(rng, 30, world, lifts=lifts) for _ in range(4000)]
        slow = []
        for _ in range(4000):
            edit = study._draft(rng, 60, world, real=lifts)
            wins, losses = study._score(rng, 60, base, edit, world.scorer_flip)
            slow.append((wins - losses) / 60)
        assert statistics.fmean(fast) == pytest.approx(statistics.fmean(slow), abs=0.006)
        assert statistics.stdev(fast) == pytest.approx(statistics.stdev(slow), rel=0.06)

    def test_the_control_grid_has_no_noise(self) -> None:
        grid = study.noise_free_grid(study.World(held=20, opt=30, scorer_flip=0.0), True)
        assert {spec.sigma for spec in grid} == {0.0}
        assert {spec.kind for spec in grid} == {"bar", "thresholdout"}
        assert len(set(grid)) == len(grid)

    def test_the_private_arm_covers_both_tests_and_only_small_epsilon(self) -> None:
        world = study.World(held=20, opt=30, scorer_flip=0.0)
        specs = study.private_specs(world, True)
        assert {spec.one_sided for spec in specs} == {True, False}
        assert all(study.pure_epsilon(20, s.sigma, s.budget) <= 2 for s in specs)

    @pytest.mark.parametrize("horizon", [3, 50])
    def test_the_grids_follow_the_loop_length(self, horizon: int) -> None:
        world = study.World(held=20, opt=30, scorer_flip=0.0, horizon=horizon)
        assert max(spec.budget for spec in study.loose_grid(world, True)) == horizon
        plain = [spec for spec in study.noise_free_grid(world, True) if spec.kind == "bar"]
        assert max(spec.cap for spec in plain) == horizon

    @pytest.mark.parametrize(
        ("noisy", "silent", "pays"),
        [(0.60, 0.55, True), (0.60, 0.59, False), (0.40, 0.10, False), (0.50, 0.48, True)],
    )
    def test_the_adoption_rule_needs_usable_power_and_a_margin(
        self, noisy: float, silent: float, pays: bool
    ) -> None:
        assert study.noise_pays(noisy, silent) is pays

    def test_breaking_the_ceiling_zeroes_the_metric(self) -> None:
        assert study.Rates(0.06, 0.9).power_under(0.05) == 0.0
        assert study.Rates(0.05, 0.9).power_under(0.05) == 0.9


class TestCli:
    def test_the_run_is_reproducible(self, tmp_path: Path) -> None:
        out = tmp_path / "rows.csv"
        argv = [sys.executable, str(STUDY_PATH), "--horizon", "2", "--sizes", "4", "8"]
        argv += ["--tune-loops", "1", "--confirm-loops", "2", "--output", str(out)]
        runs = []
        # A real process per run: worker processes import the file by path.
        for workers in ("1", "2"):
            subprocess.run([*argv, "--workers", workers], check=True, timeout=120)
            runs.append(out.read_text(encoding="utf-8"))
        assert runs[0] == runs[1]
        rows = list(csv.DictReader(runs[0].splitlines()))
        assert len(rows) == 2 * 2 * len(study.SCORER_FLIP_RATES)
        assert {row["held"] for row in rows} == {"4", "8"}
        assert all(float(row["private_epsilon"]) <= 2 for row in rows)

    @pytest.mark.parametrize("bad", [["--tune-loops", "0"], ["--true-gain", "0.6"]])
    def test_a_value_out_of_range_exits_2(self, bad: list[str], tmp_path: Path) -> None:
        with pytest.raises(SystemExit) as stop:
            study.main([*bad, "--output", str(tmp_path / "rows.csv")])
        assert stop.value.code == 2
