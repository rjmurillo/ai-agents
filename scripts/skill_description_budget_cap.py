"""Per-skill description cap for `skill_description_budget.py`.

A description may hold at most `description_cap.max_chars` chars. Descriptions
that were over the cap when it landed are grandfathered by fingerprint: an
over-cap description passes only while its text is unchanged. A new skill, or an
edit to a grandfathered description, must land within the cap. Each root also
has a ceiling on its count of over-cap descriptions. Only the owner approves a new
grandfather entry; `--tighten` removes spent entries and lowers the ceilings.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from scripts.skill_description_budget_fields import (
    BudgetFileError,
    is_positive_int,
    is_text,
    require_object,
)

LOCAL_COMMAND = (
    "uv run python scripts/skill_description_budget.py "
    "--budget-file scripts/skill_description_budget.json"
)
REBUILD_COMMAND = "uv run python build/scripts/build_all.py"
# Named violations printed per root; the pre-PR gate shows 40 lines of output.
_VIOLATIONS_SHOWN = 10
EDIT_HINT = (
    "Edit templates/skills/<name>.SKILL.md.tmpl, then run "
    f"`{REBUILD_COMMAND}`. A SKILL.md is generated: never edit it by hand."
)


class Described(Protocol):
    """What the cap and the listing checks need from a measured skill."""

    @property
    def name(self) -> str: ...

    @property
    def chars(self) -> int: ...

    @property
    def fingerprint(self) -> str: ...


@dataclass(frozen=True)
class DescriptionCap:
    """Per-skill description cap. `grandfathered` maps a skill name to the
    fingerprint of the over-cap description it had when the cap landed."""

    max_chars: int
    grandfathered: dict[str, str]


def parse_description_cap(entry: object) -> DescriptionCap:
    where = "description_cap"
    fields = require_object(where, entry)
    max_chars = fields.get("max_chars")
    if not isinstance(max_chars, int) or not is_positive_int(max_chars):
        raise BudgetFileError(f"{where} needs a positive integer 'max_chars'")
    grandfathered = fields.get("grandfathered", {})
    if not isinstance(grandfathered, dict):
        raise BudgetFileError(f"{where} 'grandfathered' must be an object")
    for name, recorded in grandfathered.items():
        if not is_text(name) or not is_text(recorded):
            raise BudgetFileError(
                f"{where} 'grandfathered' maps a skill name to a fingerprint string; "
                f"bad entry {name!r}"
            )
    return DescriptionCap(max_chars=max_chars, grandfathered=dict(grandfathered))


def fingerprint(description: str) -> str:
    """Identity of a description's exact text, for the grandfather map."""
    return hashlib.sha256(description.encode("utf-8")).hexdigest()[:16]


@dataclass(frozen=True)
class CapViolation:
    """An over-cap description that is not grandfathered."""

    name: str
    chars: int
    edited: bool


@dataclass(frozen=True)
class CapResult:
    """One root measured against the description cap."""

    max_chars: int
    over_cap: int
    ceiling: int | None
    violations: tuple[CapViolation, ...]
    grandfathered_in_use: frozenset[str]

    @property
    def over_ceiling(self) -> bool:
        return self.ceiling is not None and self.over_cap > self.ceiling

    @property
    def passed(self) -> bool:
        return not self.violations and not self.over_ceiling


def check_description_cap(
    skills: Iterable[Described], cap: DescriptionCap, ceiling: int | None
) -> CapResult:
    """Measure one root. A description of exactly `max_chars` chars is within the cap."""
    violations: list[CapViolation] = []
    in_use: set[str] = set()
    over_cap = 0
    for skill in skills:
        if skill.chars <= cap.max_chars:
            continue
        over_cap += 1
        recorded = cap.grandfathered.get(skill.name)
        if recorded == skill.fingerprint:
            in_use.add(skill.name)
        else:
            violations.append(CapViolation(skill.name, skill.chars, edited=recorded is not None))
    return CapResult(
        max_chars=cap.max_chars,
        over_cap=over_cap,
        ceiling=ceiling,
        violations=tuple(sorted(violations, key=lambda v: v.name)),
        grandfathered_in_use=frozenset(in_use),
    )


def cap_lines(result: CapResult | None) -> list[str]:
    """Human report for one root's cap check, with the fix when it fails."""
    if result is None:
        return []
    ceiling = "none" if result.ceiling is None else str(result.ceiling)
    lines = [
        f"  description cap {result.max_chars}: {result.over_cap} over cap "
        f"(grandfathered), ceiling {ceiling}"
    ]
    if result.passed:
        return lines
    named = len(result.violations)
    which = (
        "each named description"
        if named <= _VIOLATIONS_SHOWN
        else f"all {named} new or edited descriptions"
    )
    if result.violations:
        lines.append(
            f"  {len(result.violations)} description(s) over the {result.max_chars}-char cap "
            "are new or edited:"
        )
        for v in result.violations[:_VIOLATIONS_SHOWN]:
            why = (
                "edited: the text differs from the grandfathered description"
                if v.edited
                else "new: not in the grandfather map"
            )
            lines.append(
                f"    {v.name}: {v.chars} chars, {v.chars - result.max_chars} over ({why})"
            )
        hidden = len(result.violations) - _VIOLATIONS_SHOWN
        if hidden > 0:
            lines.append(f"    and {hidden} more: add `--output-format json` for the full list")
    if result.over_ceiling and result.ceiling is not None:
        above = result.over_cap - result.ceiling
        lines.append(
            f"  {result.over_cap} over-cap description(s) is {above} "
            f"above the ceiling of {result.ceiling}. The ceiling only goes down."
        )
        # Cutting the named ones may not reach the ceiling: the root also gained an
        # over-cap description that another root grandfathered (a copied skill).
        unnamed = above - named
        if unnamed > 0:
            more = f"{unnamed} of this root's other over-cap descriptions"
            which = f"{which} and {more}" if named else more
    lines.extend(
        [
            "  How to fix:",
            f"    1. Cut {which} to {result.max_chars} chars or fewer. {EDIT_HINT}",
            f"    2. Check before you push: `{LOCAL_COMMAND}`",
            "    Never add to `description_cap.grandfathered`, raise a ceiling, "
            "or raise `max_chars`.",
        ]
    )
    return lines


def cap_to_json(result: CapResult) -> dict[str, object]:
    return {
        "max_chars": result.max_chars,
        "over_cap": result.over_cap,
        "max_over_cap_descriptions": result.ceiling,
        "within_cap": result.passed,
        "violations": [
            {
                "name": v.name,
                "chars": v.chars,
                "over_by": v.chars - result.max_chars,
                "reason": "edited" if v.edited else "new",
            }
            for v in result.violations
        ],
    }


def stale_grandfathered(cap: DescriptionCap, results: Iterable[CapResult]) -> list[str]:
    """Grandfather entries no root still needs: the skill is gone, or now passes on its own."""
    in_use: set[str] = set()
    for result in results:
        in_use |= result.grandfathered_in_use
    return sorted(set(cap.grandfathered) - in_use)


def stale_note(cap: DescriptionCap | None, results: Iterable[CapResult]) -> str | None:
    """One line naming the spent grandfather entries, or None when every entry is in use."""
    stale = stale_grandfathered(cap, results) if cap is not None else []
    if not stale:
        return None
    return (
        f"note: {len(stale)} grandfather entr(ies) no longer needed (skill gone, or now "
        f"within the cap): {', '.join(stale)}. Remove with `{LOCAL_COMMAND} --tighten`."
    )


def unlinked_skills(roots: Iterable[Path]) -> list[str]:
    """Plain files directly under a skill root.

    A root holds one directory per skill and nothing else. With `core.symlinks`
    off, Git checks a linked skill out as a plain file, so the root measures
    short and a rewrite from that count would lower a ceiling too far.
    """
    return sorted(str(entry) for root in roots for entry in root.iterdir() if entry.is_file())


def tighten_file(path: Path, cap: DescriptionCap, results: dict[str, CapResult]) -> int:
    """Rewrite the budget file: drop spent grandfather entries, lower over-cap ceilings.

    Returns the number of entries removed. Never adds an entry and never raises a
    ceiling. The caller refuses a tree that fails a check before it calls this.
    """
    stale = stale_grandfathered(cap, results.values())
    data = json.loads(path.read_text(encoding="utf-8"))
    entries = data["description_cap"].get("grandfathered", {})
    for name in stale:
        entries.pop(name, None)
    for root, result in results.items():
        limits = data["roots"][root]
        if limits.get("max_over_cap_descriptions", result.over_cap) > result.over_cap:
            limits["max_over_cap_descriptions"] = result.over_cap
    text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    path.write_text(text, encoding="utf-8", newline="\n")
    return len(stale)
