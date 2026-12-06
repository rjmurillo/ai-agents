"""Tests for tests.growth_meter: the peak meter restores tracing and the growth assert is exact."""

from __future__ import annotations

import tracemalloc

import pytest

from tests.growth_meter import assert_growth, peak_bytes

_MEGABYTE = 1_000_000


def test_assert_growth_passes_inside_the_limit_and_fails_past_it() -> None:
    assert_growth(100, 150, 1.5, "steps at depth (3, 4)")

    with pytest.raises(
        AssertionError, match=r"steps at depth \(3, 4\): 100\.0 then 151\.0, limit 1\.5"
    ):
        assert_growth(100, 151, 1.5, "steps at depth (3, 4)")


@pytest.mark.parametrize("small", [0, 0.5])
def test_assert_growth_raises_runtime_error_when_the_meter_saw_nothing(small: float) -> None:
    with pytest.raises(RuntimeError, match=f"the meter read {small}, so it sees nothing"):
        assert_growth(small, 5, 1.5, "steps")


def _trace(*, on: bool) -> None:
    if on and not tracemalloc.is_tracing():
        tracemalloc.start()
    elif not on and tracemalloc.is_tracing():
        tracemalloc.stop()


@pytest.mark.parametrize("outer_trace", ["off", "on"])
def test_peak_bytes_sees_a_megabyte_and_leaves_tracing_as_it_found_it(outer_trace: str) -> None:
    was_tracing = tracemalloc.is_tracing()
    outer = outer_trace == "on"

    def allocate() -> None:
        bytearray(_MEGABYTE)

    try:
        _trace(on=outer)
        peak = peak_bytes(allocate)
        after = tracemalloc.is_tracing()
    finally:
        _trace(on=was_tracing)

    assert (peak >= _MEGABYTE, after) == (True, outer), f"peak {peak} bytes, tracing {after}"


@pytest.mark.parametrize("outer_trace", ["off", "on"])
def test_peak_bytes_leaves_tracing_as_it_found_it_when_the_run_raises(outer_trace: str) -> None:
    was_tracing = tracemalloc.is_tracing()
    outer = outer_trace == "on"
    message = "the run failed"

    def fail() -> None:
        raise ValueError(message)

    try:
        _trace(on=outer)
        with pytest.raises(ValueError, match=message):
            peak_bytes(fail)
        after = tracemalloc.is_tracing()
    finally:
        _trace(on=was_tracing)

    assert after == outer
