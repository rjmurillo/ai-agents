"""The skillforge validators accept the frontmatter Claude Code documents.

Source: https://code.claude.com/docs/en/skills (frontmatter reference) and
https://code.claude.com/docs/en/hooks (events and handler types), read 2026-12-31.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from tests.lib.expectations import expect, expect_equal, expect_in, expect_not_in
from tests.lib.python_process import output, run_python
from tests.skills.skillforge.lint_support import _lint, _messages, _skill_text, lint

if TYPE_CHECKING:
    from subprocess import CompletedProcess

REPO_ROOT = Path(__file__).resolve().parents[3]
SCRIPTS = REPO_ROOT / "src" / "claude" / "skills" / "skillforge" / "scripts"

DOCUMENTED_HOOKS = """hooks:
  PreToolUse:
    - matcher: "Bash"
      hooks:
        - type: command
          if: "Bash(python*)"
          command: '"${CLAUDE_PROJECT_DIR}"/scripts/security-check.sh'
          args: []
  Stop:
    - hooks:
        - type: prompt
          prompt: Check the report.
"""

TASK_BODY = (
    "# Demo\n\n## Triggers\n\n- `run the demo`\n\n## Process\n\nRun it.\n\n"
    "## Verification\n\n- [ ] It ran\n- [ ] It passed\n"
)


def _validate(
    tmp_path: Path,
    script: str,
    frontmatter: str = "",
    body: str = TASK_BODY,
    flags: tuple[str, ...] = (),
) -> CompletedProcess[str]:
    # Run one validator on a demo skill.
    skill = tmp_path / "demo"
    skill.mkdir()
    (skill / "SKILL.md").write_text(
        "---\nname: demo\ndescription: Demo skill with enough words here.\nlicense: MIT\n"
        f"{frontmatter}---\n\n{body}",
        encoding="utf-8",
    )
    return run_python(*flags, str(SCRIPTS / script), str(skill), cwd=tmp_path)


def _expect_accepted(result: CompletedProcess[str]) -> None:
    expect(result.returncode == 0, output(result))


def _expect_rejected(result: CompletedProcess[str], message: str) -> None:
    expect(result.returncode != 0, f"accepted: {output(result)}")
    expect_in(message, output(result))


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
    result = _validate(tmp_path, script, f"{field}\n")

    _expect_accepted(result)


@pytest.mark.parametrize("script", ["validate-skill.py", "quick_validate.py"])
def test_undocumented_field_is_still_rejected(tmp_path: Path, script: str) -> None:
    result = _validate(tmp_path, script, "mode: context\n")

    _expect_rejected(result, "mode")


@pytest.mark.parametrize("field", ["disable-model-invocation", "background", "user-invocable"])
def test_boolean_field_rejects_text(tmp_path: Path, field: str) -> None:
    result = _validate(tmp_path, "validate-skill.py", f"{field}: sometimes\n")

    _expect_rejected(result, f"{field} must be a boolean")


@pytest.mark.parametrize("field", ["allowed-tools", "disallowed-tools"])
@pytest.mark.parametrize("value", [" Read Grep", " Read, Grep", "\n  - Read\n  - Grep"])
def test_tool_list_accepts_each_documented_form(tmp_path: Path, field: str, value: str) -> None:
    result = _validate(tmp_path, "validate-skill.py", f"{field}:{value}\n")

    _expect_accepted(result)
    expect_not_in("Unknown tool", output(result))


@pytest.mark.parametrize("field", ["allowed-tools", "disallowed-tools"])
@pytest.mark.parametrize("value", ["  Bash: true", "  - name: Bash"])
def test_tool_list_rejects_a_mapping(tmp_path: Path, field: str, value: str) -> None:
    result = _validate(tmp_path, "validate-skill.py", f"{field}:\n{value}\n")

    _expect_rejected(result, f"{field} should be string or list")


@pytest.mark.parametrize("field", ["allowed-tools", "disallowed-tools"])
def test_unknown_tool_warning_names_the_field(tmp_path: Path, field: str) -> None:
    result = _validate(tmp_path, "validate-skill.py", f"{field}: NoSuchTool\n")

    _expect_accepted(result)
    expect_in(f"Unknown tool(s) in {field}", output(result))


# `-S` skips site-packages, so PyYAML is absent and the fallback parser runs.
WITH_AND_WITHOUT_PYYAML = pytest.mark.parametrize("flags", [(), ("-S",)], ids=["pyyaml", "stdlib"])


def test_stdlib_flag_removes_pyyaml() -> None:
    result = run_python("-S", "-c", "import yaml")

    expect_in("ModuleNotFoundError", result.stderr)


@WITH_AND_WITHOUT_PYYAML
@pytest.mark.parametrize("value", ["false", "no", "off", "0", "No", "OFF", "nO"])
def test_every_documented_false_spelling_marks_a_reference_skill(
    tmp_path: Path, value: str, flags: tuple[str, ...]
) -> None:
    result = _validate(
        tmp_path, "validate-skill.py", f"user-invocable: {value}\n", REFERENCE_BODY, flags
    )

    _expect_accepted(result)


@WITH_AND_WITHOUT_PYYAML
@pytest.mark.parametrize("value", ["true", "yes", "on", "1", "Yes", "ON", "yEs"])
def test_every_documented_true_spelling_is_a_boolean(
    tmp_path: Path, value: str, flags: tuple[str, ...]
) -> None:
    field = f"user-invocable: {value}\n"
    task = _validate(tmp_path, "validate-skill.py", field, flags=flags)
    (tmp_path / "other").mkdir()
    reference = _validate(tmp_path / "other", "validate-skill.py", field, REFERENCE_BODY, flags)

    _expect_accepted(task)
    _expect_rejected(reference, "Missing Triggers section")


@WITH_AND_WITHOUT_PYYAML
@pytest.mark.parametrize("value", ["2", "sometimes", "[true]"])
def test_other_values_are_not_booleans(tmp_path: Path, value: str, flags: tuple[str, ...]) -> None:
    result = _validate(tmp_path, "validate-skill.py", f"background: {value}\n", flags=flags)

    _expect_rejected(result, "background must be a boolean")


def test_tools_with_documented_permission_rules_draw_no_warning(tmp_path: Path) -> None:
    tools = "allowed-tools: PowerShell(Get-ChildItem) Agent(Explore) Monitor Skill\n"
    result = _validate(tmp_path, "validate-skill.py", tools)

    expect_not_in("Unknown tool", output(result))


def test_custom_subagent_name_draws_no_warning(tmp_path: Path) -> None:
    result = _validate(tmp_path, "validate-skill.py", "context: fork\nagent: my-reviewer\n")

    _expect_accepted(result)
    expect_not_in("agent should name", output(result))


def test_empty_agent_draws_a_warning(tmp_path: Path) -> None:
    result = _validate(tmp_path, "validate-skill.py", 'context: fork\nagent: ""\n')

    expect_in("agent should name", output(result))


@WITH_AND_WITHOUT_PYYAML
def test_documented_hooks_block_passes_the_structural_validator(
    tmp_path: Path, flags: tuple[str, ...]
) -> None:
    hooks = DOCUMENTED_HOOKS + "effort: high\n"
    result = _validate(tmp_path, "validate-skill.py", hooks, flags=flags)

    _expect_accepted(result)


def test_hooks_block_the_stdlib_parser_refuses_is_an_error(tmp_path: Path) -> None:
    hooks = DOCUMENTED_HOOKS.replace("args: []", 'args: ["a", "b"]')
    result = _validate(tmp_path, "validate-skill.py", hooks, flags=("-S",))

    _expect_rejected(result, "Failed to parse the hooks field without PyYAML")


@WITH_AND_WITHOUT_PYYAML
@pytest.mark.parametrize(
    ("hooks", "message"),
    [
        ("hooks:\n  BeforeTool:\n    - hooks: []\n", "Unknown hook event: 'BeforeTool'"),
        (
            "hooks:\n  Stop:\n    - hooks:\n        - type: shell\n",
            "Hook type should be one of",
        ),
        (
            "hooks:\n  Stop:\n    - hooks:\n        - type: command\n          once: maybe\n",
            "'once' field must be a boolean",
        ),
    ],
    ids=["event", "type", "once"],
)
def test_wrong_hook_value_is_rejected(
    tmp_path: Path, hooks: str, message: str, flags: tuple[str, ...]
) -> None:
    result = _validate(tmp_path, "validate-skill.py", hooks, flags=flags)

    _expect_rejected(result, message)


def _validate_hook(tmp_path: Path, event: str, hook_type: str) -> CompletedProcess[str]:
    hooks = f"hooks:\n  {event}:\n    - matcher: x\n      hooks:\n        - type: {hook_type}\n"
    return _validate(tmp_path, "validate-skill.py", hooks)


@pytest.mark.parametrize(
    ("event", "hook_type"),
    [
        ("PermissionRequest", "prompt"),
        ("PreToolUse", "agent"),
        ("SessionEnd", "http"),
        ("SessionStart", "mcp_tool"),
    ],
)
def test_hook_type_that_runs_on_its_event_is_accepted(
    tmp_path: Path, event: str, hook_type: str
) -> None:
    _expect_accepted(_validate_hook(tmp_path, event, hook_type))


@pytest.mark.parametrize(
    ("event", "hook_type"),
    [
        ("PermissionRequest", "agent"),
        ("SessionEnd", "prompt"),
        ("SessionStart", "http"),
        ("Setup", "mcp_tool"),
    ],
)
def test_hook_type_that_never_runs_on_its_event_is_rejected(
    tmp_path: Path, event: str, hook_type: str
) -> None:
    result = _validate_hook(tmp_path, event, hook_type)

    _expect_rejected(result, f"on {event} (got '{hook_type}')")


REFERENCE_BODY = "# Demo\n\nThe API uses snake case names.\n"


def test_reference_skill_without_task_sections_passes_with_warnings(tmp_path: Path) -> None:
    result = _validate(tmp_path, "validate-skill.py", "user-invocable: false\n", REFERENCE_BODY)

    _expect_accepted(result)
    for section in ("Missing Triggers", "Missing Process", "Missing Verification"):
        expect_in(section, output(result))


@pytest.mark.parametrize("frontmatter", ["", "user-invocable: true\n"])
def test_task_skill_without_task_sections_still_fails(tmp_path: Path, frontmatter: str) -> None:
    result = _validate(tmp_path, "validate-skill.py", frontmatter, REFERENCE_BODY)

    _expect_rejected(result, "Missing Triggers section")


def test_documented_hooks_block_passes_the_stdlib_lint(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, rows = _lint(tmp_path, capsys, _skill_text(top_level=DOCUMENTED_HOOKS))

    expect_equal((code, rows["fm.subset-parse"]["status"]), (0, "PASS"))


@pytest.mark.parametrize(
    "text",
    [
        "metadata:\n  hooks:\n    - matcher: Bash\n",
        "inputs:\n  - artifact: x\n",
    ],
    ids=["nested-hooks-key", "other-top-level-field"],
)
def test_only_the_top_level_hooks_field_may_list_mappings(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], text: str
) -> None:
    code, rows = _lint(tmp_path, capsys, _skill_text(top_level=text))

    expect_equal(code, 1)
    expect_in("only the top-level hooks field", _messages(rows["fm.subset-parse"]))


def test_hooks_block_parses_to_the_documented_structure() -> None:
    parsed = lint.subset.parse_frontmatter(DOCUMENTED_HOOKS + "name: demo\n")

    expected = {
        "hooks": {
            "PreToolUse": [
                {
                    "matcher": "Bash",
                    "hooks": [
                        {
                            "type": "command",
                            "if": "Bash(python*)",
                            "command": '"${CLAUDE_PROJECT_DIR}"/scripts/security-check.sh',
                            "args": [],
                        }
                    ],
                }
            ],
            "Stop": [{"hooks": [{"type": "prompt", "prompt": "Check the report."}]}],
        },
        "name": "demo",
    }
    expect_equal(parsed, expected)


@pytest.mark.timeout(10)
@pytest.mark.parametrize("space", ["\u00a0", "\u3000", "\f"], ids=["nbsp", "wide", "form-feed"])
def test_other_whitespace_after_the_dash_does_not_hang_the_parser(space: str) -> None:
    parsed = lint.subset.parse_frontmatter(f"hooks:\n  Stop:\n    -{space}matcher: x\n")

    expect_equal(parsed, {"hooks": {"Stop": [{"matcher": "x"}]}})


@pytest.mark.parametrize(
    "block",
    [
        "hooks:\n  Stop:\n    -\tmatcher: x\n",
        "hooks:\n  Stop:\n    - matcher: x\n      matcher: y\n",
        "hooks:\n  Stop:\n    - matcher: x\n        hooks: y\n",
    ],
    ids=["tab-after-dash", "duplicate-key", "bad-indent"],
)
def test_malformed_hooks_block_is_a_parse_error(block: str) -> None:
    with pytest.raises(lint.subset.ParseError):
        lint.subset.parse_frontmatter(block)
