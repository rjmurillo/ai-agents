"""Tests for SkillForge frontmatter property allowlist (_constants).

Guards the set of allowed SKILL.md frontmatter properties. Regression for the
case where a user-invocable command-skill (e.g. /review) declares the standard
Claude Code ``argument-hint`` field and the validator rejected it as an
unexpected property. Refs #2302.
"""

from __future__ import annotations

import sys
from pathlib import Path

from scripts.validation import hook_contracts
from tests.lib.expectations import expect_equal

_SCRIPT_DIR = Path(__file__).resolve().parents[3] / ".claude" / "skills" / "skillforge" / "scripts"
# skillforge/scripts holds a frontmatter.py that shadows the PyPI package, so
# restore sys.path once the import is done.
_SAVED_SYS_PATH = list(sys.path)
sys.path.insert(0, str(_SCRIPT_DIR))
import _constants

sys.path[:] = _SAVED_SYS_PATH

ALLOWED_PROPERTIES = _constants.ALLOWED_PROPERTIES
OPTIONAL_PROPERTIES = _constants.OPTIONAL_PROPERTIES


class TestAllowedProperties:
    def test_argument_hint_is_allowed(self) -> None:
        # Standard Claude Code slash-command field; command-skills declare it.
        assert "argument-hint" in ALLOWED_PROPERTIES

    def test_argument_hint_is_optional_not_required(self) -> None:
        assert "argument-hint" in OPTIONAL_PROPERTIES

    def test_core_required_fields_still_allowed(self) -> None:
        # Adding a field must not drop existing ones.
        for field in ("name", "description", "user-invocable", "version"):
            assert field in ALLOWED_PROPERTIES


def test_upload_fields_are_the_six_the_skills_page_lists() -> None:
    expected = {"name", "description", "license", "compatibility", "metadata", "allowed-tools"}
    expect_equal(_constants.UPLOAD_PROPERTIES, expected)


def test_every_upload_field_is_allowed() -> None:
    expect_equal(_constants.UPLOAD_PROPERTIES - ALLOWED_PROPERTIES, set())


def test_events_match_the_repository_hook_contract() -> None:
    # The bundled set ships to consumers, so it is a copy. Keep it equal to the
    # set that hook_contracts.py reads from the Claude Code hooks page.
    expect_equal(_constants.VALID_HOOK_EVENTS, hook_contracts.ALL_HOOK_TYPES)


def test_handler_types_are_the_five_the_hooks_page_lists() -> None:
    expect_equal(_constants.VALID_HOOK_TYPES, {"command", "http", "mcp_tool", "prompt", "agent"})
