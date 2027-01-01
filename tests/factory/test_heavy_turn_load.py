"""Tests for the heavy turn: the wait for a low load, with a load and a clock of the test."""

from __future__ import annotations

from typing import TYPE_CHECKING

from scripts.factory import heavy_turn
from tests.lib.expectations import expect_equal

if TYPE_CHECKING:
    from collections.abc import Iterator


class _Host:
    """A host whose load and clock the test sets."""

    def __init__(self, *loads: float) -> None:
        self._loads: Iterator[float] = iter(loads)
        self.now = 100.0
        self.sleeps: list[float] = []

    def load(self) -> float:
        return next(self._loads)

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds

    def clock(self) -> float:
        return self.now

    def wait(self, limit: float) -> float:
        return heavy_turn.wait_for_calm(
            14, limit, load=self.load, sleep=self.sleep, clock=self.clock
        )


def test_a_calm_host_starts_at_once() -> None:
    host = _Host(13.9)
    expect_equal(host.wait(300), 13.9)
    expect_equal(host.sleeps, [])


def test_the_limit_load_itself_is_not_calm() -> None:
    host = _Host(14.0, 13.0)
    expect_equal(host.wait(300), 13.0)
    expect_equal(host.sleeps, [5.0])


def test_the_wait_ends_when_the_load_drops() -> None:
    host = _Host(30, 20, 3)
    expect_equal(host.wait(300), 3)
    expect_equal(host.sleeps, [5.0, 5.0])


def test_the_wait_ends_at_its_limit_on_a_loaded_host() -> None:
    host = _Host(*[40.0] * 10)
    expect_equal(host.wait(12), 40.0)
    expect_equal(host.sleeps, [5.0, 5.0, 2.0])


def test_a_zero_limit_never_sleeps() -> None:
    host = _Host(40.0)
    expect_equal(host.wait(0), 40.0)
    expect_equal(host.sleeps, [])
