"""Tests for the tuning, the controls, and the tables of the ADR-087 study (#7685)."""

from __future__ import annotations

import csv
import math
import statistics
from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest

from scripts.utils.resampling import sample_stream
from tests.lib.expectations import expect, expect_equal
from tests.lib.thresholdout_study import ANALYSIS, CEILING, NOISY, USABLE, sim, study, summary

if TYPE_CHECKING:
    from pathlib import Path


def _fake_run(monkeypatch: pytest.MonkeyPatch, rates: dict[str, tuple[float, float]]):
    # Record what each arm tunes on. The measured rate depends on the arm alone.
    calls = SimpleNamespace(tuned=[], seeds=set())

    def tune(_world, specs, **_run):
        specs = list(specs)
        calls.tuned.append(specs)
        return study.Tuned(specs[0], sim.Rates(0.0, 0.5))

    def measure(_world, spec, **run):
        calls.seeds.add(run["seed"])
        noisy = "noisy" if spec.sigma else "silent"
        return sim.Rates(*rates[spec.kind if spec.kind != "thresholdout" else noisy])

    monkeypatch.setattr(study, "tune", tune)
    monkeypatch.setattr(study, "measure", measure)
    cell = study.Cell(study.Plan(), "deterministic", 20, no_loss=True)
    return study.run_cell(cell), calls


RATES = {
    "gate": (0.3, 0.9),
    "noisy": (0.04, 0.8),
    "silent": (0.04, 0.6),
    "one_bit": (0.04, 0.4),
}


def test_a_cell_confirms_on_the_other_seed_and_flags_each_arm(monkeypatch) -> None:
    row, calls = _fake_run(monkeypatch, RATES)
    expect_equal(calls.seeds, {study.CONFIRM_SEED})
    usable = [arm for arm in summary.ARMS if row[f"{arm}_usable"]]
    # The gate has power, but it breaks the ceiling.
    expect_equal(usable, ["thresholdout", "private", "noise_free"])
    expect_equal(row["thresholdout_power"], 0.8)
    expect_equal(row["noise_free_power"], 0.6)


@pytest.mark.parametrize(("silent", "pays"), [(0.6, True), (0.79, False), (0.9, False)])
def test_a_cell_compares_noise_with_its_zero_noise_twin(
    monkeypatch: pytest.MonkeyPatch, *, silent: float, pays: bool
) -> None:
    row, _ = _fake_run(monkeypatch, RATES | {"silent": (0.04, silent)})
    expect_equal(row["noise_pays"], pays)


def test_a_cell_gives_the_control_as_many_tries_as_the_noisy_arm(monkeypatch) -> None:
    row, calls = _fake_run(monkeypatch, RATES)
    silent = [specs for specs in calls.tuned if not any(spec.sigma for spec in specs)]
    noisy = [specs for specs in calls.tuned if all(spec.sigma for spec in specs)]
    expect_equal(len(silent) + len(noisy), len(calls.tuned))
    # One call per grid, and one more for the finer settings near the best one.
    grids = len(study.ITERATIONS)
    kinds = [{spec.kind for spec in specs} for specs in silent]
    silent_calls = [{"thresholdout"}] * grids + [{"bar"}, {"thresholdout"}]
    expect_equal(kinds, [*silent_calls, {"one_bit"}, {"one_bit"}])
    expect(len(noisy) > grids, "the noisy arm gets its finer settings too")
    expect_equal(row["noise_free_sigma"], 0)
    expect(row["private_epsilon"] <= study.PRIVATE_EPSILON, "the private arm must be private")


@pytest.mark.parametrize("held", study.HELD_OUT_SIZES)
def test_the_finer_bars_leave_no_task_step_untried(held: int) -> None:
    bars = sorted({spec.bar for spec in study.nearby(sim.Spec("bar", cap=10, bar=0.1), held)})
    steps = [bar * held - 0.5 for bar in bars]
    first = max(0, math.floor((0.1 - study.BAR_REACH) * held))
    expect_equal(steps, pytest.approx(range(first, first + len(bars))))
    expect(bars[-1] >= 0.1 + study.BAR_REACH - 1 / held, f"the bars stop at {bars[-1]}")


def test_the_finer_settings_keep_the_mechanism_and_never_add_looks() -> None:
    noisy = sim.Spec("thresholdout", bar=0.2, sigma=0.01, budget=10)
    near = study.nearby(noisy, 80)
    expect_equal({(spec.sigma, spec.budget) for spec in near}, {(0.01, 10), (0.01, 8)})
    plain = study.nearby(sim.Spec("one_bit", cap=10, bar=0.2), 80)
    expect_equal({(spec.kind, spec.cap) for spec in plain}, {("one_bit", 10), ("one_bit", 8)})


def test_a_power_tie_goes_to_the_safer_setting() -> None:
    unsafe = study.Tuned(sim.Spec("bar"), sim.Rates(0.35, 0.0))
    safe = study.Tuned(sim.Spec("bar", bar=0.6), sim.Rates(0.0, 0.0))
    expect_equal(study.best_of([unsafe, safe]), safe)


def test_a_repeated_setting_takes_one_finalist_place(monkeypatch: pytest.MonkeyPatch) -> None:
    runs = []

    def fake(_world, spec, **_run):
        runs.append(spec)
        return sim.Rates(0.0, 0.5)

    monkeypatch.setattr(study, "measure", fake)
    study.tune(None, [sim.Spec("bar")] * 5, loops=100)
    # One screen and one full run.
    expect_equal(runs, [sim.Spec("bar")] * 2)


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


def test_the_least_unsafe_setting_wins_when_none_is_safe(monkeypatch: pytest.MonkeyPatch) -> None:
    # A run that stops early shows 0.05 for the worse setting and 0.06 for the other.
    worse, better = (sim.Spec("bar", bar=bar) for bar in (0.1, 0.2))
    partial = {worse: sim.Rates(0.05, 0.0), better: sim.Rates(0.06, 0.0)}
    complete = {worse: 0.30, better: 0.07}
    monkeypatch.setattr(study, "measure", lambda _world, spec, **_run: partial[spec])
    monkeypatch.setattr(study, "worst_false_accept", lambda _world, spec, **_run: complete[spec])
    chosen = study.tune(None, [worse, better], loops=100)
    expect_equal((chosen.spec, chosen.rates.false_accept), (better, 0.07))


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


def test_the_control_grids_have_no_noise() -> None:
    world = sim.World(held=20, opt=30, scorer_flip=0.0)
    grids = study.noise_free_grids(world, no_loss=True)
    expect_equal({spec.sigma for specs in grids for spec in specs}, {0.0})
    expect_equal(len(grids), len(study.ITERATIONS) + 1)


def test_the_private_arm_covers_both_tests_and_only_small_epsilon() -> None:
    world = sim.World(held=20, opt=30, scorer_flip=0.0)
    specs = [spec for specs in study.private_grids(world, no_loss=True) for spec in specs]
    expect_equal({spec.one_sided for spec in specs}, {True, False})
    largest = max(sim.pure_epsilon(20, spec.sigma, spec.budget) for spec in specs)
    expect_equal(largest, pytest.approx(study.PRIVATE_EPSILON))


@pytest.mark.parametrize("horizon", [3, 50])
def test_the_grids_follow_the_loop_length(horizon: int) -> None:
    world = sim.World(held=20, opt=30, scorer_flip=0.0, horizon=horizon)
    expect_equal(max(spec.budget for spec in study.loose_grid(world, no_loss=True)), horizon)
    expect_equal(max(spec.cap for spec in study.plain_grid(world, "bar", no_loss=True)), horizon)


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


def test_a_row_holds_the_exact_settings_behind_its_rates() -> None:
    plan = study.Plan(horizon=2, tune_loops=20, confirm_loops=200)
    row = study.run_cell(study.Cell(plan, "noisy", 8, no_loss=True))
    world = sim.World(8, study.optimize_size(8), NOISY, horizon=2)
    names = ("cap", "threshold", "sigma", "budget", "one_sided")
    for arm in ("thresholdout", "private", "noise_free", "one_bit"):
        settings = {name: row[f"{arm}_{name}"] for name in names}
        spec = sim.Spec(row[f"{arm}_kind"], bar=row[f"{arm}_accept_bar"], **settings)
        again = sim.measure(world, spec, loops=200, seed=study.CONFIRM_SEED)
        expect_equal(tuple(again), (row[f"{arm}_false_accept"], row[f"{arm}_power"]))


@pytest.mark.parametrize(
    "bad",
    [
        ["--tune-loops", "0"],
        ["--true-gain", "0.6"],
        ["--sizes", "1"],
        ["--output", "no-such-folder/rows.csv"],
    ],
)
def test_bad_input_exits_2_before_any_cell_runs(
    bad: list[str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(study, "run_study", lambda *_args, **_run: pytest.fail("a cell ran"))
    with pytest.raises(SystemExit) as stop:
        study.main(["--output", str(tmp_path / "rows.csv"), *bad])
    expect_equal(stop.value.code, 2)


# The published tables


def test_the_analysis_holds_the_tables_that_the_rows_give() -> None:
    analysis = ANALYSIS
    name = "7685-thresholdout-noise-parameter-study"
    text = (analysis / f"{name}.md").read_text(encoding="utf-8")
    rows = summary.load(analysis / f"{name}.csv")
    expect_equal(len(rows), 5 * 4 * len(study.HELD_OUT_SIZES))
    missing = [title for title, table in summary.tables(rows).items() if table not in text]
    expect_equal(missing, [])


def test_a_run_is_found_by_its_settings_and_not_by_its_place() -> None:
    rows = [{"horizon": horizon, "true_gain": "0.2"} for horizon in ("3", "10", "10")]
    expect_equal([len(summary.one_run(rows, horizon)) for horizon in (10, 3)], [2, 1])
    with pytest.raises(ValueError, match="no rows with 50 candidates"):
        summary.one_run(rows, 50)


def test_a_win_needs_usable_power_and_a_feasible_rate() -> None:
    def row(noisy: float, false_accept: float, silent: float) -> dict[str, str]:
        return {
            "a_power": str(noisy),
            "a_false_accept": str(false_accept),
            "b_power": str(silent),
            "b_false_accept": "0",
        }

    cells = [row(0.6, 0.0, 0.5), row(0.6, 0.06, 0.1), row(0.4, 0.0, 0.1), row(0.6, 0.0, 0.59)]
    expect_equal([summary.wins([cell], "a", "b") for cell in cells], [1, 0, 0, 0])


def test_the_summary_command_prints_every_table(capsys: pytest.CaptureFixture[str]) -> None:
    rows = ANALYSIS / "7685-thresholdout-noise-parameter-study.csv"
    expect_equal(summary.main([str(rows)]), 0)
    printed = capsys.readouterr().out
    expect_equal(printed.count("\n## ") + 1, len(summary.tables(summary.load(rows))))
