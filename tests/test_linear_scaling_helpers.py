"""Tests for tests/linear_scaling_helpers.py: a ratio check, not a wall-time budget."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from tests import linear_scaling_helpers as helpers
from tests.lib.expectations import expect_equal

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


def test_a_clock_reading_sets_the_growth_ratio_and_the_message() -> None:
    """The clock sees each workload once per repeat, and its readings give the ratio."""
    seen: list[Callable[[], None]] = []
    costs = {helpers.SMALL_SCALE: 10.0, helpers.LARGE_SCALE: 1000.0}
    repeats = 2
    order: list[int] = []

    def prepare(scale: int) -> Callable[[], None]:
        def run() -> None:
            order.append(scale)

        return run

    def clock(workload: Callable[[], None]) -> float:
        seen.append(workload)
        workload()
        return costs[order[-1]]

    with pytest.raises(
        AssertionError, match=r"counted grew 100\.0x for 4x the input \(10 to 1000\)"
    ):
        helpers.assert_linear_growth(prepare, repeats=repeats, label="counted", clock=clock)

    expected = [helpers.SMALL_SCALE, helpers.LARGE_SCALE] * repeats
    if len(seen) != len(expected) or order != expected:
        pytest.fail(f"the clock saw {len(seen)} workloads, ran in order {order}")


def test_a_clock_with_linear_growth_passes() -> None:
    costs = {helpers.SMALL_SCALE: 5000.0, helpers.LARGE_SCALE: 20000.0}
    scale_of: dict[int, int] = {}

    def prepare(scale: int) -> Callable[[], None]:
        def run() -> None:
            pass

        scale_of[id(run)] = scale
        return run

    helpers.assert_linear_growth(prepare, repeats=1, clock=lambda run: costs[scale_of[id(run)]])


def _scripted_clock(monkeypatch: pytest.MonkeyPatch, *readings: float) -> list[float]:
    """Script the clock.

    Returns:
        The readings that the code under test did not take yet.
    """
    left = list(readings)
    monkeypatch.setattr("tests.linear_scaling_helpers._seconds", lambda _workload: left.pop(0))
    return left


def test_the_recheck_passes_a_linear_case_after_one_round(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    left = _scripted_clock(monkeypatch, 0.02, 0.08, 9.0)
    helpers.assert_linear_growth_rechecked(_linear)
    expect_equal(left, [9.0])


def test_the_recheck_forgives_one_disturbed_reading(monkeypatch: pytest.MonkeyPatch) -> None:
    # The first two readings are the ones that failed on main in run 53260794411.
    left = _scripted_clock(monkeypatch, 0.0222, 0.4423, *[0.0222, 0.09] * 3)
    helpers.assert_linear_growth_rechecked(_linear)
    expect_equal(left, [])


def test_the_recheck_still_fails_a_case_that_grows_too_fast_every_time(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    left = _scripted_clock(monkeypatch, *[0.02, 0.32] * 4)
    with pytest.raises(AssertionError, match=r"spinner grew 16\.0x for 4x the input"):
        helpers.assert_linear_growth_rechecked(_linear, label="spinner")
    expect_equal(left, [])


def test_the_recheck_does_not_repeat_a_workload_that_fails_its_own_assertion() -> None:
    runs: list[int] = []

    def prepare(scale: int) -> Callable[[], None]:
        def run() -> None:
            runs.append(scale)
            if len(runs) == 1:
                message = "wrong result on the first call"
                raise AssertionError(message)

        return run

    with pytest.raises(AssertionError, match="wrong result on the first call"):
        helpers.assert_linear_growth_rechecked(prepare)
    expect_equal(runs, [helpers.SMALL_SCALE])
