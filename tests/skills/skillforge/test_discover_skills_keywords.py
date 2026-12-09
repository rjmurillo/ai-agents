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
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


ds = _load_module()


def test_hyphenated_purpose_in_body_prose_is_not_a_label() -> None:
    content = "| Depending on general-purpose subagent events | Current docs say neither |\n"

    keywords = ds.extract_keywords(content, "sample-skill")

    assert "docs" not in keywords
    assert "current" not in keywords
    assert "subagent" not in keywords


def test_word_inside_description_label_is_not_a_label() -> None:
    keywords = ds.extract_keywords("See the nondescription field: zebra quartz\n", "sample")

    assert "zebra" not in keywords


def test_purpose_and_description_labels_still_yield_keywords() -> None:
    content = 'description: "Port hooks across hosts"\n## Purpose: migrate events safely\n'

    keywords = ds.extract_keywords(content, "sample-skill")

    assert {"port", "hooks", "across", "hosts"} <= set(keywords)
    assert {"migrate", "events", "safely"} <= set(keywords)
    assert {"sample-skill", "sample", "skill"} <= set(keywords)
