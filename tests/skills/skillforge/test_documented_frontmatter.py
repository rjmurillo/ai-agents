"""The skillforge validators accept the frontmatter Claude Code documents.

Source: https://code.claude.com/docs/en/skills (frontmatter reference) and
https://code.claude.com/docs/en/hooks (events and handler types), read 2026-12-31.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from tests.skills.skillforge.lint_support import _lint, _messages, _skill_text, lint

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
) -> subprocess.CompletedProcess[str]:
    """Run one validator on a demo skill. `-I` keeps the scripts directory off sys.path."""
    skill = tmp_path / "demo"
    skill.mkdir()
    (skill / "SKILL.md").write_text(
        "---\nname: demo\ndescription: Demo skill with enough words here.\nlicense: MIT\n"
        f"{frontmatter}---\n\n{body}",
        encoding="utf-8",
    )
    return subprocess.run(
        [sys.executable, "-I", *flags, str(SCRIPTS / script), str(skill)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=tmp_path,
        check=False,
    )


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

    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize("script", ["validate-skill.py", "quick_validate.py"])
def test_undocumented_field_is_still_rejected(tmp_path: Path, script: str) -> None:
    result = _validate(tmp_path, script, "mode: context\n")

    assert result.returncode != 0
    assert "mode" in result.stdout + result.stderr


@pytest.mark.parametrize("field", ["disable-model-invocation", "background", "user-invocable"])
def test_boolean_field_rejects_text(tmp_path: Path, field: str) -> None:
    result = _validate(tmp_path, "validate-skill.py", f"{field}: sometimes\n")

    assert result.returncode != 0
    assert f"{field} must be a boolean" in result.stdout + result.stderr


@pytest.mark.parametrize("field", ["allowed-tools", "disallowed-tools"])
@pytest.mark.parametrize("value", [" Read Grep", " Read, Grep", "\n  - Read\n  - Grep"])
def test_tool_list_accepts_each_documented_form(tmp_path: Path, field: str, value: str) -> None:
    result = _validate(tmp_path, "validate-skill.py", f"{field}:{value}\n")

    assert result.returncode == 0, result.stdout + result.stderr
    assert "Unknown tool" not in result.stdout + result.stderr


@pytest.mark.parametrize("field", ["allowed-tools", "disallowed-tools"])
@pytest.mark.parametrize("value", ["  Bash: true", "  - name: Bash"])
def test_tool_list_rejects_a_mapping(tmp_path: Path, field: str, value: str) -> None:
    result = _validate(tmp_path, "validate-skill.py", f"{field}:\n{value}\n")

    assert result.returncode != 0
    assert f"{field} should be string or list" in result.stdout + result.stderr


@pytest.mark.parametrize("field", ["allowed-tools", "disallowed-tools"])
def test_unknown_tool_warning_names_the_field(tmp_path: Path, field: str) -> None:
    result = _validate(tmp_path, "validate-skill.py", f"{field}: NoSuchTool\n")

    assert result.returncode == 0, result.stdout + result.stderr
    assert f"Unknown tool(s) in {field}" in result.stdout + result.stderr


# `-S` skips site-packages, so PyYAML is absent and the fallback parser runs.
WITH_AND_WITHOUT_PYYAML = pytest.mark.parametrize("flags", [(), ("-S",)], ids=["pyyaml", "stdlib"])


def test_stdlib_flag_removes_pyyaml() -> None:
    result = subprocess.run(
        [sys.executable, "-I", "-S", "-c", "import yaml"],
        capture_output=True,
        text=True,
        check=False,
    )

    assert "ModuleNotFoundError" in result.stderr


@WITH_AND_WITHOUT_PYYAML
@pytest.mark.parametrize("value", ["false", "no", "off", "0", "No", "OFF", "nO"])
def test_every_documented_false_spelling_marks_a_reference_skill(
    tmp_path: Path, value: str, flags: tuple[str, ...]
) -> None:
    result = _validate(
        tmp_path, "validate-skill.py", f"user-invocable: {value}\n", REFERENCE_BODY, flags
    )

    assert result.returncode == 0, result.stdout + result.stderr


@WITH_AND_WITHOUT_PYYAML
@pytest.mark.parametrize("value", ["true", "yes", "on", "1", "Yes", "ON", "yEs"])
def test_every_documented_true_spelling_is_a_boolean(
    tmp_path: Path, value: str, flags: tuple[str, ...]
) -> None:
    field = f"user-invocable: {value}\n"
    task = _validate(tmp_path, "validate-skill.py", field, flags=flags)
    (tmp_path / "other").mkdir()
    reference = _validate(tmp_path / "other", "validate-skill.py", field, REFERENCE_BODY, flags)

    assert task.returncode == 0, task.stdout + task.stderr
    assert reference.returncode != 0


@WITH_AND_WITHOUT_PYYAML
@pytest.mark.parametrize("value", ["2", "sometimes", "[true]"])
def test_other_values_are_not_booleans(tmp_path: Path, value: str, flags: tuple[str, ...]) -> None:
    result = _validate(tmp_path, "validate-skill.py", f"background: {value}\n", flags=flags)

    assert result.returncode != 0
    assert "background must be a boolean" in result.stdout + result.stderr


def test_tools_with_documented_permission_rules_draw_no_warning(tmp_path: Path) -> None:
    tools = "allowed-tools: PowerShell(Get-ChildItem) Agent(Explore) Monitor Skill\n"
    result = _validate(tmp_path, "validate-skill.py", tools)

    assert "Unknown tool" not in result.stdout + result.stderr


def test_custom_subagent_name_draws_no_warning(tmp_path: Path) -> None:
    result = _validate(tmp_path, "validate-skill.py", "context: fork\nagent: my-reviewer\n")

    assert result.returncode == 0
    assert "agent should name" not in result.stdout + result.stderr


def test_empty_agent_draws_a_warning(tmp_path: Path) -> None:
    result = _validate(tmp_path, "validate-skill.py", 'context: fork\nagent: ""\n')

    assert "agent should name" in result.stdout + result.stderr


@WITH_AND_WITHOUT_PYYAML
def test_documented_hooks_block_passes_the_structural_validator(
    tmp_path: Path, flags: tuple[str, ...]
) -> None:
    hooks = DOCUMENTED_HOOKS + "effort: high\n"
    result = _validate(tmp_path, "validate-skill.py", hooks, flags=flags)

    assert result.returncode == 0, result.stdout + result.stderr


def test_hooks_block_the_stdlib_parser_refuses_is_an_error(tmp_path: Path) -> None:
    hooks = DOCUMENTED_HOOKS.replace("args: []", 'args: ["a", "b"]')
    result = _validate(tmp_path, "validate-skill.py", hooks, flags=("-S",))

    assert result.returncode != 0
    assert "Failed to parse the hooks field without PyYAML" in result.stdout + result.stderr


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

    assert result.returncode != 0
    assert message in result.stdout + result.stderr


@pytest.mark.parametrize(
    ("event", "hook_type", "accepted"),
    [
        ("PermissionRequest", "prompt", True),
        ("PermissionRequest", "agent", False),
        ("PreToolUse", "agent", True),
        ("SessionEnd", "http", True),
        ("SessionEnd", "prompt", False),
        ("SessionStart", "mcp_tool", True),
        ("SessionStart", "http", False),
        ("Setup", "mcp_tool", False),
    ],
)
def test_hook_type_must_run_on_its_event(
    tmp_path: Path, event: str, hook_type: str, accepted: bool
) -> None:
    hooks = f"hooks:\n  {event}:\n    - matcher: x\n      hooks:\n        - type: {hook_type}\n"
    result = _validate(tmp_path, "validate-skill.py", hooks)

    assert (result.returncode == 0) is accepted, result.stdout + result.stderr
    assert (f"on {event} (got '{hook_type}')" in result.stdout + result.stderr) is not accepted


REFERENCE_BODY = "# Demo\n\nThe API uses snake case names.\n"


def test_reference_skill_without_task_sections_passes_with_warnings(tmp_path: Path) -> None:
    result = _validate(tmp_path, "validate-skill.py", "user-invocable: false\n", REFERENCE_BODY)

    assert result.returncode == 0, result.stdout + result.stderr
    for section in ("Missing Triggers", "Missing Process", "Missing Verification"):
        assert section in result.stdout + result.stderr


@pytest.mark.parametrize("frontmatter", ["", "user-invocable: true\n"])
def test_task_skill_without_task_sections_still_fails(tmp_path: Path, frontmatter: str) -> None:
    result = _validate(tmp_path, "validate-skill.py", frontmatter, REFERENCE_BODY)

    assert result.returncode != 0


def test_documented_hooks_block_passes_the_stdlib_lint(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, rows = _lint(tmp_path, capsys, _skill_text(top_level=DOCUMENTED_HOOKS))

    assert code == 0
    assert rows["fm.subset-parse"]["status"] == "PASS"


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

    assert code == 1
    assert "only the top-level hooks field" in _messages(rows["fm.subset-parse"])


def test_hooks_block_parses_to_the_documented_structure() -> None:
    parsed = lint.subset.parse_frontmatter(DOCUMENTED_HOOKS + "name: demo\n")

    assert parsed == {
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
