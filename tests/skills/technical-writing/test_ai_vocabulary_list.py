"""Contract tests for the versioned AI vocabulary list in technical-writing (issue #8083).

The prose-patterns reference carries a dated vocabulary list with a named review
cadence and a pinned source revision. These tests keep the version line, the
cadence, and the era words the S8083 eval cases depend on from going missing.
"""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
PATTERNS = (
    REPO_ROOT
    / "src"
    / "claude"
    / "skills"
    / "technical-writing"
    / "references"
    / "prose-patterns.md"
)
CASES = REPO_ROOT / "evals" / "skills" / "technical-writing"
TEMPLATE = REPO_ROOT / "templates" / "skills" / "technical-writing.SKILL.md.tmpl"


def _slug(heading: str) -> str:
    return re.sub(r"[^a-z0-9 -]", "", heading.lower()).replace(" ", "-")


def test_skill_anchors_into_prose_patterns_resolve() -> None:
    anchors = set(
        re.findall(
            r"references/prose-patterns\.md#([a-z0-9-]+)", TEMPLATE.read_text(encoding="utf-8")
        )
    )
    headings = re.findall(r"^## (.+)$", PATTERNS.read_text(encoding="utf-8"), flags=re.M)
    slugs = {_slug(h) for h in headings}
    assert {"ai-vocabulary", "chatbot-residue", "sentence-rhythm", "clusters"} <= slugs
    assert anchors, "the template links no prose-patterns anchors"
    assert anchors <= slugs, f"unresolved anchors: {sorted(anchors - slugs)}"


@pytest.fixture(scope="module")
def vocabulary_section() -> str:
    text = PATTERNS.read_text(encoding="utf-8")
    match = re.search(r"^## AI vocabulary\n(.*?)(?=^## )", text, flags=re.M | re.S)
    assert match, "prose-patterns.md has no '## AI vocabulary' section"
    return match.group(1)


def _date(section: str, label: str) -> date:
    match = re.search(rf"^{label}: (\d{{4}}-\d{{2}}-\d{{2}})\.", section, flags=re.M)
    assert match, f"no '{label}: YYYY-MM-DD.' line in the AI vocabulary section"
    return date.fromisoformat(match.group(1))


def test_list_carries_a_version_date(vocabulary_section: str) -> None:
    assert _date(vocabulary_section, "List version") >= date(2026, 12, 8)


def test_list_names_a_review_cadence_and_next_review(vocabulary_section: str) -> None:
    assert re.search(r"^Review cadence: quarterly", vocabulary_section, flags=re.M)
    version = _date(vocabulary_section, "List version")
    next_review = _date(vocabulary_section, "Next review")
    assert 80 <= (next_review - version).days <= 100


def test_list_pins_its_source_revision(vocabulary_section: str) -> None:
    assert "oldid=1390338269" in vocabulary_section


@pytest.mark.parametrize("word", ["showcas", "foster", "underscore", "multifaceted", "pivotal"])
def test_list_names_era_words_the_eval_cases_use(vocabulary_section: str, word: str) -> None:
    assert re.search(rf"\b{word}", vocabulary_section, flags=re.I)


def test_list_keeps_the_literal_use_carve_out(vocabulary_section: str) -> None:
    assert re.search(r"literal", vocabulary_section, flags=re.I)


@pytest.mark.parametrize("prompt", sorted(CASES.glob("*/prompt.md")), ids=lambda p: p.parent.name)
def test_case_frontmatter_has_no_triple_hyphen(prompt: Path) -> None:
    """The `claude plugin eval` YAML reader rejects a `---` inside frontmatter values."""
    text = prompt.read_text(encoding="utf-8")
    assert text.startswith("---\n")
    frontmatter = text[4:].split("\n---\n", 1)[0]
    assert "---" not in frontmatter
