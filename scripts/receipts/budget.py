"""The time budget that every loop in the engine checks."""

from __future__ import annotations

import time
from collections.abc import Callable


class BudgetExceededError(Exception):
    """The engine reached its deadline or a size cap. The caller emits nothing."""


class Budget:
    """A deadline on an injected clock. ``None`` seconds means no deadline."""

    def __init__(
        self, seconds: float | None = None, *, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self._clock = clock
        self._deadline = None if seconds is None else clock() + seconds

    def check(self) -> None:
        """Raise ``BudgetExceededError`` when the deadline passed."""
        if self._deadline is not None and self._clock() >= self._deadline:
            raise BudgetExceededError("time")
