"""The time budget that every loop in the engine checks."""

from __future__ import annotations

import math
import time
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable

TIME = "time"
SIZE = "size"


class BudgetExceededError(Exception):
    """The engine reached its deadline or a size cap. The caller emits nothing."""

    def __init__(self, limit: str) -> None:
        super().__init__(limit)
        self.limit = limit


class Budget:
    """A deadline on an injected clock. The default is no deadline."""

    def __init__(
        self, seconds: float = math.inf, *, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self._clock = clock
        self._deadline = clock() + seconds

    def check(self) -> None:
        """Stop the work when the deadline passed.

        Raises:
            BudgetExceededError: The clock reached the deadline.
        """
        if self._clock() >= self._deadline:
            raise BudgetExceededError(TIME)
