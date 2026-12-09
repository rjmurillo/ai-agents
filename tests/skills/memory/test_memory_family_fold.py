"""Contract tests for the memory family fold into memory.

The `memory-gate`, `memory-search`, `memory-maintenance`, and
`memory-reflexion` skills folded into `memory` (ADR-131 Amendment
2026-12-08, row `memory-gate`, admitted 2026-12-09). Each procedure lives in
`references/<operation>.md`, and their own references moved beside it. These
tests pin what a later edit can break without another gate noticing: the
triggers in the `memory` description, the operation table in the body, the
moved files in every rendered tree, the operation concepts each reference
carries, the retired skill trees, and the always-on rule that routes the
memory-first gate.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

import pytest

from tests.require_support import require as _verify
from tests.skills.fold_contract_support import (
    DESCRIPTION_CAP as _DESCRIPTION_CAP,
)
from tests.skills.fold_contract_support import (
    RENDERED_SKILL_ROOTS,
    frontmatter_description,
    read_text,
)
from tests.skills.fold_contract_support import (
    REPO_ROOT as _ROOT,
)

if TYPE_CHECKING:
    from pathlib import Path

_TEMPLATE = _ROOT / "templates" / "skills" / "memory.SKILL.md.tmpl"
_REFERENCES = _ROOT / "src" / "claude" / "skills" / "memory" / "references"
_RETIRED = ("memory-gate", "memory-search", "memory-maintenance", "memory-reflexion")
_RENDERED_ROOTS = list(RENDERED_SKILL_ROOTS)
_RETIRED_ROOTS = [*_RENDERED_ROOTS, _ROOT / ".agents" / "skills"]
# Operation reference, then the script it must run, then concepts it must carry.
_OPERATIONS = {
    "search": ("search_memory.py", ("progressive disclosure", "serena", "episode", "token")),
    "gate": ("search_memory.py", ("blocking", "chesterton", "investigation")),
    "reflexion": ("extract_session_episode.py", ("episode", "session", "completed")),
    "maintenance": ("test_memory_health.py", ("health", "token", "benchmark")),
}
_MOVED_FILES = (
    "references/agent-integration.md",
    "references/contradiction-log.md",
    "references/api-reference.md",
    "references/memory-router.md",
    "references/quick-start.md",
    "references/skill-reference.md",
    "references/where-to-search.md",
    "references/benchmarking.md",
    "references/troubleshooting.md",
    "references/reflexion-memory.md",
    *(f"references/{op}.md" for op in _OPERATIONS),
)


def test_description_carries_the_folded_triggers() -> None:
    description = frontmatter_description(read_text(_TEMPLATE))
    _verify(len(description) <= _DESCRIPTION_CAP, f"description over cap: {len(description)}")
    for phrase in (
        "`search memory`",
        "`remember this`",
        "BLOCKING memory-first gate",
        "episodes",
        "health",
    ):
        _verify(phrase in description, f"memory description lost {phrase!r}: {description!r}")
    for name in _RETIRED:
        _verify(name not in description, f"memory description still names {name}")


@pytest.mark.parametrize("operation", sorted(_OPERATIONS))
def test_body_routes_each_operation_to_its_reference(operation: str) -> None:
    body = read_text(_TEMPLATE)
    link = f"[{operation}.md](references/{operation}.md)"
    _verify(link in body, f"Operations table lost {link}")
    _verify(
        f"references/{operation}.md" in body.split("## Decision Tree", 1)[1],
        f"Decision Tree lost {operation}",
    )


def test_gate_stays_blocking_in_the_decision_tree() -> None:
    tree = read_text(_TEMPLATE).split("## Decision Tree", 1)[1]
    _verify(
        "references/gate.md (BLOCKING)" in tree, "Decision Tree no longer marks the gate BLOCKING"
    )


@pytest.mark.parametrize("operation", sorted(_OPERATIONS))
def test_reference_runs_its_script_and_carries_its_concepts(operation: str) -> None:
    script, concepts = _OPERATIONS[operation]
    text = read_text(_REFERENCES / f"{operation}.md")
    _verify(f"skills/memory/scripts/{script}" in text, f"{operation}.md lost {script}")
    lowered = text.lower()
    for concept in concepts:
        _verify(concept in lowered, f"{operation}.md lost the concept {concept!r}")
    _verify("{{" not in text, f"{operation}.md carries a template partial")


@pytest.mark.parametrize("root", _RENDERED_ROOTS, ids=lambda p: str(p.relative_to(_ROOT)))
@pytest.mark.parametrize("relative", _MOVED_FILES)
def test_moved_files_ship_in_every_tree(root: Path, relative: str) -> None:
    path = root / "memory" / relative
    _verify(path.is_file(), f"missing {path.relative_to(_ROOT)}")


@pytest.mark.parametrize("root", _RETIRED_ROOTS, ids=lambda p: str(p.relative_to(_ROOT)))
@pytest.mark.parametrize("name", _RETIRED)
def test_retired_skill_tree_is_absent(root: Path, name: str) -> None:
    path = root / name
    _verify(not path.exists() and not path.is_symlink(), f"{path.relative_to(_ROOT)} still exists")


@pytest.mark.parametrize("name", _RETIRED)
def test_template_is_absent(name: str) -> None:
    path = _ROOT / "templates" / "skills" / f"{name}.SKILL.md.tmpl"
    _verify(not path.exists(), f"{path.relative_to(_ROOT)} still exists")


@pytest.mark.parametrize("name", _RETIRED)
def test_moved_references_do_not_link_a_retired_tree(name: str) -> None:
    for path in sorted(_REFERENCES.glob("*.md")):
        _verify(f"{name}/" not in read_text(path), f"{path.name} still links {name}/")


@pytest.mark.parametrize(
    "rule",
    [_ROOT / "templates" / "rules" / "core.md", _ROOT / "AGENTS.md"],
    ids=lambda p: str(p.relative_to(_ROOT)),
)
def test_always_on_routing_names_memory_operations(rule: Path) -> None:
    text = read_text(rule)
    for name in _RETIRED:
        _verify(
            re.search(rf"(?<![\w-]){name}(?![\w-])", text) is None,
            f"{rule.name} still names {name}",
        )
    _verify("`memory` (gate)" in text, f"{rule.name} lost the gate operation route")
