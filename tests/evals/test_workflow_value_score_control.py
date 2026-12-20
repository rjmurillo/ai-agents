"""Tests for the registered A/A control of evals/workflow_value/wv_score.py.

The control holds when every registered track ties. Expected values are worked by hand.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import wv_score as ws
from tests.evals.workflow_value_score_support import BAND, TRACKS, tc
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from evals.workflow_value.wv_types import Doc


def _costs(*cells: tuple[str, str, ws.TrackCost]) -> dict[ws.Key, ws.TrackCost]:
    return {("claude", arm, track): cost for arm, track, cost in cells}


def _control(costs: dict[ws.Key, ws.TrackCost], tracks: list[str] | None = None) -> Doc:
    registered = tracks if tracks is not None else TRACKS
    return ws.aa_control(costs, "claude", ("aa", "base"), ws.Rule(BAND, "judged"), registered)


def test_control_holds_when_every_registered_track_ties() -> None:
    costs = _costs(
        ("base", "t1", tc(1, 1000)),
        ("aa", "t1", tc(1, 1100)),
        ("base", "t2", tc(1, 1000)),
        ("aa", "t2", tc(1, 900)),
    )
    result = _control(costs)
    verify_equal(result["holds"], expected=True)
    verify_equal((result["outside"], result["missing"], result["no_reading"]), ([], [], []))
    verify_equal(sorted(result["readings"]), TRACKS)


def test_control_breaks_when_a_registered_track_has_no_aa_runs() -> None:
    costs = _costs(("base", "t1", tc(1, 1000)), ("aa", "t1", tc(1, 1000)), ("base", "t2", tc(1, 9)))
    result = _control(costs)
    verify_equal(result["holds"], expected=False)
    verify_equal(result["missing"], ["t2"])


def test_control_breaks_when_a_registered_track_has_no_base_runs() -> None:
    costs = _costs(("base", "t1", tc(1, 1000)), ("aa", "t1", tc(1, 1000)), ("aa", "t2", tc(1, 9)))
    result = _control(costs)
    verify_equal(result["holds"], expected=False)
    verify_equal(result["missing"], ["t2"])


def test_control_holds_with_a_no_reading_track_and_names_it() -> None:
    costs = _costs(
        ("base", "t1", tc(1, 1000)),
        ("aa", "t1", tc(1, 1000)),
        ("base", "t2", tc(0, 1000)),
        ("aa", "t2", tc(0, 1000)),
    )
    result = _control(costs)
    verify_equal(result["holds"], expected=True)
    verify_equal(result["no_reading"], ["t2"])
    verify_equal(result["outside"], [])


@pytest.mark.parametrize(("aa_tokens", "side"), [(1300, "loses"), (700, "wins")])
def test_control_breaks_when_a_track_reads_wins_or_loses(aa_tokens: int, side: str) -> None:
    costs = _costs(
        ("base", "t1", tc(1, 1000)),
        ("aa", "t1", tc(1, 1000)),
        ("base", "t2", tc(1, 1000)),
        ("aa", "t2", tc(1, aa_tokens)),
    )
    result = _control(costs)
    verify_equal(result["holds"], expected=False)
    verify_equal(result["outside"], ["t2"])
    verify_equal(result["readings"]["t2"].verdict, side)


def test_control_ignores_unregistered_tracks_and_needs_a_registered_one() -> None:
    costs = _costs(("base", "t9", tc(1, 1000)), ("aa", "t9", tc(1, 5000)))
    verify_equal(_control(costs, ["t9"])["holds"], expected=False)
    other = _control(costs, ["t1"])
    verify_equal((other["holds"], other["missing"], other["readings"]), (False, ["t1"], {}))
    empty = _control(costs, [])  # an empty registry holds nothing and misses nothing
    verify_equal((empty["holds"], empty["missing"]), (False, []))
