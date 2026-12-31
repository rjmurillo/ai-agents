"""The skill-bootstrap mining path finds the types that skillopt can carry."""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

from tests.lib.expectations import expect_equal, expect_in

REPO_ROOT = Path(__file__).resolve().parents[3]
SKILLOPT_SCRIPTS = REPO_ROOT / "src/claude/skills/skillopt/scripts"
sys.path.insert(0, str(SKILLOPT_SCRIPTS))
try:
    import change_schema
finally:
    sys.path.remove(str(SKILLOPT_SCRIPTS))

ROOTS = (
    ".claude",
    "src/claude",
    "src/copilot-cli",
    "src/codex",
    "src/cursor",
    "src/muse",
    "src/hermes/project-toolkit-authoring",
)
REFERENCE = "references/instruction-changes.md"


def _skill(root: str) -> Path:
    return REPO_ROOT / root / "skills" / "skill-bootstrap"


def _section(text: str, heading: str) -> str:
    return text.split(f"\n## {heading}\n", 1)[1].split("\n## ", 1)[0]


def _reference() -> str:
    return (_skill("src/claude") / REFERENCE).read_text("utf-8")


@pytest.mark.parametrize("root", ROOTS)
def test_the_skill_states_the_two_instance_bar_and_the_owner(root: str) -> None:
    text = (_skill(root) / "SKILL.md").read_text("utf-8")
    section = _section(text, "Repeated instruction changes")
    expect_in(f"({REFERENCE})", section)
    expect_in("one merged instance `ONE_INSTANCE` and drop it", section)
    expect_in("to `skillopt` (Instruction changes), not `skillforge`", section)
    expect_in("For `mine our repeated instruction changes`", section)
    expect_equal((_skill(root) / REFERENCE).read_text("utf-8"), _reference())


def test_the_mined_types_are_the_types_skillopt_accepts() -> None:
    rows = re.findall(r"^\| `([a-z-]+)` \|", _section(_reference(), "Classify"), re.MULTILINE)
    expect_equal(rows, list(change_schema.TYPES))


def test_the_reference_drops_a_type_with_one_instance() -> None:
    count = " ".join(_section(_reference(), "Count instances").split())
    expect_in("label the type `ONE_INSTANCE` and drop it", count)
    expect_in("treat it as a guess until you find the instances yourself", count)


def test_the_reference_routes_an_existing_instruction_to_skillopt() -> None:
    route = " ".join(_section(_reference(), "Route").split())
    expect_in("goes to `skillopt`, with the type as its input", route)
    expect_in("`skillopt: UNAVAILABLE`", route)
