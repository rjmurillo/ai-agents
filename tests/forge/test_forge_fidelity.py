"""Fidelity tests on live Forge baselines (issue #8535).

Each case names a subject and a date. The baseline comes from the committed
store, not from a fixture in this file. The digest pins the exact version, so a
rewritten baseline fails here even when its own digest was recomputed.
"""

from __future__ import annotations

from typing import NamedTuple

import pytest

from scripts.forge.measure import grade
from scripts.forge.schema import NotGradeableError, Subject
from scripts.forge.store import DEFAULT_STORE, Forge

STORE = Forge(DEFAULT_STORE)
OPUS_55 = Subject("model", "claude-opus-5-5", "high")
REVIEW = Subject("skill", "review")
PICKS = [
    Subject("model", name, "high")
    for name in (
        "claude-opus-5-6",
        "gpt-6.2-sol",
        "claude-opus-5-5",
        "claude-fable-5-2",
        "gpt-6.3-astra",
    )
]
FIRST, SECOND = "2026-11-28_2026-12-12", "2026-12-12_2026-12-26"


class Pin(NamedTuple):
    """A baseline that a test graded against."""

    subject: Subject
    at: str
    version: str
    digest: str


PINS = [
    Pin(
        OPUS_55,
        "2026-12-12",
        FIRST,
        "sha256:47d5e7473ea804039c34742495774f39be6f8db88382c4f08c4344010efca9a6",
    ),
    Pin(
        REVIEW,
        "2026-12-26",
        SECOND,
        "sha256:97e6aac88d6bfa50ce20c0ba41ed96a869d6197cd3e47a4cd059fa512c54e1b6",
    ),
]


@pytest.mark.parametrize("pin", PINS, ids=lambda pin: pin.subject.slug)
def test_the_answer_for_a_past_date_never_changes(pin: Pin) -> None:
    baseline = STORE.baseline(pin.subject, pin.at)
    assert (baseline["version"], baseline["digest"]) == (pin.version, pin.digest)


def test_opus_55_kept_its_behavior_in_the_next_window() -> None:
    same, checks = grade(STORE.baseline(OPUS_55, "2026-12-12"), STORE.load(OPUS_55, SECOND))
    assert same, checks


def test_a_different_worker_is_told_apart() -> None:
    # Negative control on live data: the analyst agent must not pass as the
    # review skill, or a pass above would mean nothing.
    analyst = STORE.load(Subject("agent", "analyst"), SECOND)
    same, _ = grade(STORE.baseline(REVIEW, "2026-12-26"), analyst)
    assert not same


def test_a_thin_live_baseline_is_refused() -> None:
    with pytest.raises(NotGradeableError):
        STORE.baseline(REVIEW, "2026-12-12")


def test_every_stored_version_is_intact() -> None:
    versions = [(s, v) for s in STORE.subjects() for v in STORE.versions(s)]
    assert len(versions) >= 48
    for subject, version in versions:
        STORE.load(subject, version)


def test_each_router_pick_has_a_profile_and_the_workers_are_gradeable() -> None:
    # The picks and verdicts of 2026-12-26. A new pick needs a new build.
    stored = {
        pick.name: STORE.baseline(pick, "2026-12-26", require_gradeable=False)["gradeable"]
        for pick in PICKS
    }
    assert stored == {
        "claude-opus-5-6": True,
        "gpt-6.2-sol": True,
        "claude-opus-5-5": True,
        "claude-fable-5-2": False,
        "gpt-6.3-astra": False,
    }
