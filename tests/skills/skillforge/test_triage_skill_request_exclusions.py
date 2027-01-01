"""Triage ignores exclusion clauses, and reads "make the X skill better" as improve."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from tests.lib.expectations import expect_equal
from tests.skills.skillforge.triage_support import run_triage, triage

if TYPE_CHECKING:
    from collections.abc import Mapping


def test_exclusion_clause_does_not_explain_a_query_about_notes() -> None:
    """A query word "notes" stems to "not", so "Not for X" clauses used to match it."""
    skill = {"name": "sync", "description": "Check spec drift. Not docs (technical-writing)."}

    expect_equal(triage.count_explained_terms(["notes"], skill), 0)
    expect_equal(triage.count_explained_terms(["specs"], skill), 1)
    expect_equal(triage.trigger_covering_skills("notes", [skill]), [])
    expect_equal([m["name"] for m in triage.trigger_covering_skills("specs", [skill])], ["sync"])


def test_an_excluded_topic_is_not_evidence_for_the_skill() -> None:
    skills = [
        {"name": "debug", "description": "Fix a bug. Not blocked pushes (playbook). Traces too."},
        {
            "name": "scan",
            "description": "Find holes. Do NOT use for blocked pushes (use playbook).",
        },
    ]

    expect_equal(triage.trigger_covering_skills("blocked pushes", skills), [])
    expect_equal(triage.count_explained_terms(["blocked", "pushes"], skills[0]), 0)
    expect_equal(triage.count_explained_terms(["bug", "traces"], skills[0]), 2)


@pytest.mark.parametrize(
    ("query", "name"),
    [
        ("make the github skill better", "github"),
        ("SkillForge: make the github skill better", "github"),
        ("make build skill better", "build"),
        ("SkillForge: make build skill better", "build"),
        ("SkillForge: improve build skill", "build"),
        ("make this skill better", None),
        ("improve the github skill", "github"),
    ],
)
def test_make_a_skill_better_is_an_improve_request(query: str, name: str | None) -> None:
    category, signals = triage.classify_input(query)

    expect_equal(category, triage.InputCategory.EXPLICIT_IMPROVE)
    expect_equal(signals["mentioned_skill_name"], name)


@pytest.mark.parametrize(
    "query",
    [
        "make a skill for better commit messages",
        "make a skill better than the current linter",
        "make a new skill better suited to Terraform",
    ],
)
def test_make_a_skill_stays_a_create_request(query: str) -> None:
    category, _ = triage.classify_input(query)

    expect_equal(category, triage.InputCategory.EXPLICIT_CREATE)


def test_make_without_better_does_not_name_the_skill_to_improve() -> None:
    _, signals = triage.classify_input("the github skill needs to make the pr skill run first")

    expect_equal(signals["mentioned_skill_name"], None)


def test_the_real_index_holds_no_evidence_from_an_exclusion_clause(
    real_index: Mapping[str, list[triage.SkillRecord]],
) -> None:
    """Keywords come from the whole description line, so they must skip the clause too."""
    skills = {skill["name"]: skill for skill in real_index["skills"]}

    expect_equal(triage.count_explained_terms(["blocked", "pushes"], skills["debug"]), 0)
    expect_equal(
        triage.trigger_covering_skills("release notes", [skills["pipeline-validator"]]), []
    )
    expect_equal(triage.count_explained_terms(["github"], skills["pipeline-validator"]), 0)


def test_make_better_targets_the_named_skill_on_the_real_index(
    real_index: Mapping[str, list[triage.SkillRecord]], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(triage, "load_skill_index", lambda: real_index)

    expect_equal(
        run_triage("make the github skill better")["action"], triage.Action.IMPROVE_EXISTING
    )
    expect_equal(run_triage("make this skill better")["action"], triage.Action.CLARIFY)


def test_the_word_not_in_a_query_does_not_lower_the_skill_match() -> None:
    """Skill text drops "not", so a query that keeps it would count an unexplained term."""
    skill = {"name": "pr", "description": "Fix a blocked push hook. Do NOT use for bugs."}

    expect_equal(triage.tokenize_for_scoring("push hook not blocked"), ["push", "hook", "blocked"])
    expect_equal(
        triage.trigger_covering_skills("push hook not blocked", [skill]),
        triage.trigger_covering_skills("push hook blocked", [skill]),
    )
    expect_equal(
        [m["name"] for m in triage.trigger_covering_skills("push hook not blocked", [skill])],
        ["pr"],
    )
