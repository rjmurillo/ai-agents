"""Skill description measures for `skill_description_budget.py` (issue #2794).

Reads each `<root>/*/SKILL.md`, parses its frontmatter, and sums the description
sizes. `agent_description_budget.py` uses the same frontmatter parser and token
estimate.

Token estimate: chars / 4, rounded up. No tiktoken dependency: the instrument
runs in bare CI with only PyYAML installed.

ListingChars (PR #7871) is the sum over skills with a parseable description of
`93 + len(name) + len(description)`. 93 is the Copilot CLI per-entry markup cost
for `<location>project</location>` entries (PR #7871 evidence note, receipt C).
It is the Copilot entry cost only.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

import yaml

from scripts.hook_utilities.frontmatter_block import load_frontmatter
from scripts.skill_description_budget_cap import fingerprint

CHARS_PER_TOKEN = 4

# Copilot CLI per-entry markup cost for `<location>project</location>` entries.
COPILOT_ENTRY_MARKUP_CHARS = 93


def estimate_tokens(chars: int) -> int:
    """Estimate tokens from a character count (4 chars/token, rounded up)."""
    return math.ceil(chars / CHARS_PER_TOKEN)


def extract_frontmatter(text: str) -> dict[str, object] | None:
    """Parse the leading `---`-fenced YAML frontmatter block of a SKILL.md.

    Returns the parsed mapping, or None when the file has no frontmatter or the
    block does not parse to a mapping. A malformed block is a skip, not a crash:
    the instrument degrades gracefully over a corpus it does not control.

    Uses `scripts/hook_utilities/frontmatter_block.py`, the one shared parser.
    Duplicate keys are last-one-wins, as with `yaml.safe_load`.
    """
    return load_frontmatter(text, yaml, allow_duplicate_keys=True)


@dataclass(frozen=True)
class SkillDescription:
    """One skill's description footprint."""

    name: str
    chars: int
    fingerprint: str = ""

    @property
    def tokens(self) -> int:
        return estimate_tokens(self.chars)

    @property
    def listing_chars(self) -> int:
        """Copilot CLI entry size: markup cost + name + description."""
        return COPILOT_ENTRY_MARKUP_CHARS + len(self.name) + self.chars


def measure_skill(skill_md: Path) -> SkillDescription | None:
    """Measure one SKILL.md. None when it has no usable `description`.

    The skill name comes from the frontmatter `name` when present, else the
    skill directory name, so a skill with a malformed `name` still reports under
    a stable key.
    """
    try:
        text = skill_md.read_text(encoding="utf-8")
    except OSError:
        return None
    frontmatter = extract_frontmatter(text)
    if frontmatter is None:
        return None
    description = frontmatter.get("description")
    if not isinstance(description, str) or not description:
        return None
    name = frontmatter.get("name")
    name_str = name if isinstance(name, str) and name else skill_md.parent.name
    return SkillDescription(
        name=name_str, chars=len(description), fingerprint=fingerprint(description)
    )


@dataclass
class BudgetReport:
    """Aggregate footprint across the skill corpus."""

    skills: list[SkillDescription]
    skills_without_description: int
    undescribed: tuple[str, ...] = ()  # directory names of the skills counted above

    @property
    def count(self) -> int:
        return len(self.skills)

    @property
    def total_chars(self) -> int:
        return sum(s.chars for s in self.skills)

    @property
    def total_tokens(self) -> int:
        return estimate_tokens(self.total_chars)

    @property
    def listing_chars(self) -> int:
        return sum(s.listing_chars for s in self.skills)

    def top(self, n: int) -> list[SkillDescription]:
        return sorted(self.skills, key=lambda s: (-s.chars, s.name))[:n]

    def fit_count(self, budget_chars: int) -> int:
        """Skills keeping a full entry under the name-order, first-miss-stop model.

        Entries are added in name order. The first entry that would push the
        running total past `budget_chars` stops the count, so a later, smaller
        entry is never counted. An entry that lands exactly on the budget fits.
        """
        used = 0
        fitted = 0
        for skill in sorted(self.skills, key=lambda s: s.name):
            used += skill.listing_chars
            if used > budget_chars:
                break
            fitted += 1
        return fitted


def measure_corpus(root: Path) -> BudgetReport:
    """Measure every `<root>/*/SKILL.md`. Sorted, deterministic output."""
    skills: list[SkillDescription] = []
    without: list[str] = []
    for skill_md in sorted(root.glob("*/SKILL.md")):
        measured = measure_skill(skill_md)
        if measured is None:
            without.append(skill_md.parent.name)
        else:
            skills.append(measured)
    return BudgetReport(skills, skills_without_description=len(without), undescribed=tuple(without))


def to_json(report: BudgetReport, *, top: int) -> dict[str, object]:
    return {
        "skills": report.count,
        "skills_without_description": report.skills_without_description,
        "total_chars": report.total_chars,
        "total_tokens_est": report.total_tokens,
        "chars_per_token": CHARS_PER_TOKEN,
        "top": [
            {"name": s.name, "chars": s.chars, "tokens_est": s.tokens} for s in report.top(top)
        ],
    }


def to_human(report: BudgetReport, *, top: int) -> str:
    lines = [
        f"Skill description budget: {report.count} skill(s), "
        f"{report.total_chars} chars (~{report.total_tokens} est. tokens "
        f"at {CHARS_PER_TOKEN} chars/token)",
    ]
    if report.skills_without_description:
        lines.append(
            f"  {report.skills_without_description} skill(s) had no parseable description (skipped)"
        )
    if report.skills:
        lines.append(f"Top {min(top, report.count)} by description length:")
        for s in report.top(top):
            lines.append(f"  {s.chars:>5} chars (~{s.tokens:>4} tok)  {s.name}")
    return "\n".join(lines)
