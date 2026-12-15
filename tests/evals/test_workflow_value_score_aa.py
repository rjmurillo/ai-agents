"""Tests for evals/workflow-value/wv_score.py: the same-arm resampling that sets the A/A band.

Expected values are worked by hand in each test, not read back from the module.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

REPO = Path(__file__).resolve().parents[2]
EVAL_DIR = REPO / "evals" / "workflow-value"


def _load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        f"workflow_value_score_aa_{name}", EVAL_DIR / f"{name}.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses look the module up by name
    spec.loader.exec_module(module)
    return module


ws = _load("wv_score")
BAND = ws.Band(0.8, 1.25)


def row(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "harness": "claude",
        "arm": "base",
        "fixture": "f1",
        "track": "t1",
        "rep": 1,
        "attempt": 1,
        "void": False,
        "tokens": 100,
        "cost_usd": 0.5,
        "accepted": True,
        "rework_items": 0,
        "started_skills": [],
        "elapsed_s": 1.0,
    }
    base.update(overrides)
    return base


def tc(accepted: int, low: int, high: int | None = None, missing: int = 0) -> Any:
    return ws.TrackCost(
        runs=max(accepted, 1) + missing,
        accepted=accepted,
        tokens_low=low,
        tokens_high=low if high is None else high,
        missing_usage=missing,
        dollars=None,
        rework_items=0,
        skill_started=0,
        seconds=0.0,
    )


# ---------------------------------------------------------------- score_run


RUBRIC = ["r1", "r2"]


def test_aa_spread_identical_accepted_runs_give_ratio_one():
    runs = [row(track="t1", tokens=200, accepted=True) for _ in range(4)]
    cell = ws.aa_spread(runs, size=3, draws=50, seed=1)["t1"]
    assert cell["pool"] == 4
    assert cell["accepted"] == 4
    assert cell["no_quotient"] == 0
    assert cell["ratios"] == [1.0] * 50


def test_aa_spread_zero_accepted_gives_no_quotient_for_every_draw():
    runs = [row(track="t1", tokens=200, accepted=False) for _ in range(3)]
    cell = ws.aa_spread(runs, size=2, draws=20, seed=1)["t1"]
    assert cell["ratios"] == []
    assert cell["no_quotient"] == 20


def test_aa_spread_mixed_pool_counts_every_draw_once():
    # Groups of one run: a quotient exists only when both draws are the accepted
    # run, and then both groups cost 100, so each ratio is exactly 1.0.
    runs = [row(tokens=100, accepted=True), row(rep=2, tokens=300, accepted=False)]
    cell = ws.aa_spread(runs, size=1, draws=400, seed=7)["t1"]
    assert set(cell["ratios"]) == {1.0}
    assert len(cell["ratios"]) + cell["no_quotient"] == 400
    assert 0 < cell["no_quotient"] < 400


def test_aa_spread_skips_runs_without_usage_and_splits_tracks():
    runs = [
        row(track="a", tokens=None, accepted=True),
        row(track="a", rep=2, tokens=50, accepted=True),
        row(track="b", tokens=70, accepted=True),
    ]
    spread = ws.aa_spread(runs, size=2, draws=5, seed=3)
    assert sorted(spread) == ["a", "b"]
    assert spread["a"]["pool"] == 1
    assert spread["b"]["pool"] == 1


def test_aa_spread_is_sorted_and_repeats_for_one_seed():
    runs = [row(rep=i, tokens=100 * i, accepted=i != 2) for i in range(1, 6)]
    first = ws.aa_spread(runs, size=4, draws=200, seed=11)["t1"]
    again = ws.aa_spread(runs, size=4, draws=200, seed=11)["t1"]
    other = ws.aa_spread(runs, size=4, draws=200, seed=12)["t1"]
    assert first == again
    assert first["ratios"] == sorted(first["ratios"])
    assert first["ratios"] != other["ratios"]
    assert first["ratios"][0] < 1.0 < first["ratios"][-1]


def test_aa_spread_empty_input_gives_no_track():
    assert ws.aa_spread([], size=3, draws=10, seed=1) == {}


@pytest.mark.parametrize(
    ("q", "expected"), [(0.0, 1.0), (0.25, 2.0), (0.5, 3.0), (1.0, 5.0), (1.7, 5.0), (-1.0, 1.0)]
)
def test_quantile_nearest_rank(q: float, expected: float):
    assert ws.quantile([1.0, 2.0, 3.0, 4.0, 5.0], q) == expected


def test_quantile_empty_is_none():
    assert ws.quantile([], 0.5) is None


def test_aa_hold_identical_runs_always_tie():
    runs = [row(track=t, rep=i, tokens=200, accepted=True) for t in ("a", "b") for i in (1, 2)]
    held = ws.aa_hold(runs, size=3, draws=40, seed=1, band=BAND)
    assert held["draws"] == 40 and held["all_tie"] == 40
    assert held["tracks"] == {
        "a": {"wins": 0, "ties": 40, "loses": 0},
        "b": {"wins": 0, "ties": 40, "loses": 0},
    }


def test_aa_hold_zero_accepted_on_both_sides_is_a_tie():
    runs = [row(rep=i, tokens=200, accepted=False) for i in (1, 2)]
    held = ws.aa_hold(runs, size=2, draws=25, seed=1, band=BAND)
    assert held["all_tie"] == 25


def test_aa_hold_counts_a_one_sided_zero_as_a_failed_control():
    # Groups of one run from a pool with one accepted and one rejected run:
    # a draw ties only when both groups hold the same run.
    runs = [row(tokens=100, accepted=True), row(rep=2, tokens=100, accepted=False)]
    held = ws.aa_hold(runs, size=1, draws=600, seed=3, band=BAND)
    counts = held["tracks"]["t1"]
    assert counts["wins"] > 0 and counts["loses"] > 0
    assert counts["wins"] + counts["ties"] + counts["loses"] == 600
    assert held["all_tie"] == counts["ties"]
    assert 200 < counts["ties"] < 400  # the expected share is one half


def test_aa_hold_one_noisy_track_lowers_the_all_tie_count_only():
    steady = [row(track="steady", rep=i, tokens=100) for i in (1, 2, 3)]
    noisy = [row(track="noisy", rep=i, tokens=t) for i, t in enumerate((10, 1000, 100_000), 1)]
    held = ws.aa_hold(steady + noisy, size=2, draws=300, seed=9, band=BAND)
    assert held["tracks"]["steady"]["ties"] == 300
    assert held["tracks"]["noisy"]["ties"] < 300
    assert held["all_tie"] == held["tracks"]["noisy"]["ties"]


def test_aa_hold_wider_band_never_passes_less_and_empty_input_never_passes():
    runs = [row(rep=i, tokens=t) for i, t in enumerate((80, 100, 120, 150), 1)]
    narrow = ws.aa_hold(runs, size=3, draws=400, seed=5, band=ws.Band(0.95, 1.05))
    wide = ws.aa_hold(runs, size=3, draws=400, seed=5, band=ws.Band(0.5, 2.0))
    assert narrow["all_tie"] < wide["all_tie"] == 400
    assert ws.aa_hold([], size=3, draws=10, seed=1, band=BAND)["all_tie"] == 0
