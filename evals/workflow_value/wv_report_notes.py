"""Markdown text of the report that is built from values the gate module computes.

The rule of the split: every value that decides a verdict, the A/A control,
coverage completeness, or the release gate line is computed in the frozen
`wv_report_gate.py`. Every function that only builds Markdown text from those
values lives here. This module is not frozen, so a sentence can be corrected
after the freeze without voiding a scored run. A function here reads a value
and writes words. It does not decide a verdict.
"""

from __future__ import annotations

import datetime as dt
from collections import Counter
from typing import TYPE_CHECKING, NamedTuple

from . import wv_score
from .wv_report_gate import BASE, is_frozen
from .wv_report_tables import table

if TYPE_CHECKING:
    from .wv_report_gate import Health, RunState
    from .wv_types import Doc

MISSING_SHOWN = 20
MICRO = 1_000_000
SHORT_SHA = 10
NOT_COMPLETE = "The run is not complete. The stopping rule gives no verdict before completion."


class Stamp(NamedTuple):
    """The commit and the date that every count line of the report carries.

    `freeze_commit` is the commit that froze the protocol. It is None for a
    draft protocol.
    """

    freeze_commit: str | None
    date: str


COMMIT_KEY, DATE_KEY = "report_freeze_commit", "report_date"


def with_stamp(cfg: Doc, stamp: Stamp) -> Doc:
    """Return a copy of the protocol that carries the stamp of this report.

    The file `protocol.json` stays as it is. Only the copy in memory holds the keys.

    Returns:
        The protocol with the keys `report_freeze_commit` and `report_date`.
    """
    return {**cfg, COMMIT_KEY: stamp.freeze_commit, DATE_KEY: stamp.date}


def stamp_of(cfg: Doc) -> Stamp:
    """Read the stamp that `with_stamp` put in the protocol, else make today's stamp.

    Returns:
        The stamp.
    """
    if DATE_KEY not in cfg:
        return today_stamp()
    commit = cfg.get(COMMIT_KEY)
    return Stamp(str(commit) if commit else None, str(cfg[DATE_KEY]))


def today_stamp() -> Stamp:
    """Make the stamp of a draft report: no freeze commit, and today's UTC date.

    Returns:
        The stamp.
    """
    return Stamp(None, dt.datetime.now(tz=dt.UTC).date().isoformat())


def anchor(cfg: Doc, stamp: Stamp) -> str:
    """Write the anchor that a count line carries: a commit SHA and the ISO date.

    The commit is the freeze commit when the protocol is frozen, else the arm commit.

    Returns:
        Text such as `(at 0123456789, 2026-12-15)`.
    """
    sha = stamp.freeze_commit or str(cfg.get("arm_commit") or "no commit")
    return f"(at {sha[:SHORT_SHA]}, {stamp.date})"


def header_lines(cfg: Doc, stamp: Stamp) -> list[str]:
    """State the protocol status, the commits, and the date at the top of the report.

    Returns:
        The Markdown lines.
    """
    arm = f"Arm commit {str(cfg.get('arm_commit') or 'none')[:SHORT_SHA]}. Date {stamp.date}."
    if is_frozen(cfg):
        freeze = (stamp.freeze_commit or "unknown")[:SHORT_SHA]
        return [f"Protocol frozen at commit {freeze}. {arm}"]
    return [f"Status: protocol not frozen. This is a pilot, not a scored run. {arm}"]


def coverage_lines(state: RunState, cfg: Doc, stamp: Stamp) -> list[str]:
    """State how many expected slots have a scored run, and list up to 20 that do not.

    Returns:
        The Markdown lines.
    """
    where = anchor(cfg, stamp)
    have = state.expected - len(state.missing)
    lines = [f"Coverage: {have} of {state.expected} expected slots have a scored run. {where}"]
    if state.missing:
        shown = state.missing[:MISSING_SHOWN]
        total = len(state.missing)
        lines += ["", f"Missing slots, {len(shown)} of {total} shown. {where}", ""]
        lines += [f"- {h} / {a} / {f} / {t} / rep {r}" for h, a, f, t, r in shown]
    if state.judge_faults:
        lines += ["", f"Scored rows with a judge fault: {state.judge_faults}. {where}"]
    return lines


def health_lines(health: dict[tuple[str, str], Health], cfg: Doc, stamp: Stamp) -> list[str]:
    """List per harness and arm: slots void at the attempt limit, judge faults, skipped lines.

    Returns:
        The Markdown lines: one lead sentence with the anchor, and a table.
    """
    lead = (
        "Run health per harness and arm. Skipped lines are summed over the scored runs. "
        f"{anchor(cfg, stamp)}"
    )
    header = ["Harness", "Arm", "Slots void at the attempt limit", "Scored rows with a judge fault"]
    header.append("Skipped stream lines")
    body = [
        [harness, arm, str(cell.void_at_limit), str(cell.judge_faults), str(cell.skipped_lines)]
        for (harness, arm), cell in health.items()
    ]
    return [lead, "", table(header, body)]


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


def discard_lines(rows: list[Doc], cfg: Doc, stamp: Stamp) -> list[str]:
    """List the discarded attempts: totals, count per void cause, and a table per group.

    Returns:
        The Markdown lines.
    """
    where = anchor(cfg, stamp)
    gone = wv_score.discarded(rows)
    total = sum(count for count, _ in gone.values())
    tokens = sum(spent for _, spent in gone.values())
    lines = [f"Discarded attempts: {total} of {len(rows)} attempts, {tokens:,} tokens. {where}"]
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
    return [*lines, "", f"Attempts by void cause: {listed}. {where}", "", table(header, body)]
