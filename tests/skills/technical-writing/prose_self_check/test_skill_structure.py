"""Structural tests for the prose self-check procedure (issue #2728, Option A).

The `prose-self-check` skill folded into `technical-writing` on 2026-12-08
(ADR-131). Its procedure lives in `technical-writing/references/prose-self-check.md`.
Pin the contract the procedure must honor:

- The reference exists, carries no frontmatter, and names its owner skill.
- The reference stays under the 500-line ceiling
  (.claude/skills/skillforge/references/skill-development-conventions.md).
- The `technical-writing` description carries the prose self-check trigger.
- The skill encodes all four audit layers (lexical, structural, distributional,
  semantic).
- DRY: the skill references voice.md as the banned-word source of truth and does
  NOT re-encode the banned vocabulary list.
- The skill body carries no em-dash or en-dash (universal.md MUST NOT 4).
- The copilot mirror of the reference is byte-identical to the canonical one.

Tests follow Arrange/Act/Assert, one behavior per test.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

SKILL_DIR = Path(__file__).resolve().parents[4] / ".claude" / "skills" / "technical-writing"
SKILL_MD = SKILL_DIR / "references" / "prose-self-check.md"
OWNER_SKILL_MD = SKILL_DIR / "SKILL.md"


# Tree markers built from segments so no single literal hard-codes an upstream
# runtime path (issue #2050 vendor-portability ratchet). The build mirrors this
# whole skill tree into the copilot tree, so the file runs from two locations;
# resolving the repo root by marker keeps the mirror-identity check correct from
# either tree.
_DOT = "."
_CLAUDE_DIR_NAME = _DOT + "claude"
_RULES_DIR_NAME = "rules"
_SKILLS_DIR_NAME = "skills"
_SKILL_NAME = "technical-writing"
_SKILL_FILE = "references/prose-self-check.md"
_VOICE_RULE = "voice.md"
_COPILOT_SEGMENTS = ("src", "copilot-cli", _SKILLS_DIR_NAME)


def _find_repo_root(start: Path) -> Path | None:
    """Walk up until a directory holds both canonical and copilot skill trees."""
    for parent in [start, *start.parents]:
        canonical = parent / _CLAUDE_DIR_NAME / _SKILLS_DIR_NAME
        copilot = parent.joinpath(*_COPILOT_SEGMENTS)
        if canonical.is_dir() and copilot.is_dir():
            return parent
    return None


REPO_ROOT = _find_repo_root(SKILL_DIR)
CANONICAL_SKILL_MD = (
    REPO_ROOT / _CLAUDE_DIR_NAME / _SKILLS_DIR_NAME / _SKILL_NAME / _SKILL_FILE
    if REPO_ROOT
    else None
)
COPILOT_MIRROR = (
    REPO_ROOT.joinpath(*_COPILOT_SEGMENTS, _SKILL_NAME, _SKILL_FILE) if REPO_ROOT else None
)
VOICE_MD = REPO_ROOT / _CLAUDE_DIR_NAME / _RULES_DIR_NAME / _VOICE_RULE if REPO_ROOT else None

_FRONTMATTER = re.compile(r"(?s)\A---\r?\n(.*?)\r?\n---\r?\n")
_EM_DASH = chr(0x2014)
_EN_DASH = chr(0x2013)


def _read_skill() -> str:
    return SKILL_MD.read_text(encoding="utf-8")


def _owner_frontmatter_block() -> str:
    match = _FRONTMATTER.search(OWNER_SKILL_MD.read_text(encoding="utf-8"))
    assert match is not None, "technical-writing SKILL.md must open with a --- frontmatter block"
    return match.group(1)


def _canonical_banned_words() -> tuple[str, ...]:
    assert VOICE_MD is not None and VOICE_MD.is_file(), f"missing voice rule at {VOICE_MD}"
    text = VOICE_MD.read_text(encoding="utf-8")
    _, section = text.split("## Banned Vocabulary", 1)
    section = section.split("\n## ", 1)[0]
    words = tuple(match.lower() for match in re.findall(r"`([a-z][a-z-]+)`", section))
    assert words, "voice.md banned-vocabulary section must expose backticked words"
    return words


def _low_signal_banned_examples(canonical_words: set[str]) -> set[str]:
    body = _read_skill()
    match = re.search(r"Low-signal.*?(?=\n\n|$)", body, re.DOTALL)
    assert match is not None, "SKILL.md must name its low-signal examples"
    return {
        token.strip().lower()
        for token in re.findall(r"`([^`]+)`", match.group(0))
        if token.strip().lower() in canonical_words
    }


def _backticked_banned_words() -> list[str]:
    canonical_words = set(_canonical_banned_words())
    return [
        token.strip().lower()
        for token in re.findall(r"`([^`]+)`", _read_skill())
        if token.strip().lower() in canonical_words
    ]


def test_skill_md_exists() -> None:
    # Arrange / Act / Assert
    assert SKILL_MD.is_file(), f"missing procedure reference at {SKILL_MD}"


def test_reference_has_no_frontmatter_and_names_its_owner() -> None:
    # Arrange
    body = _read_skill()

    # Act / Assert: a reference file is not a skill, so it carries no frontmatter.
    assert _FRONTMATTER.search(body) is None, "the reference must not carry skill frontmatter"
    assert "The `technical-writing` skill owns this procedure" in body


def test_skill_under_size_ceiling() -> None:
    # Arrange
    line_count = len(_read_skill().splitlines())

    # Act / Assert
    assert line_count <= 500, f"SKILL.md is {line_count} lines, ceiling is 500"


def test_owner_description_carries_the_prose_check_trigger() -> None:
    # Arrange
    block = _owner_frontmatter_block()
    description = next((line for line in block.splitlines() if line.startswith("description:")), "")

    # Act / Assert
    assert "prose self-check" in description, (
        f"technical-writing description lost the prose self-check trigger: {description!r}"
    )


@pytest.mark.parametrize(
    "layer",
    ["Lexical", "Structural", "Distributional", "Semantic"],
)
def test_encodes_all_four_layers(layer: str) -> None:
    # Arrange
    body = _read_skill()

    # Act / Assert: the four-layer audit is the skill's core contract.
    assert layer in body, f"SKILL.md must encode the {layer} layer"


def test_references_voice_md_as_banned_word_source() -> None:
    # Arrange
    body = _read_skill()

    # Act / Assert: DRY. The banned list lives in voice.md; the skill points there.
    assert ".claude/rules/voice.md" in body, (
        "SKILL.md must reference voice.md as the banned-vocabulary source of truth"
    )


def test_does_not_copy_full_voice_banned_word_list() -> None:
    # Arrange: if SKILL.md copies the full canonical list once, each word appears
    # only once, so per-word checks are not enough. This aggregate check catches
    # the full-list fork directly.
    canonical_words = set(_canonical_banned_words())
    allowed_low_signal = _low_signal_banned_examples(canonical_words)
    found = set(_backticked_banned_words())

    # Act / Assert
    assert canonical_words - found, "SKILL.md must not copy the full voice.md banned list"
    assert not canonical_words <= found | allowed_low_signal, (
        "SKILL.md must not copy the full voice.md banned list plus low-signal examples"
    )


@pytest.mark.parametrize("word", _canonical_banned_words())
def test_does_not_reencode_banned_word_list(word: str) -> None:
    # Arrange: the banned words must NOT appear as a backtick-quoted enumeration
    # inside the skill body (that would fork the list from voice.md). The low-
    # signal examples the skill legitimately names are allowlisted below.
    allowed_low_signal = _low_signal_banned_examples(set(_canonical_banned_words()))
    if word in allowed_low_signal:
        pytest.skip(f"{word} is a named low-signal example, not a forked banned list")

    # Act / Assert: high-signal banned words must not be re-listed as backticked
    # banned-vocabulary entries. ("delve"/"tapestry"/"showcase" appear only as
    # explicit examples-of-voice.md-entries, which the next test guards.)
    forked = [token for token in _backticked_banned_words() if token == word]
    # Up to one mention as an illustrative example is acceptable; a list is not.
    assert len(forked) <= 1, (
        f"{word!r} appears {len(forked)} times in backticks; do not fork the "
        f"voice.md banned list into this skill"
    )


def test_no_em_or_en_dash_in_body() -> None:
    # Arrange
    body = _read_skill()

    # Act / Assert: universal.md MUST NOT 4. Skill prose carries no em/en dashes.
    assert _EM_DASH not in body, "SKILL.md must not contain em-dashes (U+2014)"
    assert _EN_DASH not in body, "SKILL.md must not contain en-dashes (U+2013)"


def test_distinguishes_from_style_enforcement() -> None:
    # Arrange
    body = _read_skill().lower()

    # Act / Assert: the skill must scope itself to prose and disclaim code style.
    assert "references/style-enforcement.md" in body, (
        "SKILL.md must name the test skill's style-enforcement reference "
        "to mark the prose-vs-code boundary"
    )


def test_copilot_mirror_is_byte_identical() -> None:
    # Arrange: dual-tree convention keeps the mirror in sync. Resolve both trees
    # from the repo root so the check is correct from either tree.
    if REPO_ROOT is None:
        pytest.skip("repo root not found (canonical + copilot trees absent)")
    assert CANONICAL_SKILL_MD is not None and CANONICAL_SKILL_MD.is_file(), (
        f"missing canonical SKILL.md at {CANONICAL_SKILL_MD}"
    )
    assert COPILOT_MIRROR is not None and COPILOT_MIRROR.is_file(), (
        f"missing copilot mirror at {COPILOT_MIRROR}"
    )

    # Act / Assert
    assert COPILOT_MIRROR.read_bytes() == CANONICAL_SKILL_MD.read_bytes(), (
        "copilot mirror SKILL.md must be byte-identical to the canonical SKILL.md"
    )
