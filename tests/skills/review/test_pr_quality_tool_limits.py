#!/usr/bin/env python3
"""Pin the read-only tool limits of the pr-quality procedure.

`pr-quality` ran under a scoped `allowed-tools` list of five git commands. It now
runs under the `review` skill grant `Bash(*)`, so the limit lives in prose. These
tests fail when the prose or the commands it names drift apart.
"""

from __future__ import annotations

import re
from pathlib import Path

RESOURCE = (
    Path(__file__).resolve().parents[3]
    / "src"
    / "claude"
    / "skills"
    / "review"
    / "resources"
    / "pr-quality.md"
)

ALLOWED_GIT = (
    "git branch --show-current",
    "git rev-parse",
    "git merge-base",
    "git diff",
    "git ls-files",
)
OTHER_TOOLS = ("gh", "python", "python3", "uv", "curl", "bash", "sh", "rm", "mv")

_CODE_SPAN = re.compile(r"`([^`]+)`")


def _spans(text: str) -> list[str]:
    return [" ".join(span.split()) for span in _CODE_SPAN.findall(text)]


def disallowed_commands(text: str) -> list[str]:
    """Return code spans that start a git or other shell command outside the allowlist."""
    bad: list[str] = []
    for span in _spans(text):
        first = span.split(" ", 1)[0]
        if first == "git" and not span.startswith(ALLOWED_GIT):
            bad.append(span)
        elif first in OTHER_TOOLS:
            bad.append(span)
    return bad


def test_tool_limits_section_names_the_five_commands() -> None:
    text = RESOURCE.read_text(encoding="utf-8")
    section = text.split("## Tool limits", 1)[1].split("\n## ", 1)[0]
    flat = " ".join(section.split())
    assert "Make no other shell call." in flat
    for command in ALLOWED_GIT:
        assert f"`{command}`" in flat, command


def test_procedure_runs_only_allowed_commands() -> None:
    text = RESOURCE.read_text(encoding="utf-8")
    assert disallowed_commands(text) == []


def test_detector_flags_a_write_command() -> None:
    assert disallowed_commands("Run `git push origin main` now.") == ["git push origin main"]


def test_detector_flags_a_non_git_tool() -> None:
    assert disallowed_commands("Run `gh pr view 1`.") == ["gh pr view 1"]


def test_detector_accepts_each_allowed_command() -> None:
    text = " ".join(f"`{command} x`" for command in ALLOWED_GIT)
    assert disallowed_commands(text) == []
