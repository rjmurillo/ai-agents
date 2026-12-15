"""Score runs, pair arms, and read verdicts. Pure functions, no I/O.

Terms:

  accepted outcome   every deterministic check passes and the judge passes
                     every rubric item. No judge result means every rubric
                     item fails.
  rework items       the count of failed checks plus failed rubric items. It
                     is the registered proxy for human correction. Minutes
                     are not measured.
  cost               total tokens: input, output, cache read, cache creation.
  cost per accepted  the arm's total cost on a track divided by its accepted
  outcome (CPAO)     outcomes on that track. With zero accepted outcomes there
                     is no quotient.

Verdict for an arm against base on one track, with band (lo, hi):

  both arms have zero accepted outcomes    ties (no quotient)
  arm zero, base above zero                loses
  arm above zero, base zero                wins
  ratio = arm CPAO / base CPAO: ratio <= lo wins, ratio >= hi loses, else ties

A run with no usage record (a timeout) enters the cost twice: once as zero
and once as the largest cost of a run in the same arm and track. When the two
readings give different verdicts, the one less favorable to the arm stands and
the verdict is flagged.
"""

from __future__ import annotations

import random
from collections import defaultdict
from typing import TYPE_CHECKING, NamedTuple, Self

if TYPE_CHECKING:
    from .wv_types import Doc

WINS, TIES, LOSES = "wins", "ties", "loses"
_RANK = {WINS: 0, TIES: 1, LOSES: 2}
Key = tuple[str, str, str]


class _BandFields(NamedTuple):
    lo: float
    hi: float


class Band(_BandFields):
    """Ratio band. A ratio strictly inside (lo, hi) reads as a tie."""

    __slots__ = ()

    def __new__(cls, lo: float, hi: float) -> Self:
        """Build a band.

        Returns:
            The band.

        Raises:
            ValueError: When `lo` and `hi` do not satisfy 0 < lo < 1 < hi.
        """
        if not 0 < lo < 1 < hi:
            msg = f"band needs 0 < lo < 1 < hi, got ({lo}, {hi})"
            raise ValueError(msg)
        return super().__new__(cls, lo, hi)


class TrackCost(NamedTuple):
    """Totals of one arm on one track of one harness."""

    runs: int
    accepted: int
    tokens_low: int
    tokens_high: int
    missing_usage: int
    dollars: float | None
    rework_items: int
    skill_started: int
    seconds: float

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
    """One arm against base on one track."""

    verdict: str
    ratio: float | None
    ratio_high: float | None
    flagged: bool
    note: str


def score_run(
    checks: dict[str, bool], judge: dict[str, bool] | None, rubric_ids: list[str]
) -> tuple[bool, int]:
    """Return (accepted, rework items) for one run."""
    judged = {item: bool(judge.get(item, False)) if judge else False for item in rubric_ids}
    failed = sum(1 for ok in checks.values() if not ok) + sum(1 for ok in judged.values() if not ok)
    return failed == 0 and bool(checks), failed


def scored_runs(runs: list[Doc]) -> list[Doc]:
    """Return the runs that enter the score: the last attempt of each slot.

    A slot is (harness, arm, fixture, track, rep). A void attempt is replaced
    by its rerun. A slot whose last attempt is still void stays in, counts as
    not accepted, and keeps its recorded cost.
    """
    last: dict[tuple[str, str, str, str, int], Doc] = {}
    for run in sorted(runs, key=lambda r: int(r.get("attempt", 1))):
        slot = (run["harness"], run["arm"], run["fixture"], run["track"], int(run["rep"]))
        last[slot] = run
    return [last[slot] for slot in sorted(last)]


def track_costs(runs: list[Doc]) -> dict[Key, TrackCost]:
    """Total the scored runs by (harness, arm, track)."""
    groups: dict[Key, list[Doc]] = defaultdict(list)
    for run in scored_runs(runs):
        groups[run["harness"], run["arm"], run["track"]].append(run)
    totals: dict[Key, TrackCost] = {}
    for key, rows in groups.items():
        known = [int(r["tokens"]) for r in rows if r.get("tokens") is not None]
        missing = len(rows) - len(known)
        dollars = [r.get("cost_usd") for r in rows]
        totals[key] = TrackCost(
            runs=len(rows),
            accepted=sum(1 for r in rows if r.get("accepted") and not r.get("void")),
            tokens_low=sum(known),
            tokens_high=sum(known) + missing * (max(known) if known else 0),
            missing_usage=missing,
            dollars=None
            if any(d is None for d in dollars)
            else float(sum(d for d in dollars if d)),
            rework_items=sum(int(r.get("rework_items", 0)) for r in rows),
            skill_started=sum(1 for r in rows if r.get("started_skills")),
            seconds=float(sum(float(r.get("elapsed_s") or 0) for r in rows)),
        )
    return totals


def _one_verdict(arm: float | None, base: float | None, band: Band) -> tuple[str, float | None]:
    if arm is None and base is None:
        return TIES, None
    if arm is None:
        return LOSES, None
    if base is None:
        return WINS, None
    ratio = arm / base
    if ratio <= band.lo:
        return WINS, ratio
    if ratio >= band.hi:
        return LOSES, ratio
    return TIES, ratio


def read_pair(arm: TrackCost, base: TrackCost, band: Band) -> Reading:
    """Read one arm against base under both usage imputations."""
    low, ratio = _one_verdict(arm.cpao(), base.cpao(), band)
    readings = [low]
    ratio_high = ratio
    if arm.missing_usage or base.missing_usage:
        up, ratio_high = _one_verdict(arm.cpao(high=True), base.cpao(), band)
        down, _ = _one_verdict(arm.cpao(), base.cpao(high=True), band)
        readings += [up, down]
    verdict = max(readings, key=lambda v: _RANK[v])
    flagged = len(set(readings)) > 1
    if arm.accepted == 0 or base.accepted == 0:
        note = f"no quotient: accepted {arm.accepted} against base {base.accepted}"
    elif flagged:
        note = "runs without a usage record change the reading; the less favorable one stands"
    else:
        note = ""
    return Reading(verdict, ratio, ratio_high, flagged, note)


def read_tracks(
    costs: dict[Key, TrackCost], harness: str, arm: str, base: str, band: Band
) -> dict[str, Reading]:
    """Read `arm` against `base` on every track both arms ran on `harness`."""
    tracks = sorted(
        {k[2] for k in costs if k[0] == harness and k[1] == arm}
        & {k[2] for k in costs if k[0] == harness and k[1] == base}
    )
    return {t: read_pair(costs[harness, arm, t], costs[harness, base, t], band) for t in tracks}


def pooled(costs: dict[Key, TrackCost], harness: str, arm: str) -> TrackCost | None:
    """Sum one arm's track totals on one harness."""
    rows = [cost for key, cost in costs.items() if key[0] == harness and key[1] == arm]
    if not rows:
        return None
    dollars = [r.dollars for r in rows]
    return TrackCost(
        runs=sum(r.runs for r in rows),
        accepted=sum(r.accepted for r in rows),
        tokens_low=sum(r.tokens_low for r in rows),
        tokens_high=sum(r.tokens_high for r in rows),
        missing_usage=sum(r.missing_usage for r in rows),
        dollars=None if any(d is None for d in dollars) else float(sum(d for d in dollars if d)),
        rework_items=sum(r.rework_items for r in rows),
        skill_started=sum(r.skill_started for r in rows),
        seconds=sum(r.seconds for r in rows),
    )


def aa_control(costs: dict[Key, TrackCost], harness: str, aa: str, base: str, band: Band) -> Doc:
    """Apply the verdict rule to the A/A arm. The control holds when every track ties."""
    readings = read_tracks(costs, harness, aa, base, band)
    outside = sorted(track for track, reading in readings.items() if reading.verdict != TIES)
    return {"holds": bool(readings) and not outside, "outside": outside, "readings": readings}


def aa_spread(runs: list[Doc], size: int, draws: int, seed: int) -> dict[str, Doc]:
    """Resample same-arm runs to show how far an A/A ratio moves by chance.

    `runs` are scored runs of one arm on one harness. For each track, draw two
    groups of `size` runs with replacement, `draws` times, and take the ratio
    of their costs per accepted outcome. Return per track the sorted ratios
    and the count of draws with no quotient (a group with zero accepted). The
    registered band comes from these ratios before any scored run.
    """
    rng = random.Random(seed)
    by_track: dict[str, list[tuple[int, bool]]] = defaultdict(list)
    for run in runs:
        if run.get("tokens") is not None:
            by_track[run["track"]].append((int(run["tokens"]), bool(run.get("accepted"))))
    spread: dict[str, Doc] = {}
    for track, pool in sorted(by_track.items()):
        ratios: list[float] = []
        no_quotient = 0
        for _ in range(draws):
            left = rng.choices(pool, k=size)
            right = rng.choices(pool, k=size)
            won = (sum(1 for _, ok in left if ok), sum(1 for _, ok in right if ok))
            if 0 in won:
                no_quotient += 1
                continue
            ratios.append((sum(t for t, _ in left) / won[0]) / (sum(t for t, _ in right) / won[1]))
        spread[track] = {
            "pool": len(pool),
            "accepted": sum(1 for _, ok in pool if ok),
            "ratios": sorted(ratios),
            "no_quotient": no_quotient,
        }
    return spread


def aa_hold(runs: list[Doc], size: int, draws: int, seed: int, band: Band) -> Doc:
    """Simulate the A/A control on the runs of one arm on one harness.

    Each draw splits nothing: for every track it resamples two groups of
    `size` runs with replacement and reads one against the other with the
    verdict rule, as `aa_control` does. Returns the verdict counts per track
    and `all_tie`, the count of draws in which every track tied. The share
    `all_tie / draws` estimates how often a true A/A passes under `band`.
    """
    rng = random.Random(seed)
    by_track: dict[str, list[tuple[int, bool]]] = defaultdict(list)
    for run in runs:
        if run.get("tokens") is not None:
            by_track[run["track"]].append((int(run["tokens"]), bool(run.get("accepted"))))
    tracks = {track: {WINS: 0, TIES: 0, LOSES: 0} for track in sorted(by_track)}
    all_tie = 0
    for _ in range(draws):
        every = bool(tracks)
        for track, counts in tracks.items():
            costs = []
            for _group in range(2):
                group = rng.choices(by_track[track], k=size)
                won = sum(1 for _, ok in group if ok)
                costs.append(sum(t for t, _ in group) / won if won else None)
            verdict, _ratio = _one_verdict(costs[0], costs[1], band)
            counts[verdict] += 1
            every = every and verdict == TIES
        all_tie += every
    return {"tracks": tracks, "all_tie": all_tie, "draws": draws}


def quantile(ordered: list[float], q: float) -> float | None:
    """Return the nearest-rank quantile of a sorted list, or None when empty."""
    if not ordered:
        return None
    return ordered[min(len(ordered) - 1, max(0, round(q * (len(ordered) - 1))))]


def pair_tasks(runs: list[Doc], harness: str, arms: list[str]) -> list[Doc]:
    """Return one row per (fixture, track, rep) with each arm's scored run.

    A slot that an arm did not run holds None for that arm, so a missing run
    shows in the table and never drops a row.
    """
    table: dict[tuple[str, str, int], Doc] = {}
    for run in scored_runs(runs):
        if run["harness"] != harness or run["arm"] not in arms:
            continue
        slot = (run["track"], run["fixture"], int(run["rep"]))
        row = table.setdefault(
            slot, {"track": slot[0], "fixture": slot[1], "rep": slot[2], **dict.fromkeys(arms)}
        )
        row[run["arm"]] = run
    return [table[slot] for slot in sorted(table)]
