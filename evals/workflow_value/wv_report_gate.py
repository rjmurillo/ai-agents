"""Report parts that call the scorer: band, coverage, A/A control, gate evidence, discards.

This module holds no verdict rule. Each verdict comes from `wv_score` or `wv_splits`.
"""

from __future__ import annotations

import datetime as dt
from collections import Counter
from typing import TYPE_CHECKING

from . import wv_score, wv_splits
from .wv_report_tables import table

if TYPE_CHECKING:
    from .wv_types import Doc

AA, BASE = "aa", "base"
MISSING_SHOWN = 20
MICRO = 1_000_000
SECOND_RATING = "second_rating"


def band_of(cfg: Doc) -> wv_score.Band:
    """Build the one band of the report from `protocol.json`.

    Returns:
        The band with its floor of accepted outcomes.
    """
    band = cfg["band"]
    return wv_score.Band(float(band["lo"]), float(band["hi"]), int(band["min_accepted"]))


def harness_arms(cfg: Doc) -> dict[str, list[str]]:
    """Name the arms of each harness.

    Returns:
        Harness name to its arm names.
    """
    return {name: list(spec["arms"]) for name, spec in cfg["harnesses"].items()}


def anchor(cfg: Doc) -> str:
    """Write the anchor that a count in prose carries: the arm commit, else the date.

    Returns:
        One sentence.
    """
    sha = str(cfg.get("arm_commit") or "")
    if sha:
        return f"Arm commit {sha[:12]}."
    today = dt.datetime.now(tz=dt.UTC).date()
    return f"Date {today.isoformat()}."


def coverage(rows: list[Doc], cfg: Doc, tasks: Doc) -> tuple[list[str], bool]:
    """State how many expected slots have a scored run, and list up to 20 that do not.

    Returns:
        The Markdown lines, and whether the run is complete.
    """
    expected = wv_score.expected_slots(cfg, tasks)
    missing = wv_score.missing_slots(rows, expected, cfg)
    have = len(expected) - len(missing)
    lines = [f"Coverage: {have} of {len(expected)} expected slots have a scored run. {anchor(cfg)}"]
    if missing:
        shown = missing[:MISSING_SHOWN]
        lines += ["", f"Missing slots, {len(shown)} of {len(missing)} shown. {anchor(cfg)}", ""]
        lines += [f"- {h} / {a} / {f} / {t} / rep {r}" for h, a, f, t, r in shown]
    return lines, not missing


def aa_controls(
    costs: dict[wv_score.Key, wv_score.TrackCost],
    harnesses: dict[str, list[str]],
    tracks: list[str],
    band: wv_score.Band,
) -> dict[str, Doc]:
    """Run the A/A control of each harness over the registered tracks.

    Returns:
        Harness name to the result of `wv_score.aa_control`.
    """
    return {
        harness: wv_score.aa_control(costs, harness, (AA, BASE), band, tracks)
        for harness in sorted(harnesses)
    }


def aa_heading(control: Doc) -> str:
    """Write the state of one A/A control for a heading.

    Returns:
        `holds` or `does not hold (<reason>)`, plus the tracks with no reading.
    """
    why = [
        text for text, key in (("outside band", "outside"), ("not run", "missing")) if control[key]
    ]
    state = "holds" if control["holds"] else f"does not hold ({', '.join(why) or 'no track'})"
    unread = control["no_reading"]
    return state + (f"; no reading on {', '.join(unread)}" if unread else "")


def judgment_tracks(splits: Doc) -> list[str]:
    """Name the tracks whose tasks carry the `judgment` tag.

    Returns:
        The track names in order.
    """
    return sorted(
        {
            key.split("/")[0]
            for key, entry in splits["task_tags"].items()
            if entry["tag"] == wv_splits.JUDGMENT
        }
    )


def _track_readings(
    costs: dict[wv_score.Key, wv_score.TrackCost],
    harness: str,
    arms: list[str],
    band: wv_score.Band,
    tracks: list[str],
) -> dict[str, wv_score.Reading]:
    """Read the toolkit arm, and the lean arm where it ran, against base on `tracks`.

    Returns:
        The reading per track. A lean reading carries ` (lean)` after the track name.
    """
    suffixes = {"toolkit": "", "lean": " (lean)"}
    reads = {
        arm: wv_score.read_tracks(costs, harness, arm, BASE, band)
        for arm in suffixes
        if arm in arms
    }
    return {
        track + suffixes[arm]: read[track]
        for arm, read in reads.items()
        for track in tracks
        if track in read
    }


def gate_extra(
    rows: list[Doc], harnesses: dict[str, list[str]], splits: Doc, band: wv_score.Band
) -> wv_splits.GateExtra:
    """Collect the evidence that the release gate line lists.

    The track readings are the toolkit arm, and the lean arm where it ran,
    against base on each `judgment` track. The second reading is the
    `judgment` tag under the tags of the second rater.

    Returns:
        The evidence for `wv_splits.release_gate`.
    """
    costs = wv_score.track_costs(rows)
    second = wv_splits.tag_costs(rows, splits, SECOND_RATING)
    judged = judgment_tracks(splits)
    tracks = {
        harness: _track_readings(costs, harness, arms, band, judged)
        for harness, arms in sorted(harnesses.items())
    }
    reads = {
        harness: wv_score.read_tracks(second, harness, "toolkit", BASE, band)
        for harness in sorted(harnesses)
    }
    sensitivity = {
        h: read[wv_splits.JUDGMENT] for h, read in reads.items() if wv_splits.JUDGMENT in read
    }
    return wv_splits.GateExtra(tracks, sensitivity)


def _dollars(cost: wv_score.TrackCost) -> wv_score.TrackCost:
    """Put the dollars of a cell where the scorer reads tokens, in millionths of a dollar.

    Returns:
        The cell with dollars as its cost.
    """
    micro = round(float(cost.dollars or 0.0) * MICRO)
    return cost._replace(tokens_low=micro, tokens_high=micro, missing_usage=0)


def _ratio(reading: wv_score.Reading) -> str:
    return f"ratio {reading.ratio:.3f}" if reading.ratio is not None else "no quotient"


def dollar_lines(
    costs: dict[wv_score.Key, wv_score.TrackCost], harness: str, band: wv_score.Band
) -> list[str]:
    """Name each cell where dollars give another verdict than tokens.

    Both readings come from `wv_score.read_pair`. The verdict stays on tokens.

    Returns:
        One line per cell that differs.
    """
    lines = []
    priced = {key: cost for key, cost in costs.items() if cost.dollars is not None}
    for (name, arm, track), cost in sorted(priced.items()):
        if name != harness or arm == BASE or (name, BASE, track) not in priced:
            continue
        base = priced[name, BASE, track]
        tokens = wv_score.read_pair(cost, base, band)
        dollars = wv_score.read_pair(_dollars(cost), _dollars(base), band)
        if tokens.verdict != dollars.verdict:
            lines.append(
                f"Dollar reading differs from the token reading on {harness} / {arm} / {track}: "
                f"tokens {tokens.verdict} ({_ratio(tokens)}), "
                f"dollars {dollars.verdict} ({_ratio(dollars)})."
            )
    return lines


def discard_lines(rows: list[Doc], cfg: Doc) -> list[str]:
    """List the discarded attempts: totals, count per void cause, and a table per group.

    Returns:
        The Markdown lines.
    """
    gone = wv_score.discarded(rows)
    total = sum(count for count, _ in gone.values())
    tokens = sum(spent for _, spent in gone.values())
    head = f"Discarded attempts: {total} of {len(rows)} attempts, {tokens:,} tokens."
    lines = [f"{head} {anchor(cfg)}"]
    if not gone:
        return lines
    kept = {id(run) for run in wv_score.scored_runs(rows)}
    causes = Counter(
        str(run.get("void") or "not void").split(":", 1)[0] for run in rows if id(run) not in kept
    )
    listed = "; ".join(f"{cause} x{count}" for cause, count in sorted(causes.items()))
    body = [
        [harness, arm, track, str(count), f"{spent:,}"]
        for (harness, arm, track), (count, spent) in sorted(gone.items())
    ]
    header = ["Harness", "Arm", "Track", "Discarded attempts", "Tokens of discarded attempts"]
    return [*lines, "", f"Attempts by void cause: {listed}. {anchor(cfg)}", "", table(header, body)]
