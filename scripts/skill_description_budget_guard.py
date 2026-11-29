"""Per-skill description cap and Claude Code listing fit for `skill_description_budget.py`.

Two checks keep a skill description from being dropped by a host listing cap.

Description cap. A description may hold at most `description_cap.max_chars`
chars. Descriptions that were over the cap when it landed are grandfathered by
fingerprint: an over-cap description passes only while its text is unchanged. A
new skill, or an edit to a grandfathered description, must land within the cap.
Each root also has a ceiling on its count of over-cap descriptions. Nothing adds
to the grandfather map; `--tighten` removes spent entries and lowers the ceilings.

Claude Code listing. Claude Code caps the whole skill listing. Past the cap it
keeps each name and drops descriptions. One plugin entry costs
`entry_overhead_chars + len(name) + len(description)`: the line
`- <plugin>:<name>: <description>` plus its newline. The check is that every
entry fits in the cap share left after the other listing content and a margin.
It does not depend on listing order. The list of dropped names does: it models a
fresh install, where entries fill in name order and the first description that
does not fit ends the fill (measured, see the budget file).
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from scripts.skill_description_budget_config import ClaudeCodeListing, DescriptionCap

LOCAL_COMMAND = (
    "uv run python scripts/skill_description_budget.py "
    "--budget-file scripts/skill_description_budget.json"
)
REBUILD_COMMAND = "uv run python build/scripts/build_all.py"
EDIT_HINT = (
    "Shipped skills: edit templates/skills/<name>.SKILL.md.tmpl, then run "
    f"`{REBUILD_COMMAND}`. Repo-local skills: edit .claude/skills/<name>/SKILL.md."
)
FILL_MODEL = "fresh install: name order, first description that does not fit ends the fill"

# The ": " between an entry's name and its description. A dropped description
# takes the separator with it.
_SEPARATOR_CHARS = 2
_NAMES_PER_LINE = 8
_LARGEST_SHOWN = 5


class Described(Protocol):
    """What both checks need from a measured skill."""

    @property
    def name(self) -> str: ...

    @property
    def chars(self) -> int: ...

    @property
    def fingerprint(self) -> str: ...


def fingerprint(description: str) -> str:
    """Identity of a description's exact text, for the grandfather map."""
    return hashlib.sha256(description.encode("utf-8")).hexdigest()[:16]


# --- description cap -----------------------------------------------------------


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


def cap_lines(result: CapResult) -> list[str]:
    """Human report for one root's cap check, with the fix when it fails."""
    ceiling = "none" if result.ceiling is None else str(result.ceiling)
    lines = [
        f"  description cap {result.max_chars}: {result.over_cap} over cap "
        f"(grandfathered), ceiling {ceiling}"
    ]
    if result.passed:
        return lines
    if result.violations:
        lines.append(
            f"  {len(result.violations)} description(s) over the {result.max_chars}-char cap "
            "are new or edited:"
        )
        for v in result.violations:
            why = (
                "edited: the text differs from the grandfathered description"
                if v.edited
                else "new: not in the grandfather map"
            )
            lines.append(
                f"    {v.name}: {v.chars} chars, {v.chars - result.max_chars} over ({why})"
            )
    if result.over_ceiling and result.ceiling is not None:
        lines.append(
            f"  {result.over_cap} over-cap description(s) is {result.over_cap - result.ceiling} "
            f"above the ceiling of {result.ceiling}. The ceiling only goes down."
        )
    lines.extend(
        [
            "  How to fix:",
            f"    1. Cut each named description to {result.max_chars} chars or fewer. {EDIT_HINT}",
            f"    2. Check before you push: `{LOCAL_COMMAND}`",
            "    Never add to `description_cap.grandfathered` or raise a ceiling.",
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


def tighten(path: Path, stale: Iterable[str], over_cap_by_root: dict[str, int]) -> None:
    """Rewrite the budget file: drop spent grandfather entries, lower over-cap ceilings.

    Never adds an entry and never raises a ceiling.
    """
    data = json.loads(path.read_text(encoding="utf-8"))
    entries = data["description_cap"]["grandfathered"]
    for name in stale:
        entries.pop(name, None)
    for root, measured in over_cap_by_root.items():
        limits = data["roots"][root]
        if limits.get("max_over_cap_descriptions", measured) > measured:
            limits["max_over_cap_descriptions"] = measured
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


# --- Claude Code listing -------------------------------------------------------


@dataclass(frozen=True)
class ListingFit:
    """One root measured against the Claude Code listing budget."""

    listing: ClaudeCodeListing
    skills: int
    needed_chars: int
    dropped: tuple[str, ...]
    largest: tuple[tuple[str, int], ...]

    @property
    def delivered(self) -> int:
        """Descriptions delivered at the measured cap, before any margin."""
        return self.skills - len(self.dropped)

    @property
    def over_chars(self) -> int:
        return max(0, self.needed_chars - self.listing.budget_chars)

    @property
    def within_budget(self) -> bool:
        return self.over_chars == 0

    @property
    def passed(self) -> bool:
        return self.within_budget or not self.listing.enforce


def claude_code_fit(skills: Sequence[Described], listing: ClaudeCodeListing) -> ListingFit:
    """Measure a root. An entry set that lands exactly on the budget fits."""
    ordered = sorted(skills, key=lambda s: s.name)
    name_only = sum(listing.entry_overhead_chars - _SEPARATOR_CHARS + len(s.name) for s in ordered)
    needed = name_only + sum(_SEPARATOR_CHARS + s.chars for s in ordered)
    # Every entry keeps its name, so the names are charged first. Descriptions
    # then fill what is left of the cap share, in name order.
    room = listing.plugin_chars_at_cap - name_only
    delivered = 0
    for skill in ordered:
        cost = _SEPARATOR_CHARS + skill.chars
        if cost > room:
            break
        room -= cost
        delivered += 1
    largest = sorted(ordered, key=lambda s: (-s.chars, s.name))[:_LARGEST_SHOWN]
    return ListingFit(
        listing=listing,
        skills=len(ordered),
        needed_chars=needed,
        dropped=tuple(s.name for s in ordered[delivered:]),
        largest=tuple((s.name, s.chars) for s in largest),
    )


def _wrapped(names: Sequence[str]) -> list[str]:
    rows = [names[i : i + _NAMES_PER_LINE] for i in range(0, len(names), _NAMES_PER_LINE)]
    return [f"    {', '.join(row)}" for row in rows]


def listing_lines(fit: ListingFit) -> list[str]:
    """Human report for the Claude Code listing fit, with the fix when it is over."""
    listing = fit.listing
    mode = "gate" if listing.enforce else "report only"
    head = (
        f"  claude-code {listing.version} [{listing.state} {listing.date}, {mode}]: "
        f"listing needs {fit.needed_chars} chars, budget {listing.budget_chars} "
        f"(cap {listing.listing_cap_chars} - other entries {listing.other_listing_chars} "
        f"- margin {listing.margin_chars})"
    )
    if fit.within_budget:
        spare = listing.budget_chars - fit.needed_chars
        return [head, f"  all {fit.skills} descriptions fit, {spare} chars spare"]
    if not listing.enforce:
        # Report only: keep it short so a real failure stays inside the pre-PR report window.
        first = f", from {fit.dropped[0]} on" if fit.dropped else ""
        return [
            head,
            f"  over budget by {fit.over_chars} chars; {fit.delivered} of {fit.skills} "
            f"descriptions delivered, {len(fit.dropped)} dropped to a bare name{first} "
            f"({FILL_MODEL})",
        ]
    lines = [head, f"  over budget by {fit.over_chars} chars"]
    if fit.dropped:
        lines.append(
            f"  {fit.delivered} of {fit.skills} descriptions delivered; {len(fit.dropped)} "
            f"dropped to a bare name ({FILL_MODEL}):"
        )
        lines.extend(_wrapped(fit.dropped))
    else:
        lines.append(
            f"  all {fit.skills} descriptions still fit under the measured cap, but the "
            f"{listing.margin_chars}-char margin for other plugins and built-in growth is spent"
        )
    largest = ", ".join(f"{name} ({chars})" for name, chars in fit.largest)
    lines.extend(
        [
            "  How to fix:",
            f"    1. Cut {fit.over_chars} chars of description text from this tree. "
            f"Largest: {largest}.",
            f"    2. {EDIT_HINT}",
            f"    3. Check before you push: `{LOCAL_COMMAND}`",
            "    A cut changes routing: run evals/skill-description-routing (see its README).",
        ]
    )
    return lines


def listing_to_json(fit: ListingFit) -> dict[str, object]:
    listing = fit.listing
    return {
        "host": "claude-code",
        "version": listing.version,
        "state": listing.state,
        "source": listing.source,
        "date": listing.date,
        "enforce": listing.enforce,
        "listing_cap_chars": listing.listing_cap_chars,
        "other_listing_chars": listing.other_listing_chars,
        "margin_chars": listing.margin_chars,
        "budget_chars": listing.budget_chars,
        "needed_chars": fit.needed_chars,
        "over_chars": fit.over_chars,
        "within_budget": fit.within_budget,
        "skills": fit.skills,
        "delivered": fit.delivered,
        "dropped": list(fit.dropped),
        "fill_model": FILL_MODEL,
    }
