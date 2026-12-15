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

Verdict for an arm against base in one cell (a track, or a tag on one
harness), with band (lo, hi) and floor min_accepted:

  1. both arms have fewer than min_accepted accepted outcomes   no reading
  2. arm has zero accepted outcomes (base has min_accepted or
     more)                                                      loses
  3. base has zero accepted outcomes (arm has min_accepted or
     more)                                                      wins
  4. a cost of zero on either side with accepted outcomes above
     zero (no usage record in the cell)                         no reading
  5. otherwise ratio = arm CPAO / base CPAO: ratio <= lo wins,
     ratio >= hi loses, else ties

A/A control on one harness: it holds when every registered track has an A/A
reading and each reading is ties or no reading. A registered track with no
A/A runs or no base runs breaks the control.

A run with no usage record (a timeout) enters the cost twice: once as zero
and once as the largest cost of a run in the same arm and track. When the two
readings give different verdicts, the one less favorable to the arm stands and
the verdict is flagged.
"""

from __future__ import annotations

import hashlib
from typing import TYPE_CHECKING, NamedTuple, Self

if TYPE_CHECKING:
    from .wv_types import Doc

WINS, TIES, LOSES = "wins", "ties", "loses"
NO_READING = "no reading"
# Best to worst for the arm. The worst reading stands; `no reading` is no win.
_RANK = {WINS: 0, TIES: 1, NO_READING: 2, LOSES: 3}
_NO_COUNTS = {WINS: 0, TIES: 0, NO_READING: 0, LOSES: 0}
Key = tuple[str, str, str]
Slot = tuple[str, str, str, str, int]
# One scored run in a resampling pool: tokens (None without usage), accepted, void.
Pair = tuple[int | None, bool, bool]
DRAW_BYTES = 8


class _BandFields(NamedTuple):
    lo: float
    hi: float
    min_accepted: int = 1


class Band(_BandFields):
    """Ratio band and floor. A ratio strictly inside (lo, hi) reads as a tie."""

    __slots__ = ()

    def __new__(cls, lo: float, hi: float, min_accepted: int = 1) -> Self:
        """Build a band.

        Returns:
            The band.

        Raises:
            ValueError: When `lo` and `hi` do not satisfy 0 < lo < 1 < hi, or
                `min_accepted` is below 1.
        """
        if not 0 < lo < 1 < hi:
            msg = f"band needs 0 < lo < 1 < hi, got ({lo}, {hi})"
            raise ValueError(msg)
        if min_accepted < 1:
            msg = f"band needs min_accepted >= 1, got {min_accepted}"
            raise ValueError(msg)
        return super().__new__(cls, lo, hi, min_accepted)


# Resampling keeps only the ratio of a draw, so the band edges do not matter.
_SPREAD_BAND = Band(0.5, 2.0)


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
    """Score one run.

    Returns:
        The pair (accepted, rework items).
    """
    judged = {item: bool(judge.get(item, False)) if judge else False for item in rubric_ids}
    failed = sum(1 for ok in checks.values() if not ok) + sum(1 for ok in judged.values() if not ok)
    return failed == 0 and bool(checks), failed


def _slot(run: Doc) -> Slot:
    """Name the slot (harness, arm, fixture, track, rep) of a run.

    Returns:
        The slot key.
    """
    return run["harness"], run["arm"], run["fixture"], run["track"], int(run["rep"])


def scored_runs(runs: list[Doc]) -> list[Doc]:
    """Pick the last attempt of each slot (harness, arm, fixture, track, rep).

    A void attempt is replaced by its rerun. A slot whose last attempt is
    still void stays in, counts as not accepted, and keeps its recorded cost.
    A row needs only the slot fields, `attempt`, and `void`.

    Returns:
        One run per slot, in slot order.
    """
    last = {_slot(run): run for run in sorted(runs, key=lambda r: int(r.get("attempt", 1)))}
    return [last[slot] for slot in sorted(last)]


def expected_slots(cfg: Doc, tasks: Doc) -> list[Slot]:
    """List every slot the run must fill.

    A slot is (harness, arm of that harness, scored fixture, track, rep from 1
    to `reps`). `cfg` is `protocol.json`; `tasks` is `tasks.json`.

    Returns:
        The slots in order.
    """
    reps = int(cfg["reps"])
    return sorted(
        (harness, arm, fixture, track, rep)
        for harness, spec in cfg["harnesses"].items()
        for arm in spec["arms"]
        for fixture in tasks["scored_fixtures"]
        for track in tasks["tracks"]
        for rep in range(1, reps + 1)
    )


def missing_slots(runs: list[Doc], expected: list[Slot]) -> list[Slot]:
    """Name the expected slots that hold no scored run.

    A slot with a row, void or not, is present.

    Returns:
        The expected slots with no row, in the order of `expected`.
    """
    present = {_slot(run) for run in scored_runs(runs)}
    return [slot for slot in expected if slot not in present]


def _group_key(run: Doc) -> Key:
    """Name the (harness, arm, track) group of a run.

    Returns:
        The group key.
    """
    return run["harness"], run["arm"], run["track"]


def discarded(runs: list[Doc]) -> dict[Key, tuple[int, int]]:
    """Count the attempts that are not the scored run of their slot.

    A row with no `tokens` adds zero tokens.

    Returns:
        Per (harness, arm, track): the count of attempts and their known tokens.
    """
    kept = {id(run) for run in scored_runs(runs)}
    out: dict[Key, tuple[int, int]] = {}
    for run in runs:
        if id(run) in kept:
            continue
        count, tokens = out.get(_group_key(run), (0, 0))
        out[_group_key(run)] = (count + 1, tokens + int(run.get("tokens") or 0))
    return out


def _cost(rows: list[Doc]) -> TrackCost:
    """Total rows of one cell. Track totals and resampling draws share it.

    Returns:
        The totals of the rows.
    """
    known = [int(r["tokens"]) for r in rows if r.get("tokens") is not None]
    missing = len(rows) - len(known)
    dollars = [r.get("cost_usd") for r in rows]
    return TrackCost(
        runs=len(rows),
        accepted=sum(1 for r in rows if r.get("accepted") and not r.get("void")),
        tokens_low=sum(known),
        tokens_high=sum(known) + missing * (max(known) if known else 0),
        missing_usage=missing,
        dollars=None if any(d is None for d in dollars) else float(sum(d for d in dollars if d)),
        rework_items=sum(int(r.get("rework_items") or 0) for r in rows),
        skill_started=sum(1 for r in rows if r.get("started_skills")),
        seconds=float(sum(float(r.get("elapsed_s") or 0) for r in rows)),
    )


def track_costs(runs: list[Doc]) -> dict[Key, TrackCost]:
    """Total the scored runs by (harness, arm, track).

    Returns:
        The totals per key.
    """
    scored = scored_runs(runs)
    groups: dict[Key, list[Doc]] = {
        key: [run for run in scored if _group_key(run) == key]
        for key in dict.fromkeys(_group_key(run) for run in scored)
    }
    return {key: _cost(rows) for key, rows in groups.items()}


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


def _verdict(
    arm: TrackCost, base: TrackCost, band: Band, *, high_arm: bool, high_base: bool
) -> tuple[str, float | None]:
    """Apply rules 1 to 5 of the module docstring under one usage reading.

    Returns:
        The verdict and the ratio, which is None when no quotient is read.
    """
    floor = band.min_accepted
    if arm.accepted < floor and base.accepted < floor:
        return NO_READING, None
    if arm.accepted == 0:
        return LOSES, None
    if base.accepted == 0:
        return WINS, None
    arm_cost, base_cost = arm.cpao(high=high_arm), base.cpao(high=high_base)
    if not arm_cost or not base_cost:
        return NO_READING, None
    ratio = arm_cost / base_cost
    if ratio <= band.lo:
        return WINS, ratio
    return (LOSES if ratio >= band.hi else TIES), ratio


def _note(verdict: str, *, flagged: bool, arm: TrackCost, base: TrackCost, band: Band) -> str:
    """Explain a reading in one clause.

    Returns:
        The note, empty when the reading needs none.
    """
    counts = f"accepted {arm.accepted} against base {base.accepted}"
    usage = "runs without a usage record change the reading"
    if verdict == NO_READING:
        low = arm.accepted < band.min_accepted and base.accepted < band.min_accepted
        why = f"floor {band.min_accepted}" if low else "a cost of zero, no usage record"
        return f"no reading: {counts}, {why}" + (f"; {usage}" if flagged else "")
    if arm.accepted == 0 or base.accepted == 0:
        return f"no quotient: {counts}"
    return f"{usage}; the less favorable one stands" if flagged else ""


def read_pair(arm: TrackCost, base: TrackCost, band: Band) -> Reading:
    """Read one arm against base under all three usage readings.

    The least favorable verdict to the arm stands.

    Returns:
        The reading of the arm against base.
    """
    low, ratio = _verdict(arm, base, band, high_arm=False, high_base=False)
    readings = [low]
    ratio_high = ratio
    if arm.missing_usage or base.missing_usage:
        up, ratio_high = _verdict(arm, base, band, high_arm=True, high_base=False)
        down, _ = _verdict(arm, base, band, high_arm=False, high_base=True)
        readings += [up, down]
    verdict = max(readings, key=lambda v: _RANK[v])
    flagged = len(set(readings)) > 1
    note = _note(verdict, flagged=flagged, arm=arm, base=base, band=band)
    return Reading(verdict, ratio, ratio_high, flagged, note)


def read_tracks(
    costs: dict[Key, TrackCost], harness: str, arm: str, base: str, band: Band
) -> dict[str, Reading]:
    """Read `arm` against `base` on every track both arms ran on `harness`.

    Returns:
        One reading per shared track, keyed by track.
    """
    tracks = sorted(
        {k[2] for k in costs if k[0] == harness and k[1] == arm}
        & {k[2] for k in costs if k[0] == harness and k[1] == base}
    )
    return {t: read_pair(costs[harness, arm, t], costs[harness, base, t], band) for t in tracks}


def aa_passes(verdicts: list[str]) -> bool:
    """Tell if A/A verdicts are all inside: each one is `ties` or `no reading`.

    Returns:
        True when there is at least one verdict and each is inside.
    """
    return bool(verdicts) and all(v in {TIES, NO_READING} for v in verdicts)


def aa_control(
    costs: dict[Key, TrackCost], harness: str, pair: tuple[str, str], band: Band, tracks: list[str]
) -> Doc:
    """Apply the verdict rule to the A/A arm on the registered tracks.

    `pair` is the (aa, base) arm names. With no registered track the control
    does not hold.

    Returns:
        A document with `holds`, `outside` (tracks that read wins or loses),
        `missing` (registered tracks with no reading), `no_reading` (tracks),
        and `readings` (per registered track that has one).
    """
    shared = read_tracks(costs, harness, pair[0], pair[1], band)
    registered = sorted(set(tracks))
    readings = {track: shared[track] for track in registered if track in shared}
    outside = [t for t, r in readings.items() if r.verdict in {WINS, LOSES}]
    missing = [t for t in registered if t not in readings]
    unread = [t for t, r in readings.items() if r.verdict == NO_READING]
    holds = bool(registered) and not outside and not missing
    return {
        "holds": holds,
        "outside": outside,
        "missing": missing,
        "no_reading": unread,
        "readings": readings,
    }


def _draw_reading(rng: Draws, pool: list[Pair], size: int, band: Band) -> Reading:
    """Draw two groups from `pool`, total each with `_cost`, and `read_pair` them.

    Returns:
        The reading of the first group against the second.
    """
    costs = []
    for _ in range(2):
        group = rng.choices(pool, k=size)
        costs.append(_cost([{"tokens": t, "accepted": a, "void": v} for t, a, v in group]))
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
