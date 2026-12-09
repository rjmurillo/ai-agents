"""Tests for SkillForge discover_skills.py keyword extraction.

The purpose and description label used to match inside a hyphenated word, so
"general-purpose" in a body table harvested the rest of the row as keywords.
That gave ai-agents-portability-campaign the keyword "docs", and triage then
read "create a skill for docs social hook" as a covered topic once the
technical-writing fold (ADR-131, 2026-12-08) let that skill into the top five.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any

from tests.require_support import require

# Any value a test checks.
_Value = Any


def _verify(condition: _Value, message: str) -> None:
    """Fail the test with message unless condition is truthy.

    Args:
        condition: The value that must be truthy.
        message: The failure text.
    """
    require(condition, message)


# src/claude/skills/<name>/scripts is the hand-maintained source (ADR-119).
_SCRIPT = (
    Path(__file__).resolve().parents[3]
    / "src"
    / "claude"
    / "skills"
    / "skillforge"
    / "scripts"
    / "discover_skills.py"
)


def _load_module():
    spec = importlib.util.spec_from_file_location("skillforge_discover_skills_kw", _SCRIPT)
    _verify(spec is not None, f"cannot load {_SCRIPT}")
    _verify(spec.loader is not None, f"no loader for {_SCRIPT}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


ds = _load_module()


def test_hyphenated_purpose_in_body_prose_is_not_a_label() -> None:
    content = "| Depending on general-purpose subagent events | Current docs say neither |\n"

    keywords = ds.extract_keywords(content, "sample-skill")

    for word in ("docs", "current", "subagent"):
        _verify(word not in keywords, f"{word!r} harvested from body prose")


def test_word_inside_description_label_is_not_a_label() -> None:
    keywords = ds.extract_keywords("See the nondescription field: zebra quartz\n", "sample")

    _verify("zebra" not in keywords, "a word inside nondescription matched the label")


def test_purpose_and_description_labels_still_yield_keywords() -> None:
    content = 'description: "Port hooks across hosts"\n## Purpose: migrate events safely\n'

    keywords = ds.extract_keywords(content, "sample-skill")

    found = set(keywords)
    for expected in (
        {"port", "hooks", "across", "hosts"},
        {"migrate", "events", "safely"},
        {"sample-skill", "sample", "skill"},
    ):
        _verify(expected <= found, f"missing keywords: {sorted(expected - found)}")
