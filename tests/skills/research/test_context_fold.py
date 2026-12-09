"""Contract tests for the context-gather and context-hub-setup fold.

The two skills folded into `research` (ADR-131 Amendment 2026-12-08). Their
procedures live in `references/context-gather.md` and
`references/context-hub-setup.md`, with the gather's source strategy in
`references/context-retrieval.md`. `context-optimizer` stays its own skill: its
fold failed the RoutingEval. These tests pin what a later edit can break
without another gate noticing: the folded triggers in the `research`
description, the Context procedures table, the gate exemption, the moved files
in every rendered tree, the retired skill trees, and the kept optimizer.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
import yaml

from tests.require_support import require as _verify
from tests.skills.fold_contract_support import REPO_ROOT as _ROOT
from tests.skills.fold_contract_support import frontmatter_description, read_text

if TYPE_CHECKING:
    from pathlib import Path

# The fold brief (2026-12-08) caps the description at 200 chars and at 20 chars
# over main's 180.
_DESCRIPTION_CAP = 200
_MAIN_DESCRIPTION_CHARS = 180
_MAX_GROWTH = 20
_TEMPLATE = _ROOT / "templates" / "skills" / "research.SKILL.md.tmpl"
_RETIRED = ("context-gather", "context-hub-setup")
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
]
_MOVED_FILES = (
    "references/context-gather.md",
    "references/context-hub-setup.md",
    "references/context-retrieval.md",
)


def test_description_carries_the_folded_triggers() -> None:
    description = frontmatter_description(read_text(_TEMPLATE))
    for phrase in (
        "`research this topic`",
        "`gather context`",
        "`set up context hub`",
        "Context7",
    ):
        _verify(phrase in description, f"research description lost {phrase!r}: {description!r}")
    for name in _RETIRED:
        _verify(name not in description, f"research description names retired {name}")
    _verify(
        len(description) <= min(_DESCRIPTION_CAP, _MAIN_DESCRIPTION_CHARS + _MAX_GROWTH),
        f"description is {len(description)} chars, cap {_DESCRIPTION_CAP}",
    )


def test_context_procedures_table_routes_each_trigger_to_its_reference() -> None:
    body = read_text(_TEMPLATE)
    _verify("## Context procedures" in body, "Context procedures section missing")
    section = body.split("## Context procedures", 1)[1].split("\n## ", 1)[0]
    for trigger, reference in (
        ("`gather context before planning`", "references/context-gather.md"),
        ("`set up context hub`", "references/context-hub-setup.md"),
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


def test_context_optimizer_stays_a_separate_skill() -> None:
    template = _ROOT / "templates" / "skills" / "context-optimizer.SKILL.md.tmpl"
    description = frontmatter_description(read_text(template))
    _verify("gathering (use research)" in description, f"gathering pointer: {description!r}")
    for root in _RENDERED_ROOTS[:-1]:
        path = root / "context-optimizer" / "SKILL.md"
        _verify(path.is_file(), f"missing {path.relative_to(_ROOT)}")
    research = read_text(_TEMPLATE)
    _verify("references/context-optimizer.md" not in research, "research still routes optimizer")


def test_folded_references_carry_no_frontmatter() -> None:
    for name in _RETIRED:
        reference = read_text(
            _ROOT / "src" / "claude" / "skills" / "research" / "references" / f"{name}.md"
        )
        _verify(not reference.startswith("---"), f"{name}.md still carries skill frontmatter")
        _verify("{{" not in reference, f"{name}.md holds an unrendered template partial")


def _hermes_excluded_skills() -> list[str]:
    config = yaml.safe_load(read_text(_ROOT / "templates" / "platforms" / "hermes.yaml"))
    return sorted(config["artifacts"]["skills"]["excluded"])


def test_hermes_research_names_no_excluded_skill() -> None:
    # The Hermes pack checker matches skill paths, not bare names. A bare
    # `memory-search` in a research reference sent Hermes users to a skill that
    # ships in no pack (PR #8085 review).
    excluded = _hermes_excluded_skills()
    _verify("memory-search" in excluded, f"excluded list changed: {excluded!r}")
    research = _ROOT / "src" / "hermes" / "project-toolkit-delivery" / "skills" / "research"
    files = sorted(p for p in research.rglob("*.md") if p.is_file())
    _verify(len(files) > 1, f"no Hermes research files under {research.relative_to(_ROOT)}")
    for path in files:
        text = read_text(path)
        for name in excluded:
            _verify(
                f"`{name}`" not in text,
                f"{path.relative_to(_ROOT)} names Hermes-excluded skill `{name}`",
            )
