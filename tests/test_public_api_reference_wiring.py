"""Each lifecycle stage must point to the public API design references.

`autoplan` starts the stages, and `spec` and `plan` also start directly.
A stage that drops the pointer, or names a file that the library no longer ships, plans or
reviews a public API without its compatibility rules, and nothing else would report it.

Coverage:

- positive: each stage states the rule once, with its scope; each reference ships; `autoplan`
  carries the reference into all eight stages, and runs both design stages at any size tier.
- negative: a line with one reference is not the rule; a stage list with a dropped stage differs.
- edge: a stage that starts directly also names a fallback and the callers that it skips.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from tests.lib.expectations import expect, expect_equal

CLAUDE = Path(__file__).resolve().parents[1] / "src" / "claude"
LIBRARY = "skills/software-engineering-library"
REFERENCES = ("references/dotnet-api-design.md", "references/rest-api-design.md")
DIRECT_STAGES = ("skills/spec/SKILL.md", "skills/plan/SKILL.md")
STAGES = ("skills/autoplan/SKILL.md", *DIRECT_STAGES)
STAGE_NAMES = ["spec", "plan", "design", "design review", "build", "test", "review", "ship"]
CARRY = (
    "each stage's brief: spec, plan, design (`domain-design`), design review (`architect`), "
    "build, test, review, and ship."
)


def _stage_names(line: str) -> list[str]:
    listed = re.sub(r" \([^)]*\)", "", line.rsplit(":", 1)[1]).rstrip(".")
    return [name.strip().removeprefix("and ") for name in listed.split(",")]


def _rule_lines(text: str) -> list[str]:
    return [line for line in text.splitlines() if all(ref in line for ref in REFERENCES)]


def _rule(stage: str) -> str:
    lines = _rule_lines((CLAUDE / stage).read_text(encoding="utf-8"))
    expect_equal(len(lines), 1)
    return lines[0]


@pytest.mark.parametrize("stage", STAGES)
def test_stage_states_the_rule_once_with_its_scope(stage: str) -> None:
    rule = _rule(stage)

    for phrase in ("`software-engineering-library` skill", "a .NET library", "HTTP contract"):
        expect(phrase in rule, f"{stage} does not name {phrase}")
    expect("outside callers" in rule, f"{stage} has no scope")


@pytest.mark.parametrize("stage", DIRECT_STAGES)
def test_direct_stage_names_a_fallback_and_the_skipped_callers(stage: str) -> None:
    rule = _rule(stage)

    expect("`microsoft/api-guidelines`" in rule, f"{stage} has no fallback without the library")
    expect("library that others reference" in rule, f"{stage} covers every .NET library")
    expect("callers are built and deployed with it" in rule, f"{stage} does not say what to skip")


@pytest.mark.parametrize("reference", REFERENCES)
def test_named_reference_ships_with_the_library(reference: str) -> None:
    expect((CLAUDE / LIBRARY / reference).is_file(), f"{reference} is missing")


def test_autoplan_carries_the_reference_into_every_stage() -> None:
    expect_equal(_stage_names(_rule("skills/autoplan/SKILL.md")), STAGE_NAMES)


def test_autoplan_runs_the_design_stages_for_small_changes_too() -> None:
    rule = _rule("skills/autoplan/SKILL.md")

    expect(
        "run design and design review before build, at any tier" in rule,
        "Standard tier skips design",
    )


@pytest.mark.parametrize("dropped", ["design (`domain-design`), ", "review, "])
def test_stage_list_match_reports_a_dropped_stage(dropped: str) -> None:
    expect_equal(_stage_names(CARRY), STAGE_NAMES)
    expect(_stage_names(CARRY.replace(dropped, "", 1)) != STAGE_NAMES, "dropped stage not seen")


def test_rule_line_match_rejects_a_line_with_one_reference() -> None:
    expect_equal(_rule_lines("read `references/dotnet-api-design.md`"), [])
