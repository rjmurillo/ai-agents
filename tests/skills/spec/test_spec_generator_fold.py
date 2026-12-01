"""Contract tests for the spec-generator fold into spec.

The `spec-generator` skill folded into `spec`. The generation procedure now
lives in `references/spec-generator.md`, with its schema, gate, and prior-art
references and the frontmatter validator beside it. These tests pin what a
later edit can break without another gate noticing: the moved files, the Step 6
route in the parent, the description and trigger caps, the retained tool grant,
the untrusted-content include, and the retired skill trees.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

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


def _require(condition, message="") -> None:
    if not condition:
        raise AssertionError(message)


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _description(template: str) -> str:
    prefix = 'description: "'
    line = next(item for item in template.splitlines() if item.startswith(prefix))
    return line[len(prefix) : -1].replace('\\"', '"')


def _step_6(template: str) -> str:
    start = template.index("### Step 6: Generate the REQ, DESIGN, and TASK files")
    return template[start : template.index("\n## ", start + 5)]


def test_the_retired_skill_leaves_no_tree_behind() -> None:
    _require(not (_ROOT / "templates" / "skills" / "spec-generator.SKILL.md.tmpl").exists())
    _require(not (_ROOT / "docs" / "skills" / "spec-generator.md").exists())
    _require(not (_ROOT / "tests" / "skills" / "spec-generator").exists())


@pytest.mark.parametrize("root", _RENDERED_ROOTS, ids=lambda root: str(root.relative_to(_ROOT)))
def test_no_rendered_root_carries_the_retired_skill(root: Path) -> None:
    _require(not (root / "spec-generator").exists(), f"{root / 'spec-generator'} still exists")


@pytest.mark.parametrize("name", ["spec-generator.md", *_MOVED_REFERENCES])
def test_the_moved_files_exist_under_the_parent(name: str) -> None:
    _require((_REFERENCES / name).is_file(), f"{_REFERENCES / name} is missing")


def test_the_validator_moved_under_the_parent() -> None:
    _require(_VALIDATOR.is_file(), f"{_VALIDATOR} is missing")


@pytest.mark.parametrize("root", _RENDERED_ROOTS[2:], ids=lambda root: str(root.relative_to(_ROOT)))
def test_each_mirror_carries_the_moved_files(root: Path) -> None:
    for name in ("spec-generator.md", *_MOVED_REFERENCES):
        _require((root / "spec" / "references" / name).is_file(), f"{name} missing in {root}")


def test_the_procedure_runs_the_validator_from_the_parent() -> None:
    body = _text(_PROCEDURE)
    _require("skills/spec/scripts/validate_spec_frontmatter.py" in body)
    _require("skills/spec-generator/" not in body, "the procedure names the retired tree")


def test_the_procedure_keeps_the_blocking_schema_gate() -> None:
    body = _text(_PROCEDURE)
    _require("## BLOCKING: Schema Compliance" in body)
    _require("Read `references/spec-schemas.md` before emitting any frontmatter." in body)
    _require("do not report completion until it exits 0" in body)


def test_the_references_name_no_path_under_the_retired_skill() -> None:
    for path in (_PROCEDURE, *(_REFERENCES / name for name in _MOVED_REFERENCES)):
        _require("skills/spec-generator/" not in _text(path), f"{path} names the retired tree")


def test_step_6_reads_the_procedure_in_full_before_any_write() -> None:
    step = _step_6(_text(_TEMPLATE))
    _require("references/spec-generator.md" in step)
    _require("in full" in step)
    _require("before you write any spec file" in step)
    _require("validate_spec_frontmatter.py" in step)


def test_the_prior_art_reference_routes_step_6_to_the_procedure() -> None:
    body = _text(_REFERENCES / "spec-prior-art-schema.md")
    _require('Skill(skill="spec-generator")' not in body)
    _require("read `references/spec-generator.md` in full" in body)


def test_the_parent_description_stays_within_the_caps() -> None:
    length = len(_description(_text(_TEMPLATE)))
    _require(length <= _DESCRIPTION_CAP, f"description is {length} chars")
    _require(length <= _OLD_PARENT_DESCRIPTION_LENGTH, f"description grew to {length} chars")


def test_the_parent_description_names_the_generation_route_and_no_retired_skill() -> None:
    description = _description(_text(_TEMPLATE))
    _require("`spec this out`" in description)
    _require("`generate spec`" in description)
    _require("spec-generator" not in description)


def test_the_parent_keeps_at_most_five_trigger_phrases() -> None:
    template = _text(_TEMPLATE)
    block = template[template.index("## Triggers") :]
    block = block[: block.index("\n## ", 5)]
    phrases = re.findall(r"`([^`]+)`", block)
    _require(len(phrases) <= _TRIGGER_CAP, f"{len(phrases)} trigger phrases")
    _require("spec this out" in phrases)
    _require("generate spec" in phrases)


def test_the_parent_grants_no_tool_the_old_grant_lacked() -> None:
    template = _text(_TEMPLATE)
    line = next(item for item in template.splitlines() if item.startswith("allowed-tools:"))
    _require(line == f"allowed-tools: {_OLD_ALLOWED_TOOLS}", line)


def test_the_parent_keeps_the_untrusted_content_include_and_dependency() -> None:
    template = _text(_TEMPLATE)
    _require("{{> untrusted-content}}" in template)
    _require("- untrusted-content-handling" in template)


def test_the_parent_declares_the_spec_outputs_the_child_declared() -> None:
    template = _text(_TEMPLATE)
    for name, path in (
        ("requirements-spec", "specs/requirements/"),
        ("design-spec", "specs/design/"),
        ("task-spec", "specs/tasks/"),
    ):
        _require(f"    {name}:\n      path: {path}" in template, f"{name} output missing")


def test_the_scripts_table_lists_the_validator_with_its_exit_codes() -> None:
    template = _text(_TEMPLATE)
    marker = "| `validate_spec_frontmatter.py`"
    row = next(item for item in template.splitlines() if item.startswith(marker))
    for code in ("`0` valid", "`1` validation failure", "`2` configuration or file-read error"):
        _require(code in row, f"{code} missing from the validator row")


def test_prose_self_check_names_the_parent_as_its_invoker() -> None:
    template = _text(_ROOT / "templates" / "skills" / "prose-self-check.SKILL.md.tmpl")
    _require("invoker: spec\n" in template)
    _require("spec-generator" not in template)
