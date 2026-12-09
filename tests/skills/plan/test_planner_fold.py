"""Contract tests for the planner, requirements-interview, and execution-plans fold into plan.

The three skills folded into `plan` (ADR-131 Amendment 2026-12-08). Their
procedures live in `references/planner.md`, `references/requirements-interview.md`,
and `references/execution-plans.md`, their documents in `references/planner/` and
`references/interview/`, and their scripts in `scripts/planner/` and
`scripts/interview/`. These tests pin what a later edit can break without another
gate noticing: the folded triggers in the `plan` description, the moved files in
every rendered tree, the body pointers, the script paths that resolve at runtime,
and the retired skill trees.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from tests.require_support import require as _verify
from tests.skills.fold_contract_support import frontmatter_description, read_text
from tests.skills.planner_guidance import planner as _planner_module

_ROOT = Path(__file__).resolve().parents[3]
_DESCRIPTION_CAP = 200
_TEMPLATE = _ROOT / "templates" / "skills" / "plan.SKILL.md.tmpl"
_SKILL = _ROOT / "src" / "claude" / "skills" / "plan"
_RETIRED = ("planner", "requirements-interview", "execution-plans")
_RENDERED_ROOTS = [
    _ROOT / ".claude" / "skills",
    _ROOT / "src" / "claude" / "skills",
    _ROOT / "src" / "codex" / "skills",
    _ROOT / "src" / "copilot-cli" / "skills",
    _ROOT / "src" / "cursor" / "skills",
    _ROOT / "src" / "muse" / "skills",
    _ROOT / "src" / "hermes" / "project-toolkit-delivery" / "skills",
]
_HERMES_ROOT = _RENDERED_ROOTS[-1]
# templates/platforms/hermes.yaml excludedFiles keeps the planner scripts out of
# Hermes, as the planner skill never shipped there.
_HERMES_EXCLUDED = frozenset({"scripts/planner/planner.py", "scripts/planner/executor.py"})
_RETIRED_ROOTS = [
    *_RENDERED_ROOTS,
    _ROOT / ".agents" / "skills",
    _ROOT / "src" / "hermes" / "project-toolkit-knowledge" / "skills",
]
_MOVED_FILES = (
    "references/planner.md",
    "references/requirements-interview.md",
    "references/execution-plans.md",
    "references/planner/plan-format.md",
    "references/planner/default-conventions.md",
    "references/planner/diff-format.md",
    "references/planner/temporal-contamination.md",
    "references/interview/ambiguity-audit.md",
    "references/interview/mental-models-circle-of-competence.md",
    "scripts/planner/planner.py",
    "scripts/planner/executor.py",
    "scripts/interview/spec_audit.py",
    "scripts/interview/audit_check.py",
    "scripts/interview/audit_source.py",
    "scripts/interview/audit_verify.py",
)


def test_description_carries_the_folded_triggers() -> None:
    description = frontmatter_description(read_text(_TEMPLATE))
    for phrase in (
        "`plan how to build this`",
        "plan files",
        '"interview me on this"',
        "audit spec ambiguity",
        "execution plans",
    ):
        _verify(phrase in description, f"plan description lost {phrase!r}: {description!r}")
    for name in _RETIRED:
        _verify(name not in description, f"plan description still names {name}")
    _verify(
        len(description) <= _DESCRIPTION_CAP,
        f"description is {len(description)} chars, cap {_DESCRIPTION_CAP}",
    )


@pytest.mark.parametrize("root", _RENDERED_ROOTS, ids=lambda p: str(p.relative_to(_ROOT)))
@pytest.mark.parametrize("relative", _MOVED_FILES)
def test_moved_files_ship_in_every_tree(root: Path, relative: str) -> None:
    path = root / "plan" / relative
    if root == _HERMES_ROOT and relative in _HERMES_EXCLUDED:
        _verify(not path.exists(), f"{path.relative_to(_ROOT)} ships to Hermes")
        return
    _verify(path.is_file(), f"missing {path.relative_to(_ROOT)}")


@pytest.mark.parametrize("root", _RETIRED_ROOTS, ids=lambda p: str(p.relative_to(_ROOT)))
@pytest.mark.parametrize("name", _RETIRED)
def test_retired_skill_tree_is_absent(root: Path, name: str) -> None:
    path = root / name
    _verify(not os.path.lexists(path), f"{path.relative_to(_ROOT)} still exists")


@pytest.mark.parametrize("name", _RETIRED)
def test_template_and_page_are_absent(name: str) -> None:
    for path in (
        _ROOT / "templates" / "skills" / f"{name}.SKILL.md.tmpl",
        _ROOT / "docs" / "skills" / f"{name}.md",
    ):
        _verify(not path.exists(), f"{path.relative_to(_ROOT)} still exists")


def test_modes_table_points_at_each_reference() -> None:
    body = read_text(_TEMPLATE)
    for name in _RETIRED:
        link = f"[{name}.md](references/{name}.md)"
        _verify(link in body, f"Modes table has no link {link}")
    _verify('Skill(skill="execution-plans")' not in body, "Step 5 still calls the retired skill")


def test_spec_step_two_runs_the_plan_interview() -> None:
    schema = read_text(
        _ROOT / "src" / "claude" / "skills" / "spec" / "references" / "spec-prior-art-schema.md"
    )
    _verify('Skill(skill="plan")' in schema, "spec Step 2 does not invoke plan")
    _verify(
        'Skill(skill="requirements-interview")' not in schema,
        "spec still invokes the retired skill",
    )


def test_interview_reference_runs_the_moved_script_path() -> None:
    reference = read_text(_SKILL / "references" / "requirements-interview.md")
    _verify("skills/plan/scripts/interview/spec_audit.py" in reference, "script path not repointed")
    _verify("skills/requirements-interview/" not in reference, "reference runs the retired path")


def test_planner_script_reads_the_moved_plan_format() -> None:
    plan_format = _planner_module.get_plan_format()
    _verify(plan_format.strip() != "", "planner.py read plan-format.md back empty")
    expected = read_text(_SKILL / "references" / "planner" / "plan-format.md")
    _verify(plan_format.strip() == expected.strip(), "planner.py read a different plan-format.md")


def test_plan_format_carries_no_imperative_agent_config_edit() -> None:
    # The pinned Hermes plugin_guard rates an imperative verb aimed at CLAUDE.md
    # as a critical agent_config_mod finding inside a pack, which blocks the
    # delivery pack install (ADR-115 Decision 6). The line states the requirement
    # declaratively instead.
    text = read_text(_SKILL / "references" / "planner" / "plan-format.md")
    _verify("Update CLAUDE.md" not in text, "plan-format.md tells the agent to update CLAUDE.md")
