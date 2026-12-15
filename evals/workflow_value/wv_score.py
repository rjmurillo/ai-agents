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
harness), with band (lo, hi), floor min_accepted, and count_alpha:

  1. both arms have fewer than min_accepted accepted outcomes   no reading
  2. one arm has fewer than min_accepted accepted outcomes: the
     count rule. A two-sided Fisher exact test compares accepted
     against not accepted in the two arms.
       p >= count_alpha                                         no reading
       p < count_alpha, the low arm has zero accepted outcomes  the low arm loses
       p < count_alpha, the ratio is outside the band against
       the low arm                                              the low arm loses
       otherwise                                                no reading
  3. a cost of zero on either side (no usage record in the
     cell)                                                      no reading
  4. otherwise ratio = arm CPAO / base CPAO: ratio <= lo wins,
     ratio >= hi loses, else ties

"The low arm loses" reads `loses` when the arm is low and `wins` when base is
low. A ratio decides alone only when both arms have min_accepted accepted
outcomes or more: the A/A band was set with that floor on both sides. Below
the floor the counts must differ beyond noise first, and the verdict can only
go against the arm with fewer accepted outcomes.

A/A control on one harness: it holds when every registered track has an A/A
reading and each reading is ties or no reading. A registered track with no
A/A runs or no base runs breaks the control.

A run with no usage record (a timeout) enters the cost twice: once as zero
and once as the largest cost of a run in the same arm and track. When the two
readings give different verdicts, the one less favorable to the arm stands and
the verdict is flagged.
"""

from __future__ import annotations

from itertools import groupby
from math import comb
from typing import TYPE_CHECKING, NamedTuple, Self

from . import wv_budget

if TYPE_CHECKING:
    from .wv_types import Doc

WINS, TIES, LOSES = "wins", "ties", "loses"
NO_READING = "no reading"
# Best to worst for the arm. The worst reading stands; `no reading` is no win.
_RANK = {WINS: 0, TIES: 1, NO_READING: 2, LOSES: 3}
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


def slot_of(run: Doc) -> Slot:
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
    last = {slot_of(run): run for run in sorted(runs, key=lambda r: int(r.get("attempt", 1)))}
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


def attempts_by_slot(runs: list[Doc]) -> dict[Slot, list[Doc]]:
    """Group the attempts of each slot, in attempt order.

    Returns:
        The attempts per slot, in slot order.
    """
    ordered = sorted(runs, key=lambda r: (slot_of(r), int(r.get("attempt", 1))))
    return {slot: list(group) for slot, group in groupby(ordered, key=slot_of)}


def missing_slots(runs: list[Doc], expected: list[Slot], cfg: Doc) -> list[Slot]:
    """Name the expected slots that are not filled.

    A slot is filled when its attempts are finished under the budget rule of
    `wv_budget.slot_finished`: the last attempt is scored, or the slot used all
    its attempts. A slot whose last attempt is void with attempts left is not
    filled, because the runner owes it a rerun.

    Returns:
        The expected slots that are not filled, in the order of `expected`.
    """
    attempts = attempts_by_slot(runs)
    empty: list[Doc] = []
    return [
        slot for slot in expected if not wv_budget.slot_finished(attempts.get(slot, empty), cfg)
    ]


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


def cost_of(rows: list[Doc]) -> TrackCost:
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
    return {key: cost_of(rows) for key, rows in groups.items()}


def fisher_exact(first: tuple[int, int], second: tuple[int, int]) -> float:
    """Two-sided Fisher exact test on two (accepted, not accepted) pairs.

    The p-value is the share of all tables with the same margins that are as
    probable as the observed table or less probable. Whole-number arithmetic.

    Returns:
        The p-value, 1.0 when a margin is zero.
    """
    row1, row2, col1 = sum(first), sum(second), first[0] + second[0]
    total = comb(row1 + row2, col1)
    weights = [
        comb(row1, x) * comb(row2, col1 - x)
        for x in range(max(0, col1 - row2), min(row1, col1) + 1)
    ]
    observed = comb(row1, first[0]) * comb(row2, second[0])
    return sum(w for w in weights if w <= observed) / total


def _counts_differ(arm: TrackCost, base: TrackCost, band: Band) -> bool:
    """Tell whether the accepted counts of the two arms differ beyond noise.

    Returns:
        True when the Fisher exact p-value is under `band.count_alpha`.
    """
    pairs = [(cost.accepted, cost.runs - cost.accepted) for cost in (arm, base)]
    return fisher_exact(pairs[0], pairs[1]) < band.count_alpha


def _ratio(arm: TrackCost, base: TrackCost, *, high_arm: bool, high_base: bool) -> float | None:
    """Divide the arm CPAO by the base CPAO under one usage reading.

    Returns:
        The ratio, or None when a side has no accepted outcome or a cost of zero.
    """
    arm_cost, base_cost = arm.cpao(high=high_arm), base.cpao(high=high_base)
    return arm_cost / base_cost if arm_cost and base_cost else None


def _count_verdict(arm: TrackCost, base: TrackCost, band: Band, ratio: float | None) -> str:
    """Apply rule 2 of the module docstring: one arm is below the floor.

    Returns:
        `loses` when the arm is low and loses, `wins` when base is low and
        loses, else `no reading`.
    """
    if not _counts_differ(arm, base, band):
        return NO_READING
    arm_is_low = arm.accepted < base.accepted
    low = arm if arm_is_low else base
    against = ratio is not None and (ratio >= band.hi if arm_is_low else ratio <= band.lo)
    if low.accepted == 0 or against:
        return LOSES if arm_is_low else WINS
    return NO_READING


def _verdict(
    arm: TrackCost, base: TrackCost, band: Band, *, high_arm: bool, high_base: bool
) -> tuple[str, float | None]:
    """Apply rules 1 to 4 of the module docstring under one usage reading.

    Returns:
        The verdict and the ratio, which is None when no quotient is read.
    """
    floor = band.min_accepted
    below = (arm.accepted < floor) + (base.accepted < floor)
    ratio = _ratio(arm, base, high_arm=high_arm, high_base=high_base)
    if below == 1:
        verdict = _count_verdict(arm, base, band, ratio)
        return verdict, (None if verdict == NO_READING else ratio)
    if below or ratio is None:
        return NO_READING, None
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
        low = arm.accepted < band.min_accepted or base.accepted < band.min_accepted
        why = f"floor {band.min_accepted}" if low else "a cost of zero, no usage record"
        return f"no reading: {counts}, {why}" + (f"; {usage}" if flagged else "")
    stands = f"{usage}; the less favorable one stands" if flagged else ""
    if arm.accepted >= band.min_accepted and base.accepted >= band.min_accepted:
        return stands
    zero = ", no quotient" if arm.accepted == 0 or base.accepted == 0 else ""
    rule = f"count rule: {counts}, floor {band.min_accepted}{zero}"
    return f"{rule}; {stands}" if flagged else rule


def read_pair(arm: TrackCost, base: TrackCost, band: Band) -> Reading:
    """Read one arm against base under all three usage readings.

    The least favorable verdict to the arm stands. `ratio` is the ratio under
    recorded usage. When that usage reading has no ratio, `ratio` is the ratio
    of the usage reading that gave the verdict, so a verdict that a ratio
    decided never prints without it.

    Returns:
        The reading of the arm against base.
    """
    usages = [(False, False)]
    if arm.missing_usage or base.missing_usage:
        usages += [(True, False), (False, True)]
    pairs = [_verdict(arm, base, band, high_arm=a, high_base=b) for a, b in usages]
    verdict, standing = max(pairs, key=lambda pair: _RANK[pair[0]])
    recorded = pairs[0][1]
    arm_high = pairs[1][1] if len(pairs) > 1 else recorded
    ratio = recorded if recorded is not None else standing
    flagged = len({pair[0] for pair in pairs}) > 1
    note = _note(verdict, flagged=flagged, arm=arm, base=base, band=band)
    return Reading(verdict, ratio, arm_high, flagged, note)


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
