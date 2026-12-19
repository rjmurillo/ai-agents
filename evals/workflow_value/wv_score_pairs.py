"""The registered pairs of arms that the report reads, from `protocol.json`.

A pair is an arm and its reference arm on one harness. `protocol.json` holds a
`pairs` map from harness to a list of `{arm, reference, limit}` entries. The A/A
control is not a pair: `wv_score_read.aa_control` reads it.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, NamedTuple

from .wv_score_read import read_tracks

if TYPE_CHECKING:
    from .wv_score_types import Key, Reading, Rule, TrackCost
    from .wv_types import Doc


class Pair(NamedTuple):
    """One registered pair: `arm` is read against `reference`. `limit` states what the pair cannot show."""

    arm: str
    reference: str
    limit: str


def _pair_of(harness: str, entry: Doc, arms: list[str]) -> Pair:
    """Build one pair and check its arms against the arms of the harness.

    Returns:
        The pair.

    Raises:
        ValueError: When an arm is unknown, an arm is its own reference, or a field is missing.
    """
    arm, reference = entry.get("arm"), entry.get("reference")
    if arm not in arms or reference not in arms or arm == reference:
        msg = f"pair {entry!r} on {harness} needs two different arms of {arms}"
        raise ValueError(msg)
    return Pair(str(arm), str(reference), str(entry.get("limit", "")))


def registered_pairs(cfg: Doc) -> dict[str, list[Pair]]:
    """Read the registered pairs of every harness from the protocol.

    Returns:
        The pairs per harness, in registration order.

    Raises:
        ValueError: When the protocol has no `pairs`, or a pair is not valid.
    """
    held = cfg.get("pairs")
    if not held:
        msg = "protocol.json has no pairs"
        raise ValueError(msg)
    return {
        harness: [_pair_of(harness, e, cfg["harnesses"][harness]["arms"]) for e in entries]
        for harness, entries in held.items()
    }


def read_pairs(
    costs: dict[Key, TrackCost], harness: str, pairs: list[Pair], rule: Rule
) -> dict[tuple[str, str], dict[str, Reading]]:
    """Read each registered pair of one harness on every track both arms ran.

    Returns:
        The readings per track, keyed by (arm, reference).
    """
    return {
        (p.arm, p.reference): read_tracks(costs, harness, p.arm, p.reference, rule) for p in pairs
    }
