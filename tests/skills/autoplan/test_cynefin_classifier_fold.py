"""Contract tests for the cynefin-classifier fold into autoplan.

The `cynefin-classifier` skill folded into `autoplan`. The classification
procedure now lives in `references/cynefin-classifier.md`, with its three
references and the `classify.py` validator beside it. These tests pin what a
later edit can break without another gate noticing: the moved files, the body
pointer, the byte-identical description, the retired skill trees, and the
repointed callers.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from tests.require_support import require
from tests.skills.fold_contract_support import frontmatter_description, read_text

_ROOT = Path(__file__).resolve().parents[3]
_PARENT = _ROOT / "src" / "claude" / "skills" / "autoplan"
_REFERENCES = _PARENT / "references"
_PROCEDURE = _REFERENCES / "cynefin-classifier.md"
_MOVED_REFERENCES = ("cynefin-deep-dive.md", "domain-transitions.md", "software-applications.md")
_SCRIPT = _PARENT / "scripts" / "classify.py"
_TEMPLATE = _ROOT / "templates" / "skills" / "autoplan.SKILL.md.tmpl"

_DESCRIPTION = (
    "Route any request to the right skill, command, or agent chain. Use for `/autoplan`, "
    "`do it`, `handle it`, or a request that names no skill. "
    "Do NOT use when the user names a skill."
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
    "templates/skills/buy-vs-build-framework.SKILL.md.tmpl",
    "templates/skills/requirements-interview.SKILL.md.tmpl",
    "templates/skills/spec.SKILL.md.tmpl",
    "src/claude/skills/spec/references/spec-prior-art-schema.md",
    "docs/skills/buy-vs-build-framework.md",
    "docs/skills/requirements-interview.md",
    "docs/skills/spec.md",
)


def test_the_retired_skill_leaves_no_tree_behind() -> None:
    require(not (_ROOT / "templates" / "skills" / "cynefin-classifier.SKILL.md.tmpl").exists())
    require(not (_ROOT / "docs" / "skills" / "cynefin-classifier.md").exists())
    require(not (_ROOT / "tests" / "skills" / "cynefin-classifier").exists())


@pytest.mark.parametrize("root", _RETIRED_ROOTS, ids=lambda root: str(root.relative_to(_ROOT)))
def test_no_rendered_root_carries_the_retired_skill(root: Path) -> None:
    retired = root / "cynefin-classifier"
    require(not os.path.lexists(retired), f"{retired} still exists, or is a dangling link")


@pytest.mark.parametrize("name", ["cynefin-classifier.md", *_MOVED_REFERENCES])
def test_the_moved_files_exist_under_the_parent(name: str) -> None:
    require((_REFERENCES / name).is_file(), f"{_REFERENCES / name} is missing")


def test_the_classifier_script_moved_under_the_parent() -> None:
    require(_SCRIPT.is_file(), f"{_SCRIPT} is missing")


@pytest.mark.parametrize("root", _RENDERED_ROOTS[2:], ids=lambda root: str(root.relative_to(_ROOT)))
def test_each_mirror_carries_the_moved_files(root: Path) -> None:
    for name in ("cynefin-classifier.md", *_MOVED_REFERENCES):
        require((root / "autoplan" / "references" / name).is_file(), f"{name} missing in {root}")
    require((root / "autoplan" / "scripts" / _SCRIPT.name).is_file(), f"classify.py in {root}")


def test_the_description_is_byte_identical_to_the_budget_batch_text() -> None:
    require(frontmatter_description(read_text(_TEMPLATE)) == _DESCRIPTION)


def test_the_body_points_at_the_procedure_in_full() -> None:
    body = read_text(_TEMPLATE)
    require("references/cynefin-classifier.md" in body)
    require("in full" in body[body.index("**Cynefin.**") :][:200])
    require("adapts the Phase 2b launcher for `classify.py`" in body)


def test_the_procedure_names_the_launcher_and_no_retired_tree() -> None:
    text = read_text(_PROCEDURE)
    require("lib/ptk_run.py" not in text, "the plugin-root token is never expanded here")
    require("Phase 2b launcher" in text)
    require("skills/autoplan/scripts/classify.py" in text)
    for path in (_PROCEDURE, *(_REFERENCES / name for name in _MOVED_REFERENCES)):
        require("skills/cynefin-classifier/" not in read_text(path), f"{path} names the old tree")


def test_the_procedure_keeps_the_classification_behavior() -> None:
    text = read_text(_PROCEDURE)
    for needle in (
        "## Triggers",
        "## Process",
        "## Output Format",
        "## Domain-Specific Guidance",
        "## Compound Problems",
        "## Escalation Criteria",
        "## Examples",
        "## Anti-Patterns",
        "Complicated-izing Complexity",
        "exit 2 = valid Confusion domain classification",
    ):
        require(needle in text, f"{needle} missing from the moved procedure")


def test_the_procedure_links_resolve() -> None:
    require((_REFERENCES.parent.parent / "decision-critic" / "SKILL.md").is_file())
    text = read_text(_PROCEDURE)
    for name in _MOVED_REFERENCES:
        require(f"]({name})" in text, f"{name} link missing")
        require((_REFERENCES / name).is_file())


@pytest.mark.parametrize("path", _CALLERS)
def test_callers_name_no_retired_skill(path: str) -> None:
    text = read_text(_ROOT / path)
    require("cynefin-classifier](" not in text.replace("references/cynefin-classifier.md", ""))
    require('Skill(skill="cynefin-classifier")' not in text)
    require("../cynefin-classifier/" not in text)
