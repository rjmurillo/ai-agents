"""Contract tests for the five-skill fold into technical-writing.

`doc-accuracy`, `codebase-documenter`, `api-doc-authoring`, `prose-self-check`,
and `fix-markdown-fences` folded into `technical-writing` (ADR-131 Amendment
2026-12-08). Each procedure is a reference under `references/`, the scripts are
flat under `scripts/`, and the README scaffolds are under `assets/templates/`.
These tests pin what a later edit can break without another gate noticing: the
triggers in the description, the moved files in every rendered tree, the
retired trees, and the gate callers that run the moved scripts. A missing
script makes the pre-PR same-PR gate skip, not fail, so only this file sees it.
"""

from __future__ import annotations

import importlib
import re
import sys
from pathlib import Path
from typing import Any

import pytest
import yaml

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
_OWNER = "technical-writing"
_DESCRIPTION_CAP = 200
_TEMPLATE = _ROOT / "templates" / "skills" / f"{_OWNER}.SKILL.md.tmpl"
_RETIRED = (
    "doc-accuracy",
    "codebase-documenter",
    "api-doc-authoring",
    "prose-self-check",
    "fix-markdown-fences",
)
_RENDERED_ROOTS = [
    _ROOT / ".claude" / "skills",
    _ROOT / "src" / "claude" / "skills",
    _ROOT / "src" / "codex" / "skills",
    _ROOT / "src" / "copilot-cli" / "skills",
    _ROOT / "src" / "cursor" / "skills",
    _ROOT / "src" / "muse" / "skills",
    _ROOT / "src" / "hermes" / "project-toolkit-quality" / "skills",
]
_RETIRED_ROOTS = [
    *_RENDERED_ROOTS,
    _ROOT / ".agents" / "skills",
    _ROOT / "src" / "hermes" / "project-toolkit-delivery" / "skills",
]
# The doc-accuracy scanner ships with `test`, beside its Gate 5 caller, so
# the Hermes pack layout stays as on main (ADR-115 Decision 6).
_SCANNER_OWNER = "test"
_SCANNER_FILES = (
    "doc_accuracy.py",
    "same_pr.py",
    "pr_snapshot.py",
    "csharp_holes.py",
    "csharp_literals.py",
)
_CROSS_PACK_PATH = re.compile(r"(?:(?<![\w-])skills/|(?<![\w.-])(?:\.\./)+)test/")
_MOVED_FILES = (
    *(f"references/{name}.md" for name in _RETIRED),
    "references/diff-scoping.md",
    "references/example-verification.md",
    "references/use-case-flow.md",
    "references/worked-example.md",
    "references/documentation_guidelines.md",
    "references/visual_aids_guide.md",
    "assets/templates/README.template.md",
    "assets/templates/API.template.md",
    "scripts/api_examples.py",
    "scripts/doc_examples.py",
    "scripts/prose_lint.py",
    "scripts/docs_style.py",
    "scripts/burstiness.py",
    "scripts/fix_fences.py",
    "scripts/fence_write_guard.py",
)


def test_description_carries_the_folded_triggers() -> None:
    description = frontmatter_description(read_text(_TEMPLATE))
    for phrase in (
        '"document this API"',
        "stale-doc checks against code",
        "README scaffolds",
        "AI-prose self-check",
        "broken markdown fences",
    ):
        _verify(phrase in description, f"description lost {phrase!r}: {description!r}")
    for name in _RETIRED:
        _verify(name not in description, f"description still names retired {name}")
    _verify(
        len(description) <= _DESCRIPTION_CAP,
        f"description is {len(description)} chars, cap {_DESCRIPTION_CAP}",
    )


@pytest.mark.parametrize("root", _RENDERED_ROOTS, ids=lambda p: str(p.relative_to(_ROOT)))
@pytest.mark.parametrize("relative", _MOVED_FILES)
def test_moved_files_ship_in_every_tree(root: Path, relative: str) -> None:
    path = root / _OWNER / relative
    _verify(path.is_file(), f"missing {path.relative_to(_ROOT)}")


@pytest.mark.parametrize("root", _RETIRED_ROOTS, ids=lambda p: str(p.relative_to(_ROOT)))
@pytest.mark.parametrize("name", _RETIRED)
def test_retired_skill_tree_is_absent(root: Path, name: str) -> None:
    path = root / name
    _verify(not path.exists() and not path.is_symlink(), f"{path.relative_to(_ROOT)} still exists")


@pytest.mark.parametrize("name", _RETIRED)
def test_retired_template_and_page_are_absent(name: str) -> None:
    for path in (
        _ROOT / "templates" / "skills" / f"{name}.SKILL.md.tmpl",
        _ROOT / "docs" / "skills" / f"{name}.md",
    ):
        _verify(not path.exists(), f"{path.relative_to(_ROOT)} still exists")


@pytest.mark.parametrize("name", _RETIRED)
def test_body_routes_each_folded_procedure(name: str) -> None:
    body = read_text(_TEMPLATE)
    _verify(
        f"(references/{name}.md)" in body,
        f"Scripts and Folded Procedures table has no row for {name}",
    )


@pytest.mark.parametrize("name", _RETIRED)
def test_folded_reference_names_its_owner(name: str) -> None:
    text = read_text(_ROOT / "src" / "claude" / "skills" / _OWNER / "references" / f"{name}.md")
    _verify(not text.startswith("---"), f"references/{name}.md kept skill frontmatter")
    _verify(
        "folded into `technical-writing` on 2026-12-08" in text,
        f"references/{name}.md lost its fold notice",
    )
    _verify(
        re.search(rf"skills/{re.escape(name)}/scripts/", text) is None,
        f"references/{name}.md still runs a retired script path",
    )


def test_pre_pr_same_pr_gate_points_at_the_scanner_in_test() -> None:
    sys.path.insert(0, str(_ROOT / "scripts" / "validation"))
    try:
        checks_spec = importlib.import_module("checks_spec")
    finally:
        sys.path.pop(0)
    relative = vars(checks_spec)["_SAME_PR_SCRIPT"]
    script = _ROOT / relative
    _verify(
        relative.parts[:4] == ("src", "claude", "skills", _SCANNER_OWNER),
        f"same-PR gate path is {relative}",
    )
    _verify(script.is_file(), f"same-PR gate script missing: {script.relative_to(_ROOT)}")


def test_build_gate_requires_the_owner_skill() -> None:
    gate = read_text(_ROOT / "scripts" / "validation" / "check_build_gates.py")
    _verify(
        re.search(r"skill\\s\*=\\s\*\[\"'\]technical-writing\[\"'\]", gate) is not None,
        "check_build_gates.py no longer requires Skill(skill='technical-writing')",
    )
    for name in _RETIRED:
        _verify(
            re.search(rf"skill\\s\*=\\s\*\[\"'\]{re.escape(name)}\[\"'\]", gate) is None,
            f"check_build_gates.py still requires Skill(skill='{name}')",
        )


# Hermes ships `test` in the delivery pack and `technical-writing` in quality.
_SCANNER_ROOTS = [
    *_RENDERED_ROOTS[:-1],
    _ROOT / "src" / "hermes" / "project-toolkit-delivery" / "skills",
]


@pytest.mark.parametrize("root", _SCANNER_ROOTS, ids=lambda p: str(p.relative_to(_ROOT)))
@pytest.mark.parametrize("name", _SCANNER_FILES)
def test_scanner_ships_with_test(root: Path, name: str) -> None:
    _verify((root / _SCANNER_OWNER / "scripts" / name).is_file(), f"{name} missing from test")


@pytest.mark.parametrize("root", _RENDERED_ROOTS, ids=lambda p: str(p.relative_to(_ROOT)))
@pytest.mark.parametrize("name", _SCANNER_FILES)
def test_scanner_does_not_ship_with_technical_writing(root: Path, name: str) -> None:
    _verify(
        not (root / _OWNER / "scripts" / name).exists(),
        f"{name} still ships in technical-writing",
    )


def test_technical_writing_names_no_test_file_by_path() -> None:
    owner = _ROOT / "src" / "claude" / "skills" / _OWNER
    hits = [
        f"{path.relative_to(owner)}:{number}"
        for path in sorted(owner.rglob("*"))
        if path.is_file() and path.suffix in {".md", ".py"}
        for number, line in enumerate(read_text(path).splitlines(), 1)
        if _CROSS_PACK_PATH.search(line)
    ]
    _verify(not hits, f"technical-writing names a test file by path: {hits}")


def _find_packs(node: _Value) -> dict[str, _Value]:
    if isinstance(node, dict):
        if "packs" in node and isinstance(node["packs"], dict):
            return node["packs"]
        for value in node.values():
            found = _find_packs(value)
            if found:
                return found
    return {}


def test_hermes_pack_membership_keeps_technical_writing_in_quality() -> None:
    config = yaml.safe_load(read_text(_ROOT / "templates" / "platforms" / "hermes.yaml"))
    packs = _find_packs(config)
    member = {name: set(pack.get("skills", [])) for name, pack in packs.items()}
    _verify(_OWNER in member.get("quality", set()), "technical-writing left the quality pack")
    _verify(_SCANNER_OWNER in member.get("delivery", set()), "test left the delivery pack")
