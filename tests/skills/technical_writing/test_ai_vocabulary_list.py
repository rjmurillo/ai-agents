"""Contract tests for the versioned AI vocabulary list in technical-writing (issue #8083).

The prose-patterns reference carries a dated vocabulary list with a named review
cadence and a pinned source revision. These tests keep the version line, the
cadence, the era words the S8083 eval cases depend on, the four new reference
sections, and every template link into the reference from going missing.

The era words below are a manual mirror of words in the S8083-vocab,
S8083-vocab-control, and S8083-cluster fixtures. Change both together. The
frontmatter test covers every technical-writing eval case, not only the S8083
cases, because the host YAML reader drops any case it rejects.
"""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path

import pytest

from tests.require_support import require as _verify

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
FIRST_VERSION = date(2026, 12, 8)
QUARTER_MIN_DAYS = 80
QUARTER_MAX_DAYS = 100
NEW_SECTIONS = {"ai-vocabulary", "chatbot-residue", "sentence-rhythm", "clusters"}


def _slug(heading: str) -> str:
    return re.sub(r"[^a-z0-9 -]", "", heading.lower()).replace(" ", "-")


@pytest.fixture(scope="module")
def vocabulary_section() -> str:
    text = PATTERNS.read_text(encoding="utf-8")
    match = re.search(r"^## AI vocabulary\n(.*?)(?=^## )", text, flags=re.MULTILINE | re.DOTALL)
    _verify(match, "prose-patterns.md has no '## AI vocabulary' section")
    return match.group(1) if match else ""


def _date(section: str, label: str) -> date:
    match = re.search(rf"^{label}: (\d{{4}}-\d{{2}}-\d{{2}})\.", section, flags=re.MULTILINE)
    _verify(match, f"no '{label}: YYYY-MM-DD.' line in the AI vocabulary section")
    return date.fromisoformat(match.group(1)) if match else date.min


def test_list_carries_a_version_date(vocabulary_section: str) -> None:
    _verify(_date(vocabulary_section, "List version") >= FIRST_VERSION)


def test_list_names_a_review_cadence_and_next_review(vocabulary_section: str) -> None:
    _verify(re.search(r"^Review cadence: quarterly", vocabulary_section, flags=re.MULTILINE))
    gap = (
        _date(vocabulary_section, "Next review") - _date(vocabulary_section, "List version")
    ).days
    _verify(QUARTER_MIN_DAYS <= gap <= QUARTER_MAX_DAYS, f"next review is {gap} days out")


def test_list_pins_its_source_revision(vocabulary_section: str) -> None:
    _verify("oldid=1390338269" in vocabulary_section)


@pytest.mark.parametrize("word", ["showcas", "foster", "underscore", "multifaceted", "pivotal"])
def test_list_names_era_words_the_eval_cases_use(vocabulary_section: str, word: str) -> None:
    _verify(re.search(rf"\b{word}", vocabulary_section, flags=re.IGNORECASE), word)


def test_list_keeps_the_literal_use_carve_out(vocabulary_section: str) -> None:
    _verify(re.search(r"literal", vocabulary_section, flags=re.IGNORECASE))


def test_skill_anchors_into_prose_patterns_resolve() -> None:
    template = TEMPLATE.read_text(encoding="utf-8")
    anchors = set(re.findall(r"references/prose-patterns\.md#([a-z0-9-]+)", template))
    headings = re.findall(r"^## (.+)$", PATTERNS.read_text(encoding="utf-8"), flags=re.MULTILINE)
    slugs = {_slug(h) for h in headings}
    _verify(slugs >= NEW_SECTIONS, f"missing sections: {sorted(NEW_SECTIONS - slugs)}")
    _verify(anchors, "the template links no prose-patterns anchors")
    _verify(anchors <= slugs, f"unresolved anchors: {sorted(anchors - slugs)}")


@pytest.mark.parametrize("prompt", sorted(CASES.glob("*/prompt.md")), ids=lambda p: p.parent.name)
def test_case_frontmatter_has_no_triple_hyphen(prompt: Path) -> None:
    """A `---` in S8083-structure frontmatter made `claude plugin eval` drop that case."""
    text = prompt.read_text(encoding="utf-8")
    _verify(text.startswith("---\n"))
    frontmatter = text[4:].split("\n---\n", 1)[0]
    _verify("---" not in frontmatter, f"{prompt.parent.name}: triple hyphen in frontmatter")
