"""Shared setup for the prose_lint.py detector and CLI tests.

Loads the shipped script once and names the module members, the voice rule,
and the banned-word sample that test_prose_lint.py and test_prose_lint_cli.py
both use.
"""

from __future__ import annotations

import sys
from pathlib import Path

TESTS_SKILLS_DIR = str(Path(__file__).resolve().parents[2])
if TESTS_SKILLS_DIR not in sys.path:
    sys.path.insert(0, TESTS_SKILLS_DIR)

from claude_skills_import import import_skill_script

mod = import_skill_script(".claude/skills/technical-writing/scripts/prose_lint.py")
lint_prose = mod.lint_prose
parse_banned_words = mod.parse_banned_words
discover_rules_file = mod.discover_rules_file
main = mod.main
scan_prose = mod.scan_prose
HIGH = mod.HIGH
INFO = mod.INFO

PROJECT_ROOT = Path(__file__).resolve().parents[4]
VOICE_RULE = PROJECT_ROOT / ".claude" / "rules" / "voice.md"

BANNED = {"delve", "robust", "comprehensive", "nuanced", "significant", "landscape"}


def kinds(text: str, banned: set[str] | None = None) -> list[str]:
    """Lint text with the sample banned words, or with banned when given.

    Returns:
        The kind of each finding, in report order.
    """
    return [f.kind for f in lint_prose(text, BANNED if banned is None else banned)]
