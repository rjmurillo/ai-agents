"""Contract tests for the context-gather, context-optimizer, and context-hub-setup fold.

The three skills folded into `research` (ADR-131 Amendment 2026-12-08). Their
procedures live in `references/context-gather.md`,
`references/context-optimizer.md`, and `references/context-hub-setup.md`, the
optimizer references beside them, and the optimizer scripts in `scripts/`.
These tests pin what a later edit can break without another gate noticing:
the folded triggers in the `research` description, the Context procedures
table, the gate exemption, the moved files in every rendered tree, the
repointed script paths, and the retired skill trees.
"""

from __future__ import annotations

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
_DESCRIPTION_CAP = 200
# The description grew from 180 chars by at most 20 (fold brief, 2026-12-08).
_DESCRIPTION_MAX = 200
_TEMPLATE = _ROOT / "templates" / "skills" / "research.SKILL.md.tmpl"
_RETIRED = ("context-gather", "context-optimizer", "context-hub-setup")
_RENDERED_ROOTS = [
    _ROOT / ".claude" / "skills",
    _ROOT / "src" / "claude" / "skills",
    _ROOT / "src" / "codex" / "skills",
    _ROOT / "src" / "copilot-cli" / "skills",
    _ROOT / "src" / "cursor" / "skills",
    _ROOT / "src" / "muse" / "skills",
    _ROOT / "src" / "hermes" / "project-toolkit-delivery" / "skills",
]
_RETIRED_ROOTS = [
    *_RENDERED_ROOTS,
    _ROOT / ".agents" / "skills",
    _ROOT / "src" / "hermes" / "project-toolkit-knowledge" / "skills",
    _ROOT / "src" / "hermes" / "project-toolkit-authoring" / "skills",
]
_MOVED_FILES = (
    "references/context-gather.md",
    "references/context-optimizer.md",
    "references/context-hub-setup.md",
    "references/context-retrieval.md",
    "references/model-context-doctrine.md",
    "references/rule-audit-procedure.md",
    "scripts/analyze_skill_placement.py",
    "scripts/compress_markdown_content.py",
    "scripts/distill_artifact.py",
    "scripts/extract_and_index.py",
    "scripts/path_validation.py",
    "scripts/test_skill_passive_compliance.py",
)


def test_description_carries_the_folded_triggers() -> None:
    description = frontmatter_description(read_text(_TEMPLATE))
    for phrase in (
        "`research this topic`",
        "`gather context`",
        "`set up context hub`",
        "Context7",
        "skill placement",
        "compress markdown",
    ):
        _verify(phrase in description, f"research description lost {phrase!r}: {description!r}")
    for name in _RETIRED:
        _verify(name not in description, f"research description names retired {name}")
    _verify(
        len(description) <= min(_DESCRIPTION_CAP, _DESCRIPTION_MAX),
        f"description is {len(description)} chars, cap {_DESCRIPTION_CAP}",
    )


def test_context_procedures_table_routes_each_trigger_to_its_reference() -> None:
    body = read_text(_TEMPLATE)
    _verify("## Context procedures" in body, "Context procedures section missing")
    section = body.split("## Context procedures", 1)[1].split("\n## ", 1)[0]
    for trigger, reference in (
        ("`gather context before planning`", "references/context-gather.md"),
        ("`set up context hub`", "references/context-hub-setup.md"),
        ("`analyze skill placement`", "references/context-optimizer.md"),
        ("`audit always-on rules`", "references/context-optimizer.md"),
    ):
        row = next((line for line in section.splitlines() if trigger in line), "")
        _verify(reference in row, f"{trigger} row does not point at {reference}: {row!r}")


def test_context_procedures_are_exempt_from_the_research_gates() -> None:
    section = read_text(_TEMPLATE).split("## Context procedures", 1)[1].split("\n## ", 1)[0]
    for gate in ("front", "claim gate", "five phases", "quality gates"):
        _verify(gate in section, f"Context procedures section does not exempt {gate!r}")
    _verify("bind only the external research workflow" in section, "exemption sentence missing")


def test_phase_one_runs_the_context_gather() -> None:
    body = read_text(_TEMPLATE)
    phase = body.split("1. **Research.**", 1)[1].split("2. **Analysis.**", 1)[0]
    _verify("references/context-gather.md" in phase, "Phase 1 does not run the context gather")


@pytest.mark.parametrize("root", _RENDERED_ROOTS, ids=lambda p: str(p.relative_to(_ROOT)))
@pytest.mark.parametrize("relative", _MOVED_FILES)
def test_moved_files_ship_in_every_tree(root: Path, relative: str) -> None:
    path = root / "research" / relative
    _verify(path.is_file(), f"missing {path.relative_to(_ROOT)}")


@pytest.mark.parametrize("root", _RETIRED_ROOTS, ids=lambda p: str(p.relative_to(_ROOT)))
@pytest.mark.parametrize("name", _RETIRED)
def test_retired_skill_tree_is_absent(root: Path, name: str) -> None:
    path = root / name
    _verify(not path.exists() and not path.is_symlink(), f"{path.relative_to(_ROOT)} still exists")


@pytest.mark.parametrize("name", _RETIRED)
def test_template_and_docs_page_are_absent(name: str) -> None:
    for path in (
        _ROOT / "templates" / "skills" / f"{name}.SKILL.md.tmpl",
        _ROOT / "docs" / "skills" / f"{name}.md",
    ):
        _verify(not path.exists(), f"{path.relative_to(_ROOT)} still exists")


def test_optimizer_reference_runs_the_moved_script_path() -> None:
    reference = read_text(
        _ROOT / "src" / "claude" / "skills" / "research" / "references" / "context-optimizer.md"
    )
    _verify("skills/research/scripts/" in reference, "script path not repointed")
    _verify("skills/context-optimizer/" not in reference, "reference runs the retired path")


def test_folded_references_carry_no_frontmatter() -> None:
    for name in _RETIRED:
        reference = read_text(
            _ROOT / "src" / "claude" / "skills" / "research" / "references" / f"{name}.md"
        )
        _verify(not reference.startswith("---"), f"{name}.md still carries skill frontmatter")
        _verify("{{" not in reference, f"{name}.md holds an unrendered template partial")
