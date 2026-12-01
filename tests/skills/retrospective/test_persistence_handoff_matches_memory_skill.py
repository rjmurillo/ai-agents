"""The retrospective persistence handoff must match the `memory` skill's write rules.

The retrospective returns learning batches to the orchestrator, which persists
them with the `memory` skill. The handoff text must name the same file naming,
entity ID form, and write procedure that `src/claude/skills/memory/SKILL.md`
states. It must not tell the reader to name files `{domain}-{topic}.md`: the
memory skill names a memory `<topic>/<descriptive-name>` and gives it the
entity ID `{domain}-{description}`.
"""

from __future__ import annotations

from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
MEMORY_SKILL = REPO_ROOT / "src" / "claude" / "skills" / "memory" / "SKILL.md"
PARTIAL = (
    REPO_ROOT
    / "templates"
    / "agents"
    / "partials"
    / "retrospective-integration-with-skillbook.mustache"
)
SHARED = REPO_ROOT / "templates" / "agents" / "retrospective.shared.md"
RECURSIVE = (
    REPO_ROOT
    / "src"
    / "claude"
    / "skills"
    / "retrospective"
    / "references"
    / "recursive-extraction.md"
)
HANDOFF_SOURCES = [PARTIAL, SHARED, RECURSIVE]
OLD_FILE_NAMING = "`{domain}-{topic}.md`"


def _squash(path: Path) -> str:
    return " ".join(path.read_text(encoding="utf-8").split())


@pytest.mark.parametrize("path", HANDOFF_SOURCES, ids=lambda p: p.name)
def test_handoff_does_not_use_the_file_naming_the_memory_skill_lacks(path: Path) -> None:
    assert OLD_FILE_NAMING not in _squash(path)


def test_memory_skill_states_the_naming_the_handoff_relies_on() -> None:
    memory = _squash(MEMORY_SKILL)
    assert "`<topic>/<descriptive-name>`" in memory
    assert "`{domain}-{description}`" in memory
    assert "## Write a Durable Project Fact" in MEMORY_SKILL.read_text(encoding="utf-8")
    assert "## Serena Write Conventions" in MEMORY_SKILL.read_text(encoding="utf-8")


@pytest.mark.parametrize("path", [PARTIAL, SHARED], ids=lambda p: p.name)
def test_handoff_names_the_memory_skill_write_procedure_and_naming(path: Path) -> None:
    text = _squash(path)
    assert "`<topic>/<descriptive-name>`" in text
    assert "entity ID `{domain}-{description}`" in text
    assert "Write a Durable Project Fact" in text
    assert "Serena Write Conventions" in text


def test_recursive_extraction_uses_memory_names_and_entity_ids() -> None:
    text = _squash(RECURSIVE)
    assert (
        "Name each memory `<topic>/<descriptive-name>` with entity ID `{domain}-{description}`"
        in text
    )
    assert "Assign entity IDs `{domain}-{description}` in kebab-case" in text
    assert "Skill-{Category}-{NNN}" not in text
