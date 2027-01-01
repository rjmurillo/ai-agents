"""The hook examples in the contributor docs block the way Claude Code documents.

Exit 2 blocks and exit 1 does not: https://code.claude.com/docs/en/hooks, read 2026-12-31.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from tests.lib.expectations import expect, expect_equal, expect_in
from tests.lib.python_process import run_python

if TYPE_CHECKING:
    from subprocess import CompletedProcess

ALLOWS = 0
BLOCKS = 2
REPO_ROOT = Path(__file__).resolve().parents[2]
GATE_LOGIC = """
import json, os, sys

def find_violation(hook_input):
    command = hook_input["tool_input"]["command"]
    return "no force push" if "--force" in command else None
"""


def _python_block(doc: str, heading: str) -> str:
    # The first Python block under a heading.
    _, found, section = (REPO_ROOT / doc).read_text(encoding="utf-8").partition(f"\n{heading}\n")
    match = re.search(r"```python\n(.*?)```", section, re.DOTALL)
    if not found or match is None:
        pytest.fail(f"no Python block under {heading!r} in {doc}")
    return match.group(1)


def _run(code: str, stdin: str, **env: str) -> CompletedProcess[str]:
    return run_python("-c", code, stdin=stdin, env={**os.environ, **env})


def _bash(command: str) -> str:
    return json.dumps({"tool_name": "Bash", "tool_input": {"command": command}})


def _gate(logic: str = GATE_LOGIC) -> str:
    block = _python_block("CONTRIBUTING.md", "#### Blocking gates")
    return f"{logic}\n{block}\nsys.exit(main())\n"


def test_gate_denies_with_exit_2_and_a_reason() -> None:
    result = _run(_gate(), _bash("git push --force"))

    expect_equal(result.returncode, BLOCKS)
    expect_in("Blocked: no force push", result.stderr)


def test_gate_allows_a_clean_command() -> None:
    result = _run(_gate(), _bash("git status"))

    expect_equal((result.returncode, result.stdout, result.stderr), (ALLOWS, "", ""))


@pytest.mark.parametrize("stdin", ["", "  ", "{", "[]", "{}"])
def test_gate_fails_closed_when_it_cannot_decide(stdin: str) -> None:
    result = _run(_gate(), stdin)

    expect_equal(result.returncode, BLOCKS)
    expect_in("[hook-error] invoke_<purpose>", result.stderr)
    expect_in("To recover", result.stderr)


def test_gate_error_does_not_read_as_a_missing_script() -> None:
    # On Stop, exit 2 with this text on stderr does not block.
    logic = GATE_LOGIC.replace("command = ", 'open("absent"); command = ')
    result = _run(_gate(logic), _bash("ls"))

    expect_equal(result.returncode, BLOCKS)
    expect_in("FileNotFoundError", result.stderr)
    expect("no such file" not in result.stderr.lower(), result.stderr)


def test_gate_bypass_is_logged() -> None:
    result = _run(_gate(), _bash("git push --force"), **{"SKIP_<GATE>_GATE": "true"})

    expect_equal(result.returncode, ALLOWS)
    expect_in("[hook-bypass]", result.stderr)
    expect_in("SKIP_<GATE>_GATE", json.loads(result.stdout)["systemMessage"])


def _customization_example() -> str:
    return _python_block("docs/customization.md", "### Example hook")


@pytest.mark.parametrize(
    ("command", "code"),
    [
        ("git push --force", BLOCKS),
        ("git push -f", BLOCKS),
        ("git push", ALLOWS),
        ("rm -f old.log && git push", ALLOWS),
        ("rm -f old.log", ALLOWS),
    ],
)
def test_customization_example_blocks_a_force_push(command: str, code: int) -> None:
    result = _run(_customization_example(), _bash(command))

    expect_equal(result.returncode, code)
    expect(("Blocked" in result.stderr) == (code == BLOCKS), result.stderr)


@pytest.mark.parametrize(
    "stdin", ["", "{", "[]", "{}", '{"tool_name": "Bash", "tool_input": null}']
)
def test_customization_example_fails_closed(stdin: str) -> None:
    result = _run(_customization_example(), stdin)

    expect_equal(result.returncode, BLOCKS)
    expect_in("[hook-error]", result.stderr)
    expect_in("To recover, ask the user to set SKIP_FORCE_PUSH_GATE=true", result.stderr)


def test_customization_example_shows_its_bypass() -> None:
    skip = {"SKIP_FORCE_PUSH_GATE": "true"}
    result = _run(_customization_example(), _bash("git push --force"), **skip)

    expect_equal(result.returncode, ALLOWS)
    expect_in("SKIP_FORCE_PUSH_GATE", json.loads(result.stdout)["systemMessage"])


def _skill_template(logic: str) -> str:
    reference = "src/claude/skills/skillforge/references/script-integration-framework.md"
    template = _python_block(reference, "### Hook Script Template")
    return template.replace("    # Add validation logic here\n", f"    {logic}\n")


@pytest.mark.parametrize(
    ("stdin", "code"),
    [("", BLOCKS), ('{"tool_input": null}', BLOCKS), (_bash(""), BLOCKS), (_bash("ls"), ALLOWS)],
    ids=["empty", "null", "logic-raises", "valid"],
)
def test_skill_hook_template_blocks_when_its_check_raises(stdin: str, code: int) -> None:
    result = _run(_skill_template('tool_input["command"][0]'), stdin)

    expect_equal(result.returncode, code)
    for text in ("Blocked", "To recover"):
        expect((text in result.stderr) == (code == BLOCKS), result.stderr)


def test_skill_hook_template_shows_its_bypass() -> None:
    template = _skill_template('tool_input["command"][0]')
    result = _run(template, "", **{"SKIP_<GATE>_GATE": "true"})

    expect_equal(result.returncode, ALLOWS)
    expect_in("SKIP_<GATE>_GATE", json.loads(result.stdout)["systemMessage"])
