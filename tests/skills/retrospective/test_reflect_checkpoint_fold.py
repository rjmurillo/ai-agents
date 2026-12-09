"""Contract tests for the reflect and checkpoint fold into retrospective.

ADR-131 (Amendment 2026-12-08) folded the `reflect` and `checkpoint` skills
into `retrospective`. Reflect mode lives in `references/reflect.md` and its
`references/reflect-*.md` detail files. Checkpoint mode lives in
`references/checkpoint.md` and `references/checkpoint-steps.md`. These tests pin
what a later edit can break without another gate noticing: the moved
procedures, the description triggers, the argument dispatch, the retired skill
trees, and the repointed callers.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import pytest

from tests.require_support import require
from tests.skills.fold_contract_support import frontmatter_description, read_text

# Any value a test checks.
_Value = Any


def _verify(condition: _Value, message: str = "requirement failed") -> None:
    """Fail the test with message unless condition is truthy.

    Args:
        condition: The value that must be truthy.
        message: The failure text.
    """
    require(condition, message)


_ROOT = Path(__file__).resolve().parents[3]
_PARENT = _ROOT / "src" / "claude" / "skills" / "retrospective"
_REFS = _PARENT / "references"
_TEMPLATE = _ROOT / "templates" / "skills" / "retrospective.SKILL.md.tmpl"
_DESCRIPTION = (
    "Extract confidence-rated lessons after a correction or praise "
    '("no", "wrong", "perfect"), save a redacted snapshot of decisions and next steps '
    "(`checkpoint this`), or run a full retrospective."
)
_RETIRED = ("reflect", "checkpoint")
_MOVED = (
    "reflect.md",
    "reflect-triggers.md",
    "reflect-phase2-signal-detection.md",
    "reflect-phase3-4-propose-persist.md",
    "reflect-decision-tree-and-examples.md",
    "reflect-integration-and-design.md",
    "checkpoint.md",
    "checkpoint-steps.md",
)
_RENDERED_ROOTS = [
    _ROOT / ".claude" / "skills",
    _ROOT / "src" / "claude" / "skills",
    _ROOT / "src" / "codex" / "skills",
    _ROOT / "src" / "copilot-cli" / "skills",
    _ROOT / "src" / "cursor" / "skills",
    _ROOT / "src" / "muse" / "skills",
    _ROOT / "src" / "hermes" / "project-toolkit-knowledge" / "skills",
]
_RETIRED_ROOTS = [*_RENDERED_ROOTS, _ROOT / ".agents" / "skills"]
_CALLERS = (
    "docs/skills/README.md",
    "docs/skills/retrospective.md",
    "templates/skills/autoplan.SKILL.md.tmpl",
    "templates/skills/memory-reflexion.SKILL.md.tmpl",
    "templates/skills/retrospective.SKILL.md.tmpl",
    "templates/platforms/hermes.yaml",
)


@pytest.mark.parametrize("name", _RETIRED)
def test_the_retired_skill_leaves_no_tree_behind(name: str) -> None:
    _verify(not (_ROOT / "templates" / "skills" / f"{name}.SKILL.md.tmpl").exists())
    _verify(not (_ROOT / "docs" / "skills" / f"{name}.md").exists())
    _verify(not (_ROOT / "tests" / "skills" / name).exists())
    _verify(not (_ROOT / "evals" / "skills" / name).exists())


@pytest.mark.parametrize("root", _RETIRED_ROOTS, ids=lambda root: str(root.relative_to(_ROOT)))
@pytest.mark.parametrize("name", _RETIRED)
def test_no_rendered_root_carries_the_retired_skill(root: Path, name: str) -> None:
    retired = root / name
    _verify(not os.path.lexists(retired), f"{retired} still exists, or is a dangling link")


@pytest.mark.parametrize("root", _RENDERED_ROOTS[1:], ids=lambda root: str(root.relative_to(_ROOT)))
@pytest.mark.parametrize("name", _MOVED)
def test_each_mirror_carries_the_moved_references(root: Path, name: str) -> None:
    moved = root / "retrospective" / "references" / name
    _verify(moved.is_file(), f"{moved} is missing")


@pytest.mark.parametrize("root", _RENDERED_ROOTS[1:], ids=lambda root: str(root.relative_to(_ROOT)))
def test_each_mirror_carries_the_observation_template(root: Path) -> None:
    moved = root / "retrospective" / "templates" / "reflect-skill-observations-template.md"
    _verify(moved.is_file(), f"{moved} is missing")


def test_the_description_names_each_folded_trigger() -> None:
    _verify(frontmatter_description(read_text(_TEMPLATE)) == _DESCRIPTION)


def test_the_argument_dispatch_reaches_each_mode() -> None:
    body = read_text(_TEMPLATE)
    flat = body.replace("\n", " ")
    _verify("When the first word is `reflect`, follow references/reflect.md." in flat)
    _verify("When it is `checkpoint`, follow references/checkpoint.md" in flat)
    _verify("reflect | checkpoint [label]" in body)


def test_the_trigger_table_routes_to_each_mode() -> None:
    triggers = read_text(_TEMPLATE).split("## Triggers\n", 1)[1].split("\n## ", 1)[0]
    _verify("| `checkpoint this` | Checkpoint mode" in triggers)
    _verify("| `learn from this mistake` | Reflect mode" in triggers)


def test_the_parent_is_a_front_door_skill_for_autoplan() -> None:
    text = read_text(_TEMPLATE)
    _verify("role: front-door" in text)
    _verify("invoker: autoplan" in text)
    _verify("invoker: checkpoint" not in text)


def test_checkpoint_mode_stays_user_triggered() -> None:
    text = read_text(_REFS / "checkpoint.md")
    _verify("never route to it automatically" in text)
    _verify("Do not commit, push, or merge" in text)
    _verify("vendor-portability:" in text)
    _verify("vendor-portability-exec:" in text)


def test_reflect_mode_keeps_its_phases_and_threshold() -> None:
    text = read_text(_REFS / "reflect.md")
    for needle in (
        "### Phase 1: Identify the Target Skill",
        "### Phase 2: Analyze the Conversation",
        "### Phase 3: Propose Learnings",
        "### Phase 4: Persist Learnings to Memory",
        ">=1 HIGH, >=2 MED",
        "**Always\nshow changes before applying.**",
    ):
        _verify(needle in text, f"{needle!r} missing from reflect.md")


@pytest.mark.parametrize("name", _MOVED)
def test_moved_references_carry_no_unrendered_partial(name: str) -> None:
    text = read_text(_REFS / name)
    _verify("{{>" not in text, f"{name} holds a template partial that no build renders")
    _verify("$ARGUMENTS" not in text, f"{name} holds $ARGUMENTS, which only SKILL.md receives")


@pytest.mark.parametrize("path", _CALLERS)
def test_callers_name_no_retired_skill(path: str) -> None:
    text = read_text(_ROOT / path)
    for name in _RETIRED:
        _verify(f"invoker: {name}" not in text)
        _verify(f"Skill: {name} |" not in text)
        _verify(f"(use {name})" not in text)
        _verify(f"skills/{name}/" not in text)
        _verify(f"/{name}`" not in text, f"{path} names the retired /{name} command")
