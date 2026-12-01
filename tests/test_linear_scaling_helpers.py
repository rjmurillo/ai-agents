"""Tests for tests/linear_scaling_helpers.py: a ratio check, not a wall-time budget."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from tests import linear_scaling_helpers as helpers

if TYPE_CHECKING:
    from collections.abc import Callable

_STEPS = 1_000_000


def _spin(steps: int) -> None:
    for _ in range(steps):
        pass


def _linear(scale: int) -> Callable[[], None]:
    return lambda: _spin(_STEPS * scale)


def _quadratic(scale: int) -> Callable[[], None]:
    return lambda: _spin(_STEPS * scale * scale)


def test_linear_workload_passes() -> None:
    helpers.assert_linear_growth(_linear)


def test_quadratic_workload_fails_and_names_the_growth() -> None:
    with pytest.raises(AssertionError, match=r"spinner grew \d+\.\dx for 4x the input"):
        helpers.assert_linear_growth(_quadratic, repeats=1, label="spinner")


def _fake_clock(monkeypatch: pytest.MonkeyPatch, small: float, large: float) -> None:
    times = iter([small, large])
    monkeypatch.setattr("tests.linear_scaling_helpers._seconds", lambda _workload: next(times))


def test_a_small_run_under_the_noise_floor_gets_the_floor_as_its_base(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # 0.001 s to 0.05 s is 50x, but 0.05 s is under the floor (0.01 s) times the cap (8).
    _fake_clock(monkeypatch, small=0.001, large=0.05)
    helpers.assert_linear_growth(_linear, repeats=1)


def test_a_small_run_over_the_noise_floor_gets_no_help_from_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _fake_clock(monkeypatch, small=0.02, large=0.2)
    with pytest.raises(AssertionError, match=r"workload grew 10\.0x"):
        helpers.assert_linear_growth(_linear, repeats=1)


def test_the_cap_sits_between_linear_and_quadratic_growth() -> None:
    ratio = helpers.LARGE_SCALE / helpers.SMALL_SCALE
    assert ratio < helpers.GROWTH_CAP < ratio**2


def test_prepare_runs_once_per_scale_and_the_workload_once_per_repeat() -> None:
    calls: list[tuple[str, int]] = []

    def prepare(scale: int) -> Callable[[], None]:
        calls.append(("prepare", scale))
        return lambda: calls.append(("run", scale))

    helpers.assert_linear_growth(prepare, repeats=2)
    assert calls[:2] == [("prepare", helpers.SMALL_SCALE), ("prepare", helpers.LARGE_SCALE)]
    assert calls[2:] == [
        ("run", helpers.SMALL_SCALE),
        ("run", helpers.LARGE_SCALE),
        ("run", helpers.SMALL_SCALE),
        ("run", helpers.LARGE_SCALE),
    ]
