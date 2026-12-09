"""SkillForge and research must not claim the same context trigger phrases.

Issue #5944: skillforge and context-optimizer listed the same five phrases, so
the router picked either skill for the same request. Context-optimizer owned
them after that fix. ADR-131 Amendment 2026-12-08 folded context-optimizer
into research, so research owns the context optimization triggers now, and
skillforge's Do NOT use clause sends them there. The checks run on every
rendered copy so a template or mirror regression fails here.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[3]

# The research description carries the two placement triggers; the full set of
# five lives in its Context procedures table.
RESEARCH_DESCRIPTION_TRIGGERS = ("skill placement", "compress markdown")
CONTEXT_OPTIMIZER_TRIGGERS = (
    "analyze skill placement",
    "compress markdown",
    "optimize context",
    "extract and index",
    "audit always-on rules",
)
SKILL_PAIR_COPIES = (
    (
        "templates/skills/skillforge.SKILL.md.tmpl",
        "templates/skills/research.SKILL.md.tmpl",
    ),
    (".claude/skills/skillforge/SKILL.md", ".claude/skills/research/SKILL.md"),
    ("src/claude/skills/skillforge/SKILL.md", "src/claude/skills/research/SKILL.md"),
    (
        "src/copilot-cli/skills/skillforge/SKILL.md",
        "src/copilot-cli/skills/research/SKILL.md",
    ),
)
# One redirect concept per trigger phrase, worded so no phrase appears verbatim.
REDIRECT_CONCEPTS = ("placement", "compression", "optimization", "indexing", "audits")
QUOTED_PHRASE_RE = re.compile(r'"([^"]+)"|`([^`]+)`')


def _text(relative_path: str) -> str:
    return (REPO_ROOT / relative_path).read_text(encoding="utf-8")


def _description(relative_path: str) -> str:
    """Return the parsed frontmatter ``description`` of a skill file."""
    return yaml.safe_load(_text(relative_path).split("---", 2)[1])["description"]


def _quoted(text: str) -> set[str]:
    return {a or b for a, b in QUOTED_PHRASE_RE.findall(text)}


@pytest.mark.parametrize(("skillforge_path", "research_path"), SKILL_PAIR_COPIES)
def test_research_alone_owns_the_context_trigger_phrases(
    skillforge_path: str, research_path: str
) -> None:
    """Each context trigger has one owner in every copy."""
    skillforge = _description(skillforge_path)
    research = _description(research_path)

    shared = _quoted(skillforge) & _quoted(research)
    assert not shared, f"{skillforge_path} and {research_path} share triggers: {sorted(shared)}"
    for trigger in RESEARCH_DESCRIPTION_TRIGGERS:
        assert trigger in research, f"{research_path} description lost {trigger!r}"
    for trigger in CONTEXT_OPTIMIZER_TRIGGERS:
        assert trigger not in skillforge.lower(), f"{skillforge_path} still claims {trigger!r}"


@pytest.mark.parametrize(("_skillforge_path", "research_path"), SKILL_PAIR_COPIES)
def test_research_body_lists_every_context_trigger(
    _skillforge_path: str, research_path: str
) -> None:
    """The Context procedures table keeps all five triggers routable."""
    _, heading, section = _text(research_path).partition("## Context procedures")
    assert heading, f"{research_path} has no Context procedures section"
    for trigger in CONTEXT_OPTIMIZER_TRIGGERS:
        assert f"`{trigger}`" in section, f"{research_path} body lost {trigger!r}"


@pytest.mark.parametrize(("skillforge_path", "_research_path"), SKILL_PAIR_COPIES)
def test_skillforge_redirects_context_work_to_research(
    skillforge_path: str, _research_path: str
) -> None:
    """Skillforge's Do NOT use clause names research and no retired skill."""
    skillforge = _description(skillforge_path)
    redirect = skillforge.split("Do NOT use", 1)[-1]

    assert "(use research)" in redirect, skillforge_path
    assert "context-optimizer" not in skillforge, skillforge_path


@pytest.mark.parametrize(("skillforge_path", "_research_path"), SKILL_PAIR_COPIES)
def test_skillforge_redirect_covers_every_moved_trigger(
    skillforge_path: str, _research_path: str
) -> None:
    """The redirect names a concept for each of the five moved triggers."""
    redirect = _description(skillforge_path).split("Do NOT use", 1)[-1]

    missing = [concept for concept in REDIRECT_CONCEPTS if concept not in redirect]
    assert not missing, f"{skillforge_path} redirect omits {missing}"
