"""The skillforge validators accept the hooks field Claude Code documents.

Source: https://code.claude.com/docs/en/hooks (events and handler types), read 2026-12-31.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from tests.lib.expectations import expect, expect_equal, expect_in
from tests.lib.python_process import output
from tests.skills.skillforge.lint_support import _lint, _messages, _skill_text, lint
from tests.skills.skillforge.validator_support import (
    WITH_AND_WITHOUT_PYYAML,
    expect_accepted,
    expect_rejected,
    validate_demo,
)

if TYPE_CHECKING:
    from pathlib import Path
    from subprocess import CompletedProcess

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


@WITH_AND_WITHOUT_PYYAML
def test_documented_hooks_block_passes_the_structural_validator(
    tmp_path: Path, flags: tuple[str, ...]
) -> None:
    hooks = DOCUMENTED_HOOKS + "effort: high\n"
    result = validate_demo(tmp_path, "validate-skill.py", hooks, flags=flags)

    expect_accepted(result)


def test_hooks_block_the_stdlib_parser_refuses_is_an_error(tmp_path: Path) -> None:
    hooks = DOCUMENTED_HOOKS.replace("args: []", 'args: ["a", "b"]')
    result = validate_demo(tmp_path, "validate-skill.py", hooks, flags=("-S",))

    expect_rejected(result, "Failed to parse the hooks field without PyYAML")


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
            "hooks:\n  Stop:\n    - hooks:\n        - type:\n            - command\n",
            "Hook type should be one of",
        ),
        (
            "hooks:\n  Stop:\n    - hooks:\n        - type: command\n          once: maybe\n",
            "'once' field must be a boolean",
        ),
    ],
    ids=["event", "type", "type-list", "once"],
)
def test_wrong_hook_value_is_rejected(
    tmp_path: Path, hooks: str, message: str, flags: tuple[str, ...]
) -> None:
    result = validate_demo(tmp_path, "validate-skill.py", hooks, flags=flags)

    expect_rejected(result, message)


@WITH_AND_WITHOUT_PYYAML
@pytest.mark.parametrize("value", ["true", "yes", "off"])
def test_once_takes_each_boolean_spelling(
    tmp_path: Path, value: str, flags: tuple[str, ...]
) -> None:
    hooks = DOCUMENTED_HOOKS.replace("args: []", f"once: {value}")
    expect_accepted(validate_demo(tmp_path, "validate-skill.py", hooks, flags=flags))


def test_too_deep_hooks_block_is_reported_without_a_traceback(tmp_path: Path) -> None:
    text = "hooks:\n" + "".join(f"{' ' * depth}k:\n" for depth in range(1, 1200))
    result = validate_demo(tmp_path, "validate-skill.py", text, flags=("-S",))

    expect_rejected(result, "Failed to parse the hooks field")
    expect("Traceback" not in output(result), output(result))


def test_unusual_line_separator_does_not_crash_the_fallback(tmp_path: Path) -> None:
    # The separator is whitespace to Python, but only "\n" ends a YAML line here.
    result = validate_demo(tmp_path, "validate-skill.py", "\u2028 hooks:\n", flags=("-S",))

    expect("Traceback" not in output(result), output(result))


def _validate_hook(tmp_path: Path, event: str, hook_type: str) -> CompletedProcess[str]:
    hooks = f"hooks:\n  {event}:\n    - matcher: x\n      hooks:\n        - type: {hook_type}\n"
    return validate_demo(tmp_path, "validate-skill.py", hooks)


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
    expect_accepted(_validate_hook(tmp_path, event, hook_type))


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

    expect_rejected(result, f"on {event} (got '{hook_type}')")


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
