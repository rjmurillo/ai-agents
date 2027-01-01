"""The skillforge validators accept the fields Claude Code documents.

Source: https://code.claude.com/docs/en/skills (frontmatter reference), read 2026-12-31.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from tests.lib.expectations import expect_in, expect_not_in
from tests.lib.python_process import output, run_python
from tests.skills.skillforge.validator_support import (
    REFERENCE_BODY,
    WITH_AND_WITHOUT_PYYAML,
    expect_accepted,
    expect_rejected,
    validate_demo,
)

if TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.parametrize("script", ["validate-skill.py", "quick_validate.py"])
@pytest.mark.parametrize(
    "field",
    [
        "when_to_use: Also for demos.",
        "arguments: issue branch",
        "disable-model-invocation: true",
        "disallowed-tools: AskUserQuestion",
        "effort: high",
        "context: fork\nbackground: false",
        'paths: "src/**/*.ts"',
        "shell: bash",
    ],
)
def test_documented_field_is_accepted(tmp_path: Path, script: str, field: str) -> None:
    result = validate_demo(tmp_path, script, f"{field}\n")

    expect_accepted(result)


@pytest.mark.parametrize("script", ["validate-skill.py", "quick_validate.py"])
def test_undocumented_field_is_still_rejected(tmp_path: Path, script: str) -> None:
    result = validate_demo(tmp_path, script, "mode: context\n")

    expect_rejected(result, "mode")


@pytest.mark.parametrize("field", ["disable-model-invocation", "background", "user-invocable"])
def test_boolean_field_rejects_text(tmp_path: Path, field: str) -> None:
    result = validate_demo(tmp_path, "validate-skill.py", f"{field}: sometimes\n")

    expect_rejected(result, f"{field} must be a boolean")


@pytest.mark.parametrize("field", ["allowed-tools", "disallowed-tools"])
@pytest.mark.parametrize("value", [" Read Grep", " Read, Grep", "\n  - Read\n  - Grep"])
def test_tool_list_accepts_each_documented_form(tmp_path: Path, field: str, value: str) -> None:
    result = validate_demo(tmp_path, "validate-skill.py", f"{field}:{value}\n")

    expect_accepted(result)
    expect_not_in("Unknown tool", output(result))


@pytest.mark.parametrize("field", ["allowed-tools", "disallowed-tools"])
@pytest.mark.parametrize("value", ["  Bash: true", "  - name: Bash"])
def test_tool_list_rejects_a_mapping(tmp_path: Path, field: str, value: str) -> None:
    result = validate_demo(tmp_path, "validate-skill.py", f"{field}:\n{value}\n")

    expect_rejected(result, f"{field} should be string or list")


@pytest.mark.parametrize("field", ["allowed-tools", "disallowed-tools"])
def test_unknown_tool_warning_names_the_field(tmp_path: Path, field: str) -> None:
    result = validate_demo(tmp_path, "validate-skill.py", f"{field}: NoSuchTool\n")

    expect_accepted(result)
    expect_in(f"Unknown tool(s) in {field}", output(result))


def test_stdlib_flag_removes_pyyaml() -> None:
    result = run_python("-S", "-c", "import yaml")

    expect_in("ModuleNotFoundError", result.stderr)


@WITH_AND_WITHOUT_PYYAML
@pytest.mark.parametrize("value", ["false", "no", "off", "0", "No", "OFF", "nO"])
def test_every_documented_false_spelling_marks_a_reference_skill(
    tmp_path: Path, value: str, flags: tuple[str, ...]
) -> None:
    result = validate_demo(
        tmp_path, "validate-skill.py", f"user-invocable: {value}\n", REFERENCE_BODY, flags
    )

    expect_accepted(result)


@WITH_AND_WITHOUT_PYYAML
@pytest.mark.parametrize("value", ["true", "yes", "on", "1", "Yes", "ON", "yEs"])
def test_every_documented_true_spelling_is_a_boolean(
    tmp_path: Path, value: str, flags: tuple[str, ...]
) -> None:
    field = f"user-invocable: {value}\n"
    task = validate_demo(tmp_path, "validate-skill.py", field, flags=flags)
    (tmp_path / "other").mkdir()
    reference = validate_demo(tmp_path / "other", "validate-skill.py", field, REFERENCE_BODY, flags)

    expect_accepted(task)
    expect_rejected(reference, "Missing Triggers section")


@WITH_AND_WITHOUT_PYYAML
@pytest.mark.parametrize("value", ["2", "sometimes", "[true]"])
def test_other_values_are_not_booleans(tmp_path: Path, value: str, flags: tuple[str, ...]) -> None:
    result = validate_demo(tmp_path, "validate-skill.py", f"background: {value}\n", flags=flags)

    expect_rejected(result, "background must be a boolean")


def test_tools_with_documented_permission_rules_draw_no_warning(tmp_path: Path) -> None:
    tools = "allowed-tools: PowerShell(Get-ChildItem) Agent(Explore) Monitor Skill\n"
    result = validate_demo(tmp_path, "validate-skill.py", tools)

    expect_not_in("Unknown tool", output(result))


def test_custom_subagent_name_draws_no_warning(tmp_path: Path) -> None:
    result = validate_demo(tmp_path, "validate-skill.py", "context: fork\nagent: my-reviewer\n")

    expect_accepted(result)
    expect_not_in("agent should name", output(result))


def test_empty_agent_draws_a_warning(tmp_path: Path) -> None:
    result = validate_demo(tmp_path, "validate-skill.py", 'context: fork\nagent: ""\n')

    expect_in("agent should name", output(result))


def test_reference_skill_without_task_sections_passes_with_warnings(tmp_path: Path) -> None:
    result = validate_demo(tmp_path, "validate-skill.py", "user-invocable: false\n", REFERENCE_BODY)

    expect_accepted(result)
    for section in ("Missing Triggers", "Missing Process", "Missing Verification"):
        expect_in(section, output(result))


@pytest.mark.parametrize("frontmatter", ["", "user-invocable: true\n"])
def test_task_skill_without_task_sections_still_fails(tmp_path: Path, frontmatter: str) -> None:
    result = validate_demo(tmp_path, "validate-skill.py", frontmatter, REFERENCE_BODY)

    expect_rejected(result, "Missing Triggers section")
