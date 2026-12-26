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
from tests.lib.expectations import expect, expect_equal

STORE = Forge(DEFAULT_STORE)
OPUS_55 = Subject("model", "claude-opus-5-5", "high")
OPUS_56 = Subject("model", "claude-opus-5-6", "high")
REVIEW = Subject("skill", "review")
STORED = 55
FIRST, SECOND = "2026-11-28_2026-12-12", "2026-12-12_2026-12-26"


class Pin(NamedTuple):
    """A version that a test in this repository grades."""

    subject: Subject
    at: str
    version: str
    digest: str


PINS = [
    Pin(
        OPUS_55,
        "2026-12-12",
        FIRST,
        "sha256:cc79a4a93a1961971a6d4565bc745fafc10ef19b5cdb32de68ff24024b05f2fd",
    ),
    Pin(
        OPUS_55,
        "2026-12-26",
        SECOND,
        "sha256:8d0c16a5f9c335de283e3f5b8e0685a41ff19af460762dbbc88772f66a71bcfb",
    ),
    Pin(
        OPUS_56,
        "2026-12-26",
        SECOND,
        "sha256:411990e6c36e00fe3e09e66b84092f90ec09c4f2d5bb6e7d20129156611e07a2",
    ),
    Pin(
        REVIEW,
        "2026-12-26",
        SECOND,
        "sha256:97e6aac88d6bfa50ce20c0ba41ed96a869d6197cd3e47a4cd059fa512c54e1b6",
    ),
]


@pytest.mark.parametrize("pin", PINS, ids=lambda pin: f"{pin.subject.slug}-{pin.at}")
def test_the_answer_for_a_settled_date_never_changes(pin: Pin) -> None:
    expect(STORE.is_settled(pin.subject, pin.at), "a later build can change this answer")
    baseline = STORE.baseline(pin.subject, pin.at)
    expect_equal((baseline["version"], baseline["digest"]), (pin.version, pin.digest))


def test_opus_55_kept_its_behavior_in_the_next_window() -> None:
    same, checks = grade(STORE.baseline(OPUS_55, "2026-12-12"), STORE.load(OPUS_55, SECOND))
    expect(same, f"{checks}")


@pytest.mark.parametrize(
    ("kind", "name", "drift"),
    [("agent", "analyst", "tool_share"), ("skill", "autoplan", "output_tokens_p50")],
)
def test_the_limits_can_fail_on_live_data(kind: str, name: str, drift: str) -> None:
    # Negative controls: a pass above means nothing if the limits never fail.
    other = STORE.load(Subject(kind, name), SECOND)
    same, checks = grade(STORE.baseline(REVIEW, "2026-12-26"), other)
    expect(not same, f"{name} passed as the review skill")
    expect_equal([check["name"] for check in checks if check["status"] == "fail"], [drift])


def test_no_thin_agent_can_be_graded_as_the_review_skill() -> None:
    baseline = STORE.baseline(REVIEW, "2026-12-26")
    agents = [s for s in STORE.subjects() if s.kind == "agent" and SECOND in STORE.versions(s)]
    thin = [p for s in agents if not (p := STORE.load(s, SECOND))["gradeable"]]
    expect(len(thin) > 1, "no thin agent to check")
    for candidate in thin:
        with pytest.raises(NotGradeableError, match=candidate["name"]):
            grade(baseline, candidate)


def test_a_thin_live_baseline_is_refused() -> None:
    with pytest.raises(NotGradeableError):
        STORE.baseline(REVIEW, "2026-12-12")


def test_every_stored_version_is_intact() -> None:
    versions = [(s, v) for s in STORE.subjects() for v in STORE.versions(s)]
    expect(len(versions) >= STORED, f"only {len(versions)} versions are stored")
    for subject, version in versions:
        STORE.load(subject, version)


@pytest.mark.parametrize(
    ("name", "gradeable"),
    [
        ("claude-opus-5-6", True),
        ("gpt-6.2-sol", True),
        ("claude-opus-5-5", True),
        ("claude-fable-5-2", False),
        ("gpt-6.3-astra", False),
    ],
)
def test_each_router_pick_of_2026_12_26_has_a_profile(name: str, *, gradeable: bool) -> None:
    # A dated list on purpose: only the build host can add a profile, so a test
    # that read router.yaml would block every router change made elsewhere.
    pick = Subject("model", name, "high")
    stored = STORE.baseline(pick, "2026-12-26", require_gradeable=False)
    expect_equal(stored["gradeable"], gradeable)
