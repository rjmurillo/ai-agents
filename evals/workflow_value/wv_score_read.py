# taste-lint: ignore file-size, one reader of an arm against base: count rule, ratio rule, and A/A control.
"""Read one arm against base: the count rule, the ratio rule, and the A/A control.

The rules are in the docstring of `wv_score`. A reading is one `Reading` of
`wv_score_types`.
"""

from __future__ import annotations

from fractions import Fraction
from math import comb
from typing import TYPE_CHECKING, NamedTuple

from .wv_score_gate import check_acceptance
from .wv_score_types import LOSES, NO_READING, TIES, WINS, Band, Key, Reading, Rule, TrackCost

if TYPE_CHECKING:
    from .wv_types import Doc

# Best to worst for the arm. The worst reading stands; `no reading` is no win.
_RANK = {WINS: 0, TIES: 1, NO_READING: 2, LOSES: 3}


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


class _Ratio(NamedTuple):
    """A ratio twice: `exact` decides every comparison, `shown` is the float that prints."""

    exact: Fraction
    shown: float


def _ratio(arm: TrackCost, base: TrackCost, *, high_arm: bool, high_base: bool) -> _Ratio | None:
    """Divide the arm CPAO by the base CPAO under one usage reading, as an exact fraction.

    The quotient is `(arm tokens * base accepted) / (arm accepted * base tokens)`,
    whole-number arithmetic, so a ratio that sits on a band edge compares equal to
    that edge whatever the size of the totals (ADR-132 rule 2, round 12 finding R12-11).

    Returns:
        The ratio, or None when a side has no accepted outcome or a cost of zero.
    """
    arm_tokens = arm.tokens_high if high_arm else arm.tokens_low
    base_tokens = base.tokens_high if high_base else base.tokens_low
    if not (arm.accepted and base.accepted and arm_tokens and base_tokens):
        return None
    exact = Fraction(arm_tokens * base.accepted, arm.accepted * base_tokens)
    return _Ratio(exact, (arm_tokens / arm.accepted) / (base_tokens / base.accepted))


def _edges(band: Band) -> tuple[Fraction, Fraction]:
    """Return the band edges as the decimals that the protocol writes.

    `Fraction(str(0.6))` is 3/5. `Fraction(0.6)` is the float, which is not.

    Returns:
        The pair (lo, hi).
    """
    return Fraction(str(band.lo)), Fraction(str(band.hi))


def _count_verdict(arm: TrackCost, base: TrackCost, band: Band, ratio: _Ratio | None) -> str:
    """Apply rule 2 of the module docstring: one arm is below the floor.

    Returns:
        `loses` when the arm is low and loses, `wins` when base is low and
        loses, else `no reading`.
    """
    if not _counts_differ(arm, base, band):
        return NO_READING
    arm_is_low = arm.accepted < base.accepted
    low = arm if arm_is_low else base
    lo, hi = _edges(band)
    against = ratio is not None and (ratio.exact >= hi if arm_is_low else ratio.exact <= lo)
    if low.accepted == 0 or against:
        return LOSES if arm_is_low else WINS
    return NO_READING


def _verdict(
    arm: TrackCost, base: TrackCost, band: Band, *, high_arm: bool, high_base: bool
) -> tuple[str, _Ratio | None]:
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
    lo, hi = _edges(band)
    if ratio.exact <= lo:
        return WINS, ratio
    return (LOSES if ratio.exact >= hi else TIES), ratio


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


def _require_acceptance(acceptance: str, *costs: TrackCost) -> None:
    """Refuse a cost that was totaled under another acceptance than `acceptance`.

    Raises:
        ValueError: When `acceptance` is not a reading, or a cost counts under another one.
    """
    check_acceptance(acceptance)
    wrong = [cost.acceptance for cost in costs if cost.acceptance != acceptance]
    if wrong:
        msg = f"acceptance {acceptance!r} asked, but a cost counts under {wrong[0]!r}"
        raise ValueError(msg)


def _as_float(ratio: _Ratio | None) -> float | None:
    return ratio.shown if ratio is not None else None


def read_pair(arm: TrackCost, base: TrackCost, band: Band, acceptance: str) -> Reading:
    """Read one arm against base under all three usage readings.

    The least favorable verdict to the arm stands. `ratio` is the ratio under
    recorded usage. When that usage reading has no ratio, `ratio` is the ratio
    of the usage reading that gave the verdict, so a verdict that a ratio
    decided never prints without it. Both costs must count under `acceptance`.
    `base` is the reference arm of the pair: the note says "base" for any reference.

    Returns:
        The reading of the arm against base.
    """
    _require_acceptance(acceptance, arm, base)
    usages = [(False, False)]
    if arm.missing_usage or base.missing_usage:
        usages += [(True, False), (False, True)]
    pairs = [_verdict(arm, base, band, high_arm=a, high_base=b) for a, b in usages]
    verdict, standing = max(pairs, key=lambda pair: _RANK[pair[0]])
    recorded = pairs[0][1]
    arm_high = pairs[1][1] if len(pairs) > 1 else recorded
    exact = recorded if recorded is not None else standing
    flagged = len({pair[0] for pair in pairs}) > 1
    note = _note(verdict, flagged=flagged, arm=arm, base=base, band=band)
    return Reading(verdict, _as_float(exact), _as_float(arm_high), flagged, note)


def read_tracks(
    costs: dict[Key, TrackCost], harness: str, arm: str, base: str, rule: Rule
) -> dict[str, Reading]:
    """Read `arm` against `base` on every track both arms ran on `harness`.

    `base` is the reference arm of the pair. Every cost must count under `rule.acceptance`.

    Returns:
        One reading per shared track, keyed by track.
    """
    tracks = sorted(
        {k[2] for k in costs if k[0] == harness and k[1] == arm}
        & {k[2] for k in costs if k[0] == harness and k[1] == base}
    )
    return {
        t: read_pair(costs[harness, arm, t], costs[harness, base, t], rule.band, rule.acceptance)
        for t in tracks
    }


def aa_passes(verdicts: list[str]) -> bool:
    """Tell if A/A verdicts are all inside: each one is `ties` or `no reading`.

    Returns:
        True when there is at least one verdict and each is inside.
    """
    return bool(verdicts) and all(v in {TIES, NO_READING} for v in verdicts)


def aa_control(
    costs: dict[Key, TrackCost],
    harness: str,
    pair: tuple[str, str],
    rule: Rule,
    tracks: list[str],
) -> Doc:
    """Apply the verdict rule to the A/A arm on the registered tracks (ADR-132 rule 2.5).

    `pair` is the (aa, base) arm names. `rule` holds the band and the acceptance;
    the report passes the gated acceptance.
    The control fails when a registered track reads outside or is missing, and
    with no registered track. A track whose A/A cell reads `no reading` does
    not fail the control, and it gets no verdict: `verdict_ok(control)` is
    False for it. When the control fails, it is False for every track.

    Returns:
        A document with `holds`, `outside` (tracks that read wins or loses),
        `missing` (registered tracks with no reading), `no_reading` (tracks),
        and `readings` (per registered track that has one).
    """
    shared = read_tracks(costs, harness, pair[0], pair[1], rule)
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


def verdict_ok(control: Doc) -> dict[str, bool]:
    """Say per registered track whether the report may print its verdict (ADR-132 rule 2.5).

    A track gets a verdict when the control holds and its A/A cell has a
    reading that is not `no reading`. When the control fails, no track gets one.

    Returns:
        True or False per registered track of an `aa_control` document.
    """
    unread = set(control["no_reading"])
    tracks = sorted({*control["readings"], *control["missing"]})
    return {
        t: bool(control["holds"]) and t in control["readings"] and t not in unread for t in tracks
    }


def withhold_verdicts(
    readings: dict[Key, Reading], controls: dict[str, Doc], tracks: set[str]
) -> dict[Key, Reading]:
    """Print no track verdict where the A/A control gives none (ADR-132 rule 2.5).

    `controls` maps a harness to its `aa_control` document. A reading on a track
    of `tracks` keeps its ratio and loses its verdict (`no reading`, with a note
    that names the cause) when `verdict_ok` is False for its harness and track,
    or when the harness has no control. A name outside `tracks` stands as it is.

    Returns:
        A copy of `readings` with the withheld verdicts replaced.
    """
    allowed = {
        (harness, track)
        for harness, control in controls.items()
        for track, ok in verdict_ok(control).items()
        if ok
    }
    out: dict[Key, Reading] = {}
    for key, reading in readings.items():
        harness, _, track = key
        if track not in tracks or (harness, track) in allowed:
            out[key] = reading
            continue
        control = controls.get(harness)
        cause = (
            "the A/A cell of this track reads no reading"
            if control is not None and control["holds"]
            else "the A/A control does not hold"
        )
        out[key] = reading._replace(verdict=NO_READING, flagged=False, note=f"no verdict: {cause}")
    return out
