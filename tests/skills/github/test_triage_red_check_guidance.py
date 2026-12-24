"""The guidance of triage_red_check.py names commands that work (issue #7851).

Agents follow the guidance verbatim, so it must not name raw gh, a flag the
script does not have, or a rerun that skips a cancelled run.
"""

from __future__ import annotations

import re

import pytest

from tests.lib.expectations import expect, expect_equal
from tests.skills.claude_skills_import import PROJECT_ROOT, import_skill_script

_SKILLS_DIR = PROJECT_ROOT / ".claude" / "skills"
_mod = import_skill_script(
    ".claude/skills/github/scripts/pr/triage_red_check.py", "triage_red_check_guidance_copy"
)
_GUIDANCE = vars(_mod)["_GUIDANCE"]
_RAW_GH = re.compile(r"(?<![\w-])gh\s+[a-z]")
_GUIDED_COMMAND = re.compile(r"`(\w+\.py) ([^`]+)`")
_REFERENCE_DOCS = (
    "github/references/script-catalog.md",
    "pr/references/gates.md",
    "pr/references/pr-autofix.md",
)


@pytest.mark.parametrize("verdict", sorted(_GUIDANCE))
def test_guidance_names_no_raw_gh_command(verdict: str) -> None:
    expect_equal(_RAW_GH.findall(_GUIDANCE[verdict]), [])


@pytest.mark.parametrize(
    ("text", "is_command"),
    [
        ("read it with `gh run view <run-id>`", True),
        ("gh api repos/o/r", True),
        ("walk through the log, then a high run count", False),
    ],
)
def test_raw_gh_pattern_separates_commands_from_prose(text: str, is_command: bool) -> None:
    expect_equal(bool(_RAW_GH.search(text)), is_command)


@pytest.mark.parametrize("verdict", ["PR_ONLY", "CANCELLED_ON_MAIN"])
def test_guided_flags_exist_on_the_named_script(verdict: str) -> None:
    commands = _GUIDED_COMMAND.findall(_GUIDANCE[verdict])
    expect(bool(commands), f"{verdict} names no script command")
    for script, arguments in commands:
        source = (_SKILLS_DIR / "github/scripts/pr" / script).read_text(encoding="utf-8")
        flags = re.findall(r"--[a-z-]+", arguments)
        expect(bool(flags), f"{script} has no flag in {arguments!r}")
        expect_equal([flag for flag in flags if f'"{flag}"' not in source], [])


@pytest.mark.parametrize("doc", _REFERENCE_DOCS)
def test_reference_docs_give_no_dead_end_command(doc: str) -> None:
    text = (_SKILLS_DIR / doc).read_text(encoding="utf-8")
    expect_equal(re.findall(r"(?<![\w-])gh run (?:view|rerun)[^\n]*", text), [])
    reruns = re.findall(r"rerun_failed_jobs\.py --run-id[^`\n]*", text)
    expect_equal([command for command in reruns if "--job-id" not in command], [])
