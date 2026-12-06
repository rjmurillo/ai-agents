"""Tests for tests.step_meter: it counts steps under a root, in proportion, and nowhere else."""

from __future__ import annotations

import importlib.util
import sys
import tracemalloc
from typing import TYPE_CHECKING

import pytest

from tests.step_meter import assert_growth, peak_bytes, steps_in

if TYPE_CHECKING:
    from pathlib import Path
    from types import ModuleType

_SOURCE = """\
import re


def spin(count):
    total = 0
    for number in range(count):
        total += number
    return total


def match(text):
    return re.search(r"a*b", text)
"""
_LOW_RATIO = 1.8
_HIGH_RATIO = 2.2
_MEGABYTE = 1_000_000


def _load(tmp_path: Path) -> ModuleType:
    """Import a small module whose code lives under ``tmp_path``.

    Returns:
        The imported module.
    """
    path = tmp_path / "meter_subject.py"
    path.write_text(_SOURCE, encoding="utf-8")
    spec = importlib.util.spec_from_file_location("meter_subject", path)
    if spec is None or spec.loader is None:
        pytest.fail("the subject module has no import spec")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_a_loop_under_the_root_counts_in_proportion_to_its_size(tmp_path: Path) -> None:
    subject = _load(tmp_path)

    small = steps_in(lambda: subject.spin(1000), tmp_path)
    large = steps_in(lambda: subject.spin(2000), tmp_path)

    if not _LOW_RATIO <= large / small <= _HIGH_RATIO:
        pytest.fail(f"doubling the loop must double the steps: {small} then {large}")


def test_a_c_call_under_the_root_costs_the_same_steps_whatever_its_input(tmp_path: Path) -> None:
    subject = _load(tmp_path)

    short = steps_in(lambda: subject.match("a" * 100 + "c"), tmp_path)
    long = steps_in(lambda: subject.match("a" * 100_000 + "c"), tmp_path)

    if short != long:
        pytest.fail(f"a regex match is one C call, so its steps must not grow: {short} then {long}")


def test_instructions_outside_the_root_are_not_counted(tmp_path: Path) -> None:
    subject = _load(tmp_path)

    elsewhere = steps_in(lambda: subject.spin(1000), tmp_path / "elsewhere")
    no_roots = steps_in(lambda: subject.spin(1000))

    if elsewhere != 0 or no_roots != 0:
        pytest.fail(f"nothing runs under that root: counted {elsewhere} and {no_roots}")


def test_the_tool_id_is_freed_when_the_call_raises(tmp_path: Path) -> None:
    def boom() -> None:
        message = "boom"
        raise ValueError(message)

    with pytest.raises(ValueError, match="boom"):
        steps_in(boom, tmp_path)

    taken = [tool for tool in (3, 4) if sys.monitoring.get_tool(tool) is not None]
    if taken:
        pytest.fail(f"monitoring tool ids {taken} stayed taken after the call raised")


def test_it_refuses_to_run_when_both_tool_ids_are_taken(tmp_path: Path) -> None:
    try:
        sys.monitoring.use_tool_id(3, "holder-three")
        sys.monitoring.use_tool_id(4, "holder-four")
        with pytest.raises(RuntimeError, match="both taken"):
            steps_in(lambda: None, tmp_path)
    finally:
        sys.monitoring.free_tool_id(3)
        sys.monitoring.free_tool_id(4)


def test_assert_growth_passes_inside_the_limit_and_fails_past_it() -> None:
    assert_growth(100, 150, 1.5, "steps at depth (3, 4)")

    with pytest.raises(
        AssertionError, match=r"steps at depth \(3, 4\): 100\.0 then 151\.0, limit 1\.5"
    ):
        assert_growth(100, 151, 1.5, "steps at depth (3, 4)")


def test_assert_growth_fails_through_pytest_fail_when_the_meter_saw_nothing() -> None:
    with pytest.raises(pytest.fail.Exception, match="the meter read 0, so it sees nothing"):
        assert_growth(0, 5, 1.5, "steps")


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

    assert (peak >= _MEGABYTE, after) == (True, outer)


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
