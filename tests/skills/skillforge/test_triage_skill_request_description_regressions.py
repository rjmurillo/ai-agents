"""Regression tests for description terms SkillForge triage depends on."""

from __future__ import annotations

import math

import pytest

from tests.skills.skillforge.triage_support import run_triage, triage


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def _require_equal(actual: object, expected: object) -> None:
    _require(actual == expected, f"expected {actual!r} to equal {expected!r}")


def _triaged(query: str, real_index: dict, monkeypatch: pytest.MonkeyPatch) -> dict:
    monkeypatch.setattr(triage, "load_skill_index", lambda: real_index)
    return run_triage(query)


def test_pending_retrospectives_stay_covered_on_the_real_index(
    real_index: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = _triaged("Do I have a skill for listing pending retros?", real_index, monkeypatch)

    _require_equal(data["action"], triage.Action.CLARIFY)
    _require(
        "retrospective" in data["details"]["recommended_skills"],
        "retrospective must be recommended",
    )


def test_pr_review_stays_first_for_review_comments_plus_merge_readiness(
    real_index: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = _triaged(
        "Which skill can respond to review comments and tell me if it can merge?",
        real_index,
        monkeypatch,
    )

    _require_equal(data["action"], triage.Action.USE_EXISTING)
    _require_equal(data["top_matches"][0]["name"], "pr-review")


@pytest.mark.parametrize(
    ("query", "skill_name"),
    [
        ("grill me on the requirements", "requirements-interview"),
        ("define the requirements", "spec"),
        ("formalize requirements", "spec-generator"),
        ("trace references for this method", "using-serena-symbols"),
    ],
)
def test_distinguishing_request_terms_keep_their_owner_visible(
    query: str,
    skill_name: str,
    real_index: dict,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    data = _triaged(query, real_index, monkeypatch)

    _require_equal(data["action"], triage.Action.CLARIFY)
    match = next(m for m in data["top_matches"] if m["name"] == skill_name)
    _require(math.isclose(match["coverage"], 1.0), "coverage must be 1.0")


def test_security_detection_stays_first_for_security_agent_review_triage(
    real_index: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = _triaged("should the security agent review this", real_index, monkeypatch)

    _require_equal(data["action"], triage.Action.USE_EXISTING)
    _require_equal(data["top_matches"][0]["name"], "security-detection")


def test_finished_work_skill_capture_stays_on_skillify(
    real_index: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = _triaged("turn the workflow we just finished into a skill", real_index, monkeypatch)

    _require_equal(data["action"], triage.Action.CLARIFY)
    _require_equal(data["top_matches"][0]["name"], "skillify")
