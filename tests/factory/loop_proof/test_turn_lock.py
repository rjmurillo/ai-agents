"""The heavy turn and the sandbox of the loop proof name the same lock file."""

from __future__ import annotations

from pathlib import Path

from scripts.factory import heavy_turn
from scripts.factory.loop_proof import sandbox
from tests.lib.expectations import expect_equal


def test_the_heavy_turn_takes_the_lock_that_the_sandbox_replaces() -> None:
    expect_equal(heavy_turn.LOCK, Path.home() / sandbox.TURN_LOCK)
