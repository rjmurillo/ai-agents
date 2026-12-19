"""The release gate line: the state of the gate and the evidence beside it.

The tags and the rule of the tag split are in `wv_splits`. The verdicts come
from `wv_score`.
"""

from __future__ import annotations

from typing import NamedTuple

from . import wv_score
from .wv_splits import JUDGMENT, PROCEDURE, TAGS


class GateExtra(NamedTuple):
    """Evidence that the release gate line lists beside its verdict.

    `tracks` maps a harness to the reading of the toolkit arm on each `judgment`
    track. `lean` maps a harness where the lean arm ran to the reading of the
    lean arm on each `judgment` track. `second` maps a harness to its `judgment`
    reading under the second rater's tags.
    """

    tracks: dict[str, dict[str, wv_score.Reading]]
    second: dict[str, wv_score.Reading]
    lean: dict[str, dict[str, wv_score.Reading]]


def _listed(readings: dict[str, wv_score.Reading]) -> str:
    """Name the verdict of each track, in track order.

    Returns:
        The tracks with their verdicts, or `none`.
    """
    return ", ".join(f"{t} {r.verdict}" for t, r in sorted(readings.items())) or "none"


def _gate_evidence(extra: GateExtra) -> str:
    """Write the sentences that list the `judgment` tracks and the sensitivity reading.

    Each sentence holds one harness and one arm, so none runs long. The lean
    readings stand in their own sentences, which name the lean arm.

    Returns:
        The sentences, each starting with a space.
    """
    toolkit = [
        f" The `judgment` tracks of the toolkit arm on {harness}: {_listed(per)}."
        for harness, per in sorted(extra.tracks.items())
    ]
    lean = [
        f" The `judgment` tracks of the lean arm on {harness}: {_listed(per)}."
        for harness, per in sorted(extra.lean.items())
    ]
    second = [f"{harness} {r.verdict}" for harness, r in sorted(extra.second.items())]
    return (
        "".join(toolkit or [" The `judgment` tracks of the toolkit arm: none."])
        + "".join(lean)
        + f" Under the second rater's tags the `judgment` reading is {'; '.join(second) or 'none'}."
    )


# ADR-132 rule 7: the report names the source of the gate and its owner.
GATE_SOURCE = (
    " Source of the gate: the brief for the runs. Owner: the owner of the release decision"
    " (ADR-132 rule 7), who decides the release."
)


def _not_met(arm: str, procedure: str, loss: str, *, unread: bool) -> str:
    """Write the gate line of a gate that is not met.

    Returns:
        The line, from `Release gate: not met`.
    """
    if unread:
        head = "Release gate: not met. The `judgment` cells gave no reading on any harness."
    elif procedure:
        head = f"Release gate: not met. The only wins of the {arm} arm are `procedure` wins ({procedure})."
    else:
        head = f"Release gate: not met. The {arm} arm wins on neither `judgment` nor `procedure` tasks."
    weak = " That is weak evidence, because the base model absorbs that value."
    return f"{head}{loss}" + (weak if procedure and not unread else "")


def release_gate(
    readings: dict[str, dict[str, wv_score.Reading]],
    arm: str,
    *,
    control_holds: bool,
    complete: bool,
    extra: GateExtra,
) -> str:
    """Write the release gate line from the tag split of `arm` against base.

    `readings` maps a harness to its reading per tag. `control_holds` says if
    the registered A/A control (per track, per harness) holds. `complete`
    says if every expected slot has a scored run. With an incomplete run or a
    control that does not hold, the line reads no reading. The gate is met
    when the arm wins on `judgment` tasks on one harness or more. With no
    reading on `judgment` on every harness it is not met. The line names every
    harness where the arm loses on `judgment` tasks, and lists the evidence of
    `extra`.

    Returns:
        The gate state with its win and loss sentences, then one sentence per
        harness and arm that lists the tracks, then the sentence of the second
        rater. A run that is incomplete or has a failed control gets a line with no evidence.
    """
    if not complete:
        return "Release gate: no reading: the run is not complete."
    if not control_holds:
        return (
            "Release gate: no reading. The registered A/A control does not hold on every "
            "harness, so the scored runs are invalid."
        )
    found = {
        (tag, verdict): ", ".join(
            sorted(h for h, per in readings.items() if tag in per and per[tag].verdict == verdict)
        )
        for tag in TAGS
        for verdict in (wv_score.WINS, wv_score.LOSES)
    }
    lost = found[JUDGMENT, wv_score.LOSES]
    loss = f" It loses on `judgment` tasks on {lost}." if lost else ""
    evidence = _gate_evidence(extra)
    if found[JUDGMENT, wv_score.WINS]:
        where = found[JUDGMENT, wv_score.WINS]
        return (
            f"Release gate: met. The {arm} arm wins on `judgment` tasks on {where}.{loss} "
            f"A `judgment` win is the release-grade evidence.{evidence}{GATE_SOURCE}"
        )
    cells = [per[JUDGMENT] for per in readings.values() if JUDGMENT in per]
    unread = bool(cells) and all(r.verdict == wv_score.NO_READING for r in cells)
    line = _not_met(arm, found[PROCEDURE, wv_score.WINS], loss, unread=unread)
    return line + evidence + GATE_SOURCE
