"""Types of the scorer: the ratio band, the totals of one cell, and one reading.

The verdict rules that use them are in `wv_score_read`. The terms are in the
docstring of `wv_score`.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, NamedTuple, Self

from .wv_score_gate import JUDGED

if TYPE_CHECKING:
    from .wv_types import Doc

WINS, TIES, LOSES = "wins", "ties", "loses"
NO_READING = "no reading"
Key = tuple[str, str, str]
Slot = tuple[str, str, str, str, int]


class _BandFields(NamedTuple):
    lo: float
    hi: float
    min_accepted: int = 1
    count_alpha: float = 0.001


class Band(_BandFields):
    """Ratio band, floor, and the level of the count rule.

    A ratio strictly inside (lo, hi) reads as a tie.
    """

    __slots__ = ()

    def __new__(
        cls, lo: float, hi: float, min_accepted: int = 1, count_alpha: float = 0.001
    ) -> Self:
        """Build a band.

        Returns:
            The band.

        Raises:
            ValueError: When `lo` and `hi` do not satisfy 0 < lo < 1 < hi,
                `min_accepted` is below 1, or `count_alpha` is not inside (0, 1).
        """
        if not 0 < lo < 1 < hi:
            msg = f"band needs 0 < lo < 1 < hi, got ({lo}, {hi})"
            raise ValueError(msg)
        if min_accepted < 1:
            msg = f"band needs min_accepted >= 1, got {min_accepted}"
            raise ValueError(msg)
        if not 0 < count_alpha < 1:
            msg = f"band needs 0 < count_alpha < 1, got {count_alpha}"
            raise ValueError(msg)
        return super().__new__(cls, lo, hi, min_accepted, count_alpha)


class Rule(NamedTuple):
    """The reading rule: the verdict band and the acceptance that the costs count under."""

    band: Band
    acceptance: str


def band_of(cfg: Doc) -> Band:
    """Build the registered band from `protocol.json`. Every field is required.

    Returns:
        The band with its floor of accepted outcomes.
    """
    band = cfg["band"]
    return Band(
        float(band["lo"]),
        float(band["hi"]),
        int(band["min_accepted"]),
        float(band["count_alpha"]),
    )


class TrackCost(NamedTuple):
    """Totals of one arm on one track of one harness.

    `accepted` counts under `acceptance`. The field default is `judged` only so
    that a cell built by hand keeps working: `cost_of` and `track_costs` take
    the acceptance as a required argument, and the readers refuse a mismatch.
    """

    runs: int
    accepted: int
    tokens_low: int
    tokens_high: int
    missing_usage: int
    dollars: float | None
    rework_items: int
    skill_started: int
    seconds: float
    acceptance: str = JUDGED

    def cpao(self, *, high: bool = False) -> float | None:
        """Return tokens per accepted outcome, or None with zero accepted.

        Returns:
            Tokens divided by accepted outcomes, or None.
        """
        if self.accepted == 0:
            return None
        return (self.tokens_high if high else self.tokens_low) / self.accepted

    def dollars_per_accepted(self) -> float | None:
        if self.accepted == 0 or self.dollars is None:
            return None
        return self.dollars / self.accepted


class Reading(NamedTuple):
    """One arm against base on one track.

    `ratio` is the ratio under recorded usage, or the ratio of the usage reading
    that gave the verdict when recorded usage has none (see `read_pair`).
    `ratio_high` is the ratio with the high usage of the arm.
    """

    verdict: str
    ratio: float | None
    ratio_high: float | None
    flagged: bool
    note: str
