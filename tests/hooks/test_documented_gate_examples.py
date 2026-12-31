"""The hook examples in the contributor docs block the way Claude Code documents.

Exit 2 blocks and exit 1 does not: https://code.claude.com/docs/en/hooks, read 2026-12-31.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
GATE_LOGIC = """
import json, os, sys

def find_violation(hook_input):
    command = hook_input["tool_input"]["command"]
    return "no force push" if "--force" in command else None
"""


def _python_block(doc: str, heading: str) -> str:
    """Return the first Python block under a heading."""
    section = (REPO_ROOT / doc).read_text(encoding="utf-8").split(f"\n{heading}\n", 1)[1]
    match = re.search(r"```python\n(.*?)```", section, re.S)
    assert match, f"no Python block under {heading!r} in {doc}"
    return match.group(1)


def _run(code: str, stdin: str, **env: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-I", "-c", code],
        input=stdin,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env={**os.environ, **env},
        check=False,
    )


def _bash(command: str) -> str:
    return json.dumps({"tool_name": "Bash", "tool_input": {"command": command}})


def _gate() -> str:
    block = _python_block("CONTRIBUTING.md", "#### Blocking gates")
    return f"{GATE_LOGIC}\n{block}\nsys.exit(main())\n"


def test_gate_denies_with_exit_2_and_a_reason() -> None:
    result = _run(_gate(), _bash("git push --force"))

    assert result.returncode == 2
    assert "Blocked: no force push" in result.stderr


def test_gate_allows_a_clean_command() -> None:
    result = _run(_gate(), _bash("git status"))

    assert (result.returncode, result.stdout, result.stderr) == (0, "", "")


@pytest.mark.parametrize("stdin", ["", "  ", "{", "[]", "{}"])
def test_gate_fails_closed_when_it_cannot_decide(stdin: str) -> None:
    result = _run(_gate(), stdin)

    assert result.returncode == 2
    assert "[hook-error] invoke_<purpose>" in result.stderr
    assert "To recover" in result.stderr


def test_gate_bypass_is_logged() -> None:
    result = _run(_gate(), _bash("git push --force"), **{"SKIP_<GATE>_GATE": "true"})

    assert result.returncode == 0
    assert "[hook-bypass]" in result.stderr


@pytest.mark.parametrize(("command", "code"), [("gh pr list", 2), ("git status", 0)])
def test_customization_example_blocks_raw_gh(command: str, code: int) -> None:
    result = _run(_python_block("docs/customization.md", "### Example hook"), _bash(command))

    assert result.returncode == code
    assert ("Blocked" in result.stderr) is (code == 2)
