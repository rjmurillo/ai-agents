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

_SCRIPT_DIR = Path(__file__).resolve().parents[3] / ".claude" / "skills" / "skillforge" / "scripts"
# skillforge/scripts holds a frontmatter.py that shadows the PyPI package, so
# restore sys.path once the import is done.
_SAVED_SYS_PATH = list(sys.path)
sys.path.insert(0, str(_SCRIPT_DIR))
from _constants import (
    ALLOWED_PROPERTIES,
    OPTIONAL_PROPERTIES,
    UPLOAD_PROPERTIES,
    VALID_HOOK_EVENTS,
    VALID_HOOK_TYPES,
)

sys.path[:] = _SAVED_SYS_PATH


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


class TestUploadProperties:
    def test_upload_fields_are_the_six_the_skills_page_lists(self) -> None:
        assert UPLOAD_PROPERTIES == {
            "name",
            "description",
            "license",
            "compatibility",
            "metadata",
            "allowed-tools",
        }

    def test_every_upload_field_is_allowed(self) -> None:
        assert UPLOAD_PROPERTIES <= ALLOWED_PROPERTIES


class TestHookNames:
    def test_events_match_the_repository_hook_contract(self) -> None:
        # The bundled set ships to consumers, so it is a copy. Keep it equal to the
        # set that hook_contracts.py reads from the Claude Code hooks page.
        assert VALID_HOOK_EVENTS == hook_contracts.ALL_HOOK_TYPES

    def test_handler_types_are_the_five_the_hooks_page_lists(self) -> None:
        assert VALID_HOOK_TYPES == {"command", "http", "mcp_tool", "prompt", "agent"}
