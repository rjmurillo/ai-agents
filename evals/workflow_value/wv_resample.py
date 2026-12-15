"""Resample same-arm runs to show how far an A/A reading moves by chance.

The verdict rules live in `wv_score`. This module only draws pools of scored
runs and reads each draw with `wv_score.read_pair`. `wv_score` must not import
this module.
"""

from __future__ import annotations

import hashlib
from typing import TYPE_CHECKING

from .wv_score import LOSES, NO_READING, TIES, WINS, Band, Reading, aa_passes, cost_of, read_pair

if TYPE_CHECKING:
    from .wv_types import Doc

# One scored run in a resampling pool: tokens (None without usage), accepted, void.
Pair = tuple[int | None, bool, bool]
DRAW_BYTES = 8
_NO_COUNTS = {WINS: 0, TIES: 0, NO_READING: 0, LOSES: 0}
# Resampling keeps only the ratio of a draw, so the band edges do not matter.
_SPREAD_BAND = Band(0.5, 2.0)


class Draws:
    """A repeatable stream of sample draws for the resampling runs.

    Draw number `n` of seed `s` is the first eight bytes of SHA-256 over
    `s:n`, read as an integer, modulo the pool size. The same seed gives the
    same draws on every machine and every Python version.
    """

    def __init__(self, seed: int) -> None:
        self._seed = seed
        self._count = 0

    def index(self, size: int) -> int:
        """Draw one index below `size`.

        Returns:
            An integer from 0 to `size` minus 1.
        """
        digest = hashlib.sha256(f"{self._seed}:{self._count}".encode()).digest()
        self._count += 1
        return int.from_bytes(digest[:DRAW_BYTES], "big") % size

    def choices(self, pool: list[Pair], k: int) -> list[Pair]:
        """Draw `k` entries of `pool` with replacement.

        Returns:
            The drawn entries, in draw order.
        """
        return [pool[self.index(len(pool))] for _ in range(k)]


def _pools(runs: list[Doc]) -> dict[str, list[Pair]]:
    """Group the scored runs into (tokens or None, accepted, void) entries per track.

    Returns:
        The entries keyed by track, in track order.
    """
    pools: dict[str, list[Pair]] = {}
    for run in runs:
        tokens = run.get("tokens")
        known = int(tokens) if tokens is not None else None
        pools.setdefault(run["track"], []).append(
            (known, bool(run.get("accepted")), bool(run.get("void")))
        )
    return dict(sorted(pools.items()))


def _draw_reading(rng: Draws, pool: list[Pair], size: int, band: Band) -> Reading:
    """Draw two groups from `pool`, total each with `cost_of`, and `read_pair` them.

    Returns:
        The reading of the first group against the second.
    """
    costs = []
    for _ in range(2):
        group = rng.choices(pool, k=size)
        costs.append(cost_of([{"tokens": t, "accepted": a, "void": v} for t, a, v in group]))
    return read_pair(costs[0], costs[1], band)


def aa_spread(runs: list[Doc], size: int, draws: int, seed: int) -> dict[str, Doc]:
    """Resample same-arm runs to show how far an A/A ratio moves by chance.

    `runs` are scored runs of one arm on one harness. For each track, draw two
    groups of `size` runs with replacement, `draws` times, and read one group
    against the other with `read_pair`. Return per track the sorted ratios and
    the count of draws with no quotient (the reading holds no ratio). The
    registered band comes from these ratios before any scored run.

    Returns:
        Per track, a document with `pool`, `accepted`, `ratios`, and `no_quotient`.
    """
    rng = Draws(seed)
    spread: dict[str, Doc] = {}
    for track, pool in _pools(runs).items():
        readings = [_draw_reading(rng, pool, size, _SPREAD_BAND) for _ in range(draws)]
        ratios = [r.ratio for r in readings if r.ratio is not None]
        spread[track] = {
            "pool": len(pool),
            "accepted": sum(1 for _, ok, void in pool if ok and not void),
            "ratios": sorted(ratios),
            "no_quotient": len(readings) - len(ratios),
        }
    return spread


def aa_hold(runs: list[Doc], size: int, draws: int, seed: int, band: Band) -> Doc:
    """Simulate the A/A control on the scored runs of one arm on one harness.

    For every track each draw resamples two groups of `size` runs with
    replacement and reads one against the other with `read_pair`, as
    `aa_control` does. The share `all_tie / draws` estimates how often a true
    A/A passes under `band`. A draw is inside when every reading is `ties` or
    `no reading`.

    Returns:
        A document with the verdict counts per track, `all_tie` (the count of
        draws that are inside on every track), and `draws`.
    """
    rng = Draws(seed)
    pools = _pools(runs)
    tracks = {track: dict(_NO_COUNTS) for track in pools}
    all_tie = 0
    for _ in range(draws):
        verdicts = []
        for track, counts in tracks.items():
            verdict = _draw_reading(rng, pools[track], size, band).verdict
            counts[verdict] += 1
            verdicts.append(verdict)
        all_tie += aa_passes(verdicts)
    return {"tracks": tracks, "all_tie": all_tie, "draws": draws}


def quantile(ordered: list[float], q: float) -> float | None:
    """Find the nearest-rank quantile of a sorted list.

    Returns:
        The quantile value, or None when the list is empty.
    """
    if not ordered:
        return None
    return ordered[min(len(ordered) - 1, max(0, round(q * (len(ordered) - 1))))]
