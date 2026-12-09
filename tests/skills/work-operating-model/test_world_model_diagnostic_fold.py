"""Contract tests for the world-model-diagnostic fold into work-operating-model.

The `world-model-diagnostic` skill folded into `work-operating-model`. The
diagnostic procedure now lives in `references/world-model-diagnostic.md`. These
tests pin what a later edit can break without another gate noticing: the moved
procedure, the body pointer, the description trigger, the resolver
intents the child owned, the retired skill trees, and the repointed callers.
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
_PARENT = _ROOT / "src" / "claude" / "skills" / "work-operating-model"
_PROCEDURE = _PARENT / "references" / "world-model-diagnostic.md"
_TEMPLATE = _ROOT / "templates" / "skills" / "work-operating-model.SKILL.md.tmpl"
_DESCRIPTION = (
    "Team operating-model interview, or the world model diagnostic (AI readiness). "
    'Use for "elicit operating model", "run the world model diagnostic". '
    "Not retrospectives (use retrospective)."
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
_CHILD_INTENTS = (
    "world model diagnostic",
    "world model paradigm",
    "agent assumptions failing",
    "world model failing",
    "automate judgment audit",
    "boundary layer audit",
    "audit our world model",
    "world model architecture fits",
    "audit where we automate judgment",
)
_CALLERS = (
    "docs/skills/README.md",
    "docs/skills/codebase-documenter.md",
    "docs/skills/work-operating-model.md",
    "templates/skills/autoplan.SKILL.md.tmpl",
    "src/claude/skills/technical-writing/references/codebase-documenter.md",
    "templates/platforms/hermes.yaml",
)


def test_the_retired_skill_leaves_no_tree_behind() -> None:
    _verify(not (_ROOT / "templates" / "skills" / "world-model-diagnostic.SKILL.md.tmpl").exists())
    _verify(not (_ROOT / "docs" / "skills" / "world-model-diagnostic.md").exists())
    _verify(not (_ROOT / "tests" / "skills" / "world-model-diagnostic").exists())
    _verify(not (_ROOT / "evals" / "skills" / "world-model-diagnostic").exists())


@pytest.mark.parametrize("root", _RETIRED_ROOTS, ids=lambda root: str(root.relative_to(_ROOT)))
def test_no_rendered_root_carries_the_retired_skill(root: Path) -> None:
    retired = root / "world-model-diagnostic"
    _verify(not os.path.lexists(retired), f"{retired} still exists, or is a dangling link")


@pytest.mark.parametrize("root", _RENDERED_ROOTS[1:], ids=lambda root: str(root.relative_to(_ROOT)))
def test_each_mirror_carries_the_moved_procedure(root: Path) -> None:
    moved = root / "work-operating-model" / "references" / "world-model-diagnostic.md"
    _verify(moved.is_file(), f"{moved} is missing")


def test_the_description_names_the_diagnostic_trigger() -> None:
    _verify(frontmatter_description(read_text(_TEMPLATE)) == _DESCRIPTION)


def test_the_body_points_at_the_procedure_in_full() -> None:
    body = read_text(_TEMPLATE)
    _verify("references/world-model-diagnostic.md" in body)
    _verify("in full" in body[body.index("**World model diagnostic.**") :][:200])


def test_the_parent_trigger_table_routes_to_the_diagnostic() -> None:
    parent_triggers = read_text(_TEMPLATE).split("## Triggers\n", 1)[1].split("\n## ", 1)[0]
    diagnostic_row = "| `run the world model diagnostic` | Follow the diagnostic reference |"
    _verify(diagnostic_row in parent_triggers)


@pytest.mark.parametrize("intent", _CHILD_INTENTS)
def test_the_parent_keeps_each_resolver_intent_the_child_owned(intent: str) -> None:
    _verify(f"      - {intent}\n" in read_text(_TEMPLATE), f"intent {intent!r} missing")


def test_the_parent_is_a_front_door_skill_for_autoplan() -> None:
    text = read_text(_TEMPLATE)
    _verify("role: front-door" in text)
    _verify("invoker: autoplan" in text)
    _verify("user-facing: true" in text)


def test_the_procedure_keeps_the_diagnostic_behavior() -> None:
    text = read_text(_PROCEDURE)
    for needle in (
        "## Triggers",
        "## Non-Negotiable Rules",
        "## Paradigm Mapping Contract",
        "## Five-Principle Evaluation",
        "### Phase 1: Orientation",
        "### Phase 2: Intake",
        "### Phase 3: Classification",
        "### Phase 4: Boundary Audit",
        "### Phase 5: Final Assessment",
        "## Persistence",
        "diagnostic-{company-slug}-intake",
        "diagnostic-{company-slug}-boundary",
        "diagnostic-{company-slug}-assessment",
        "## Paradigm Definitions",
        "## Common Pitfalls",
        "## Verification",
        "Do not give a numeric readiness score.",
        "### Memory write location",
    ):
        _verify(needle in text, f"{needle} missing from the moved procedure")


def test_the_procedure_names_no_retired_skill() -> None:
    _verify("skills/world-model-diagnostic/" not in read_text(_PROCEDURE))


@pytest.mark.parametrize("path", _CALLERS)
def test_callers_name_no_retired_skill(path: str) -> None:
    text = read_text(_ROOT / path)
    _verify(
        "world-model-diagnostic](" not in text.replace("references/world-model-diagnostic.md", "")
    )
    _verify("invoker: world-model-diagnostic" not in text)
    _verify("`world-model-diagnostic`" not in text)
