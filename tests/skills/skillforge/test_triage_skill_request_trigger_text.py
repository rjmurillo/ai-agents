"""Triage reads skill trigger sections before it answers CREATE_NEW (issue #7800)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING, TypedDict

import pytest

from tests.lib.expectations import expect, expect_equal
from tests.skills.skillforge.triage_support import (
    discover_skills,
    run_triage,
    triage,
)

if TYPE_CHECKING:
    from collections.abc import Mapping

EVAL_DIR = Path(__file__).resolve().parents[3] / "evals" / "skill-description-routing"

# Routing-eval queries that answered CREATE_NEW on main at 4c2354cf64
# (2026-12-20). Each one names a topic an existing skill's trigger sections cover.
PINNED_QUERY_IDS = [
    "chaos-experiment:close",
    "business-strategy:close",
    "cva-analysis:close",
    "destructive-change-safety:close",
    "git-advanced-workflows:paraphrase",
    "decision-critic:paraphrase",
    "observability:paraphrase",
    "panning-for-gold:paraphrase",
]


class EvalRow(TypedDict):
    """One row of queries.json or triage_negatives.json; negatives name no skill."""

    id: str
    query: str
    skill: str | None


def _skill(name: str, description: str, trigger_text: str = "") -> triage.SkillRecord:
    return triage.SkillRecord(
        name=name, description=description, triggers=[], trigger_text=trigger_text
    )


def _eval_rows(name: str) -> dict[str, EvalRow]:
    rows = json.loads((EVAL_DIR / name).read_text(encoding="utf-8"))
    return {row["id"]: row for row in rows}


def test_extract_trigger_text_reads_triggers_and_when_to_use_sections() -> None:
    content = (
        "---\nname: demo\n---\n# Demo\n\nIntro prose about kubernetes.\n\n"
        "## Triggers\n\n- `rotate secrets`\n- `audit vault`\n\n"
        "## Process\n\nStep text about terraform.\n\n"
        "## When to Use\n\nUse it when a credential leaks.\n"
    )

    text = discover_skills.extract_trigger_text(content)

    expect("rotate secrets" in text, text)
    expect("credential leaks" in text, text)
    expect("kubernetes" not in text, text)
    expect("terraform" not in text, text)


def test_extract_trigger_text_keeps_subsections_and_stops_at_same_level() -> None:
    content = (
        "## Triggers\n\nTop line.\n\n### Examples\n\nNested example.\n\n"
        "## Anti-Patterns\n\nNever this.\n"
    )

    text = discover_skills.extract_trigger_text(content)

    expect_equal(text, "Top line. ### Examples Nested example.")


def test_extract_trigger_text_reads_a_heading_inside_a_fence_as_text() -> None:
    content = "## Triggers\n\n```markdown\n## Example\n```\n\nuse when rotating keys\n"

    text = discover_skills.extract_trigger_text(content)

    expect_equal(text, "use when rotating keys")


def test_extract_trigger_text_leaves_out_fenced_sample_commands() -> None:
    content = (
        "## Quick Start\n\nScore one file.\n\n```bash\n"
        "python3 score.py src/services/auth.py\n```\n\nRead the report.\n"
    )

    expect_equal(discover_skills.extract_trigger_text(content), "Score one file. Read the report.")


def test_extract_trigger_text_drops_a_short_fence_inside_a_long_one() -> None:
    content = "## Quick Start\n\nA.\n\n````markdown\n```sh\nsrc services auth\n```\n````\n\nB.\n"

    expect_equal(discover_skills.extract_trigger_text(content), "A. B.")


def test_extract_trigger_text_keeps_a_fence_open_on_the_other_marker() -> None:
    content = "## Triggers\n\nA.\n\n```text\n~~~\nsample\n```\n\nB.\n"

    expect_equal(discover_skills.extract_trigger_text(content), "A. B.")


def test_extract_trigger_text_drops_a_tilde_fence() -> None:
    expect_equal(
        discover_skills.extract_trigger_text("## Triggers\n\nA.\n~~~\nx\n~~~\nB.\n"), "A. B."
    )


def test_extract_trigger_text_drops_an_unclosed_fence_to_the_end() -> None:
    expect_equal(
        discover_skills.extract_trigger_text("## Triggers\n\nA.\n```\nx\n## Later\n"), "A."
    )


def test_extract_trigger_text_ignores_a_trigger_title_inside_a_fence() -> None:
    content = "## Overview\n\n~~~markdown\n## When to Use\nTemplate filler\n~~~\n"

    expect_equal(discover_skills.extract_trigger_text(content), "")


def test_extract_trigger_text_ends_a_section_at_a_level_one_heading() -> None:
    content = "## Triggers\n\nrotate keys\n\n# Appendix\n\nkubernetes terraform\n"

    expect_equal(discover_skills.extract_trigger_text(content), "rotate keys")


def test_extract_trigger_text_reads_crlf_and_closing_hashes() -> None:
    content = "## Triggers ##\r\n\r\n- `rotate`\r\n## Next\r\nother\r\n"

    expect_equal(discover_skills.extract_trigger_text(content), "- `rotate`")


def test_extract_trigger_text_stays_fast_on_long_heading_lines() -> None:
    content = "## " + " \t" * 50000 + "x\n## " + "#" * 100000 + " \n"

    expect_equal(discover_skills.extract_trigger_text(content), "")


def test_extract_trigger_text_returns_empty_without_a_trigger_section() -> None:
    expect_equal(discover_skills.extract_trigger_text("# Title\n\n## Process\n\nSteps.\n"), "")


def test_extract_trigger_text_is_cut_at_the_limit() -> None:
    content = "## Triggers\n\n" + "word " * 2000

    text = discover_skills.extract_trigger_text(content)

    expect_equal(len(text), discover_skills.TRIGGER_TEXT_LIMIT)


def test_extract_trigger_text_leaves_out_a_do_not_use_list() -> None:
    content = (
        "## When to Use This Skill\n\n"
        "Use when the user wants a prompt improved.\n\n"
        "Do NOT use for:\n\n"
        "- Writing prompts from scratch\n"
        "- Non-prompt content such as code,\n"
        "  documentation, or configuration\n\n"
        "Pair it with a review of the output.\n"
    )

    text = discover_skills.extract_trigger_text(content)

    expect_equal(
        text, "Use when the user wants a prompt improved. Pair it with a review of the output."
    )


def test_extract_trigger_text_keeps_yes_rows_and_drops_no_rows() -> None:
    content = (
        "## When to Use\n\n"
        "| Situation | Use This Skill? |\n"
        "|-----------|----------------|\n"
        "| New architectural decision | Yes |\n"
        "| Changing an ADR status after review | No, `adr-review` sets it |\n"
    )

    text = discover_skills.extract_trigger_text(content)

    expect("New architectural decision" in text, text)
    expect("status" not in text, text)


def test_extract_trigger_text_drops_an_instead_list_but_keeps_instead_in_prose() -> None:
    content = (
        "## When to Use\n\n"
        "Route the request through the table instead of guessing.\n\n"
        "Use **codeql-scan** instead when:\n\n"
        "- Running a full SAST analysis\n"
    )

    text = discover_skills.extract_trigger_text(content)

    expect_equal(text, "Route the request through the table instead of guessing.")


def test_extract_trigger_text_drops_a_single_do_not_line() -> None:
    content = "## Triggers\n\nScan for secrets.\nDo not use this skill to audit DX.\n"

    expect_equal(discover_skills.extract_trigger_text(content), "Scan for secrets.")


def test_parse_skill_file_stores_trigger_text(tmp_path: Path) -> None:
    skill_md = tmp_path / "demo" / "SKILL.md"
    skill_md.parent.mkdir()
    skill_md.write_text(
        "---\nname: demo\ndescription: Short.\n---\n## Triggers\n\n- `rotate secrets`\n",
        encoding="utf-8",
    )

    parsed = discover_skills.parse_skill_file(skill_md, "fixture", 1)

    if parsed is None:
        pytest.fail("parse_skill_file returned None")
    expect_equal(parsed["trigger_text"], "- `rotate secrets`")


def _fixture_skills() -> list[triage.SkillRecord]:
    skills = [_skill(f"filler-{i}", f"Filler skill number {i} about reports.") for i in range(10)]
    secrets = _skill("secret-hygiene", "Keep credentials safe.")
    secrets["trigger_text"] = "rotate leaked api tokens and purge them from git history"
    return [*skills, secrets]


def test_trigger_text_covers_a_topic_the_description_does_not() -> None:
    skills = _fixture_skills()

    covering = triage.trigger_covering_skills("rotate the leaked tokens in git history", skills)

    expect_equal([m["name"] for m in covering], ["secret-hygiene"])
    expect(covering[0]["share"] >= triage.TRIGGER_COVERAGE_MIN, str(covering))


def test_index_without_trigger_text_keeps_the_old_behavior() -> None:
    skills = _fixture_skills()
    skills[-1].pop("trigger_text")

    expect_equal(
        triage.trigger_covering_skills("rotate the leaked tokens in git history", skills), []
    )


def test_legacy_trigger_phrases_are_not_cover_evidence() -> None:
    skills = _fixture_skills()
    skills[-1].pop("trigger_text")
    skills[-1]["triggers"] = ["rotate leaked api tokens and purge them from git history"]

    expect_equal(
        triage.trigger_covering_skills("rotate the leaked tokens in git history", skills), []
    )


def test_two_shared_words_in_a_longer_query_do_not_cover_it() -> None:
    skills = _fixture_skills()
    skills[-1]["trigger_text"] = "clean up merged branches"
    query = "clean up old photos on my phone"
    triage_min = triage.TRIGGER_MIN_TERMS
    try:
        triage.TRIGGER_MIN_TERMS = 2
        expect_equal(
            [m["name"] for m in triage.trigger_covering_skills(query, skills)], ["secret-hygiene"]
        )
    finally:
        triage.TRIGGER_MIN_TERMS = triage_min

    expect_equal(triage.trigger_covering_skills(query, skills), [])


def test_a_short_query_needs_every_term_explained() -> None:
    skills = _fixture_skills()

    expect_equal(
        [m["name"] for m in triage.trigger_covering_skills("leaked tokens", skills)],
        ["secret-hygiene"],
    )


def test_a_short_query_with_one_unexplained_term_is_not_covered() -> None:
    skills = _fixture_skills()

    expect_equal(triage.trigger_covering_skills("leaked saffron", skills), [])


def test_equal_shares_sort_by_name() -> None:
    skills = [_skill(name, "rotate leaked api tokens") for name in ("zeta", "alpha", "mid")]
    skills += [_skill(f"filler-{i}", "reports") for i in range(10)]

    covering = triage.trigger_covering_skills("rotate leaked api tokens", skills)

    expect_equal([m["name"] for m in covering], ["alpha", "mid", "zeta"])


def test_trigger_text_does_not_cover_an_unrelated_topic() -> None:
    covering = triage.trigger_covering_skills(
        "tune postgres autovacuum for a write heavy table", _fixture_skills()
    )

    expect_equal(covering, [])


def test_empty_query_or_index_covers_nothing() -> None:
    expect_equal(triage.trigger_covering_skills("create a skill", _fixture_skills()), [])
    expect_equal(triage.trigger_covering_skills("rotate leaked tokens", []), [])


@pytest.mark.parametrize(
    "category",
    [
        triage.InputCategory.GENERAL,
        triage.InputCategory.SKILL_QUESTION,
        triage.InputCategory.TASK_REQUEST,
    ],
)
def test_trigger_matches_turn_create_new_into_clarify(category: str) -> None:
    trigger_matches = [triage.TriggerMatch(name="secret-hygiene", share=0.6)]

    action, details = triage.make_triage_decision(
        category, {}, [], "rotate the leaked tokens in git history", trigger_matches=trigger_matches
    )

    expect_equal(action, triage.Action.CLARIFY)
    expect_equal(details["recommended_skills"], ["secret-hygiene"])
    expect_equal(details["trigger_matches"], trigger_matches)


@pytest.mark.parametrize(
    "category",
    [
        triage.InputCategory.GENERAL,
        triage.InputCategory.SKILL_QUESTION,
        triage.InputCategory.TASK_REQUEST,
        triage.InputCategory.EXPLICIT_CREATE,
    ],
)
def test_no_trigger_matches_keeps_create_new(category: str) -> None:
    action, _ = triage.make_triage_decision(
        category, {}, [], "rotate the leaked tokens in git history", trigger_matches=[]
    )

    expect_equal(action, triage.Action.CREATE_NEW)


def test_explicit_create_ignores_trigger_matches() -> None:
    action, _ = triage.make_triage_decision(
        triage.InputCategory.EXPLICIT_CREATE,
        {},
        [],
        "create a skill for rotating leaked tokens",
        trigger_matches=[triage.TriggerMatch(name="secret-hygiene", share=0.6)],
    )

    expect_equal(action, triage.Action.CREATE_NEW)


@pytest.mark.parametrize("query_id", PINNED_QUERY_IDS)
def test_pinned_eval_query_lists_its_skill_on_the_real_index(
    query_id: str,
    real_index: Mapping[str, list[triage.SkillRecord]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    row = _eval_rows("queries.json")[query_id]
    monkeypatch.setattr(triage, "load_skill_index", lambda: real_index)

    data = run_triage(row["query"])

    expect(data["action"] == triage.Action.CLARIFY, str(data["details"]))
    expect("trigger_matches" in data["details"], str(data["details"]))
    expect(data["details"]["recommended_skills"][0] == row["skill"], str(data["details"]))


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


def test_clarify_output_names_the_covering_skills() -> None:
    details = triage.trigger_clarification([triage.TriggerMatch(name="memory", share=0.6)])
    result = triage.Result(
        success=True,
        message="ok",
        data={"action": triage.Action.CLARIFY, "details": details, "top_matches": []},
    )

    text = triage.format_output(result)

    expect("covering skills fits: memory" in text, text)


@pytest.mark.parametrize(
    ("query", "unrelated"),
    [
        # The skill's "Do NOT use for:" list names this topic.
        ("I need help writing prompts from scratch", "prompt-engineer"),
        # A "No" row in the skill's applicability table carried the word "sets".
        (
            (
                "Do the changes violate the indentation, naming or CRLF rules set in"
                " Directory.Build.props?"
            ),
            "adr-generator",
        ),
        # Legacy trigger captures ran across workflow prose ("json", "read").
        (
            (
                "Export this month's agent invocation numbers as JSON so the dashboard job"
                " can read them."
            ),
            "skillify",
        ),
    ],
)
def test_review_regressions_do_not_cover_an_unrelated_skill(
    query: str, unrelated: str, real_index: Mapping[str, list[triage.SkillRecord]]
) -> None:
    category, _ = triage.classify_input(query)

    covering = triage.trigger_covering_skills(query, real_index["skills"], category)

    expect(unrelated not in [match["name"] for match in covering], str(covering))


@pytest.mark.parametrize("query_id", sorted(_eval_rows("triage_negatives.json")))
def test_negative_control_query_is_not_covered_by_trigger_text(
    query_id: str, real_index: Mapping[str, list[triage.SkillRecord]]
) -> None:
    row = _eval_rows("triage_negatives.json")[query_id]
    category, _ = triage.classify_input(row["query"])

    covering = triage.trigger_covering_skills(row["query"], real_index["skills"], category)

    expect(covering == [], str(covering))
