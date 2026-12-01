"""Contract tests for the spec-generator fold into spec.

The `spec-generator` skill folded into `spec`. The generation procedure now
lives in `references/spec-generator.md`, with its schema, gate, and prior-art
references and the frontmatter validator beside it. These tests pin what a
later edit can break without another gate noticing: the moved files, the Step 6
route in the parent, the description and trigger caps, the retained tool grant,
the untrusted-content include, and the retired skill trees.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

import pytest

from tests.require_support import require
from tests.skills.fold_contract_support import frontmatter_description, read_text

_ROOT = Path(__file__).resolve().parents[3]
_PARENT = _ROOT / "src" / "claude" / "skills" / "spec"
_REFERENCES = _PARENT / "references"
_PROCEDURE = _REFERENCES / "spec-generator.md"
_MOVED_REFERENCES = ("spec-schemas.md", "spec-step0-gates.md", "spec-prior-art-schema.md")
_VALIDATOR = _PARENT / "scripts" / "validate_spec_frontmatter.py"
_TEMPLATE = _ROOT / "templates" / "skills" / "spec.SKILL.md.tmpl"

_DESCRIPTION_CAP = 200
_OLD_PARENT_DESCRIPTION_LENGTH = 197
_TRIGGER_CAP = 5
_OLD_ALLOWED_TOOLS = "Task, Skill, Read, Write, Glob, Grep"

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


def _step_6(template: str) -> str:
    start = template.index("### Step 6: Generate the REQ, DESIGN, and TASK files")
    return template[start : template.index("\n## ", start + 5)]


def test_the_retired_skill_leaves_no_tree_behind() -> None:
    require(not (_ROOT / "templates" / "skills" / "spec-generator.SKILL.md.tmpl").exists())
    require(not (_ROOT / "docs" / "skills" / "spec-generator.md").exists())
    require(not (_ROOT / "tests" / "skills" / "spec-generator").exists())


@pytest.mark.parametrize("root", _RETIRED_ROOTS, ids=lambda root: str(root.relative_to(_ROOT)))
def test_no_rendered_root_carries_the_retired_skill(root: Path) -> None:
    retired = root / "spec-generator"
    require(not os.path.lexists(retired), f"{retired} still exists, or is a dangling link")


@pytest.mark.parametrize("name", ["spec-generator.md", *_MOVED_REFERENCES])
def test_the_moved_files_exist_under_the_parent(name: str) -> None:
    require((_REFERENCES / name).is_file(), f"{_REFERENCES / name} is missing")


def test_the_validator_moved_under_the_parent() -> None:
    require(_VALIDATOR.is_file(), f"{_VALIDATOR} is missing")


@pytest.mark.parametrize("root", _RENDERED_ROOTS[2:], ids=lambda root: str(root.relative_to(_ROOT)))
def test_each_mirror_carries_the_moved_files(root: Path) -> None:
    for name in ("spec-generator.md", *_MOVED_REFERENCES):
        require((root / "spec" / "references" / name).is_file(), f"{name} missing in {root}")
    validator = root / "spec" / "scripts" / _VALIDATOR.name
    require(validator.is_file(), f"{validator} is missing")


def test_step_6_runs_the_validator_from_the_parent_body() -> None:
    step = _step_6(read_text(_TEMPLATE))
    invoked = "skills/spec/scripts/validate_spec_frontmatter.py"
    require(
        "${CLAUDE_PLUGIN_ROOT}" in step, "the locator must sit where the plugin-root token expands"
    )
    require(invoked in step)
    require((_PARENT.parents[1] / invoked).is_file(), f"{invoked} does not resolve")
    require("skills/spec-generator/" not in step, "Step 6 names the retired tree")


def test_the_procedure_points_back_to_the_step_6_locator() -> None:
    body = read_text(_PROCEDURE)
    require(
        "lib/ptk_run.py" not in body,
        "the reference token is never expanded; the locator lives in SKILL.md",
    )
    require("Step 6 of the `spec` SKILL.md" in body)
    require("skills/spec-generator/" not in body, "the procedure names the retired tree")


def test_the_procedure_keeps_the_blocking_schema_gate() -> None:
    body = read_text(_PROCEDURE)
    require("## BLOCKING: Schema Compliance" in body)
    require("Read `references/spec-schemas.md` before emitting any frontmatter." in body)
    require("do not report completion until it exits 0" in body)


def test_the_references_name_no_path_under_the_retired_skill() -> None:
    for path in (_PROCEDURE, *(_REFERENCES / name for name in _MOVED_REFERENCES)):
        require("skills/spec-generator/" not in read_text(path), f"{path} names the retired tree")


def test_step_6_reads_the_procedure_in_full_before_any_write() -> None:
    step = _step_6(read_text(_TEMPLATE))
    require("references/spec-generator.md" in step)
    require("in full" in step)
    require("before you write any spec file" in step)
    require("validate_spec_frontmatter.py" in step)


def test_the_prior_art_reference_routes_step_6_to_the_procedure() -> None:
    body = read_text(_REFERENCES / "spec-prior-art-schema.md")
    require('Skill(skill="spec-generator")' not in body)
    require("read `references/spec-generator.md` in full" in body)


def test_the_parent_description_stays_within_the_caps() -> None:
    length = len(frontmatter_description(read_text(_TEMPLATE)))
    require(length <= _DESCRIPTION_CAP, f"description is {length} chars")
    require(length <= _OLD_PARENT_DESCRIPTION_LENGTH, f"description grew to {length} chars")


def test_the_parent_description_names_the_generation_route_and_no_retired_skill() -> None:
    description = frontmatter_description(read_text(_TEMPLATE))
    require("`spec this out`" in description)
    require("generate spec" in description)
    require("spec-generator" not in description)


def test_the_parent_keeps_at_most_five_trigger_phrases() -> None:
    template = read_text(_TEMPLATE)
    block = template[template.index("## Triggers") :]
    block = block[: block.index("\n## ", 5)]
    phrases = re.findall(r"`([^`]+)`", block)
    require(len(phrases) <= _TRIGGER_CAP, f"{len(phrases)} trigger phrases")
    require("spec this out" in phrases)
    require("generate spec" in phrases)


def test_the_parent_grants_no_tool_the_old_grant_lacked() -> None:
    template = read_text(_TEMPLATE)
    line = next(item for item in template.splitlines() if item.startswith("allowed-tools:"))
    require(line == f"allowed-tools: {_OLD_ALLOWED_TOOLS}", line)


def test_the_parent_keeps_the_untrusted_content_include_and_dependency() -> None:
    template = read_text(_TEMPLATE)
    require("{{> untrusted-content}}" in template)
    require("- untrusted-content-handling" in template)


def test_the_parent_declares_the_spec_outputs_the_child_declared() -> None:
    template = read_text(_TEMPLATE)
    for name, path in (
        ("requirements-spec", "specs/requirements/"),
        ("design-spec", "specs/design/"),
        ("task-spec", "specs/tasks/"),
    ):
        require(f"    {name}:\n      path: {path}" in template, f"{name} output missing")


def test_the_scripts_reference_lists_the_validator_with_its_exit_codes() -> None:
    reference = read_text(
        _ROOT / "src" / "claude" / "skills" / "spec" / "references" / "scripts.md"
    )
    marker = "| `validate_spec_frontmatter.py`"
    row = next(item for item in reference.splitlines() if item.startswith(marker))
    for code in ("`0` valid", "`1` validation failure", "`2` configuration or file-read error"):
        require(code in row, f"{code} missing from the validator row")
    require("references/scripts.md" in read_text(_TEMPLATE), "the parent does not point to it")


def test_prose_self_check_names_the_parent_as_its_invoker() -> None:
    template = read_text(_ROOT / "templates" / "skills" / "prose-self-check.SKILL.md.tmpl")
    require("invoker: spec\n" in template)
    require("spec-generator" not in template)
