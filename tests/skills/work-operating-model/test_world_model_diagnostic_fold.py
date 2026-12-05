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

import pytest

from tests.require_support import require
from tests.skills.fold_contract_support import frontmatter_description, read_text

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
    "templates/skills/codebase-documenter.SKILL.md.tmpl",
    "templates/platforms/hermes.yaml",
)


def test_the_retired_skill_leaves_no_tree_behind() -> None:
    require(not (_ROOT / "templates" / "skills" / "world-model-diagnostic.SKILL.md.tmpl").exists())
    require(not (_ROOT / "docs" / "skills" / "world-model-diagnostic.md").exists())
    require(not (_ROOT / "tests" / "skills" / "world-model-diagnostic").exists())
    require(not (_ROOT / "evals" / "skills" / "world-model-diagnostic").exists())


@pytest.mark.parametrize("root", _RETIRED_ROOTS, ids=lambda root: str(root.relative_to(_ROOT)))
def test_no_rendered_root_carries_the_retired_skill(root: Path) -> None:
    retired = root / "world-model-diagnostic"
    require(not os.path.lexists(retired), f"{retired} still exists, or is a dangling link")


@pytest.mark.parametrize("root", _RENDERED_ROOTS[1:], ids=lambda root: str(root.relative_to(_ROOT)))
def test_each_mirror_carries_the_moved_procedure(root: Path) -> None:
    moved = root / "work-operating-model" / "references" / "world-model-diagnostic.md"
    require(moved.is_file(), f"{moved} is missing")


def test_the_description_names_the_diagnostic_trigger() -> None:
    require(frontmatter_description(read_text(_TEMPLATE)) == _DESCRIPTION)


def test_the_body_points_at_the_procedure_in_full() -> None:
    body = read_text(_TEMPLATE)
    require("references/world-model-diagnostic.md" in body)
    require("in full" in body[body.index("**World model diagnostic.**") :][:200])


def test_the_parent_trigger_table_routes_to_the_diagnostic() -> None:
    parent_triggers = read_text(_TEMPLATE).split("## Triggers\n", 1)[1].split("\n## ", 1)[0]
    diagnostic_row = "| `run the world model diagnostic` | Follow the diagnostic reference |"
    require(diagnostic_row in parent_triggers)


@pytest.mark.parametrize("intent", _CHILD_INTENTS)
def test_the_parent_keeps_each_resolver_intent_the_child_owned(intent: str) -> None:
    require(f"      - {intent}\n" in read_text(_TEMPLATE), f"intent {intent!r} missing")


def test_the_parent_is_a_front_door_skill_for_autoplan() -> None:
    text = read_text(_TEMPLATE)
    require("role: front-door" in text)
    require("invoker: autoplan" in text)
    require("user-facing: true" in text)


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
        require(needle in text, f"{needle} missing from the moved procedure")


def test_the_procedure_names_no_retired_skill() -> None:
    require("skills/world-model-diagnostic/" not in read_text(_PROCEDURE))


@pytest.mark.parametrize("path", _CALLERS)
def test_callers_name_no_retired_skill(path: str) -> None:
    text = read_text(_ROOT / path)
    require(
        "world-model-diagnostic](" not in text.replace("references/world-model-diagnostic.md", "")
    )
    require("invoker: world-model-diagnostic" not in text)
    require("`world-model-diagnostic`" not in text)
