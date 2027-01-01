"""The skill frontmatter validator accepts the tool rules Claude Code documents.

Source: https://code.claude.com/docs/en/permissions, read 2026-12-31.
"""

from __future__ import annotations

from scripts.validation.skill_frontmatter import validate_allowed_tools
from tests.lib.expectations import expect_equal


def test_tools_with_documented_permission_rules() -> None:
    tools = ["PowerShell", "PowerShell(Get-ChildItem)", "Agent(Explore)", "Monitor", "Skill"]
    expect_equal(validate_allowed_tools(tools), [])
    expect_equal(validate_allowed_tools(" ".join(tools)), [])
