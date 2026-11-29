"""Claude Code skill listing fit for `skill_description_budget.py`.

Claude Code caps the whole skill listing. Past the cap it keeps each name and
drops descriptions. One plugin entry costs
`entry_overhead_chars + len(name) + len(description)`: the line
`- <plugin>:<name>: <description>` plus its newline. The check is that every
entry fits in the cap share left after the other listing content and a margin.
It does not depend on listing order. The list of dropped names does: it models a
fresh install, where entries fill in name order and the first description that
does not fit ends the fill (measured, see the budget file).
"""

from __future__ import annotations

from collections.abc import Collection, Sequence
from dataclasses import dataclass, fields
from typing import Any

from scripts.skill_description_budget_cap import EDIT_HINT, LOCAL_COMMAND, Described
from scripts.skill_description_budget_fields import (
    BudgetFileError,
    is_non_negative_int,
    is_positive_int,
    require_iso_date,
    require_object,
    require_text,
)

FILL_MODEL = "fresh install: name order, first description that does not fit ends the fill"

# The ": " between an entry's name and its description. A dropped description
# takes the separator with it.
_SEPARATOR_CHARS = 2
_NAMES_PER_LINE = 8
_LARGEST_SHOWN = 5
_TEXT_KEYS = ("root", "version", "state", "source", "date")
_POSITIVE_KEYS = ("listing_cap_chars", "other_listing_chars", "entry_overhead_chars")


@dataclass(frozen=True)
class ClaudeCodeListing:
    """Measured Claude Code skill listing budget for one plugin root.

    `listing_cap_chars` is the cap on the whole listing. `other_listing_chars`
    is what the header and the built-in skills took in the same reading.
    `entry_overhead_chars` is the cost of one plugin entry before its name and
    description. `margin_chars` is held back for other plugins and for built-in
    growth. `enforce` false reports the fit and never fails the run.
    """

    root: str
    version: str
    state: str
    source: str
    date: str
    listing_cap_chars: int
    other_listing_chars: int
    entry_overhead_chars: int
    margin_chars: int
    enforce: bool

    @property
    def plugin_chars_at_cap(self) -> int:
        """Chars the plugin entries get when nothing else grows (no margin)."""
        return self.listing_cap_chars - self.other_listing_chars

    @property
    def budget_chars(self) -> int:
        """Chars the plugin entries may use: the cap share minus the margin."""
        return self.plugin_chars_at_cap - self.margin_chars


def parse_claude_code_listing(entry: object, roots: Collection[str]) -> ClaudeCodeListing:
    where = "claude_code_listing"
    raw = require_object(where, entry)
    require_text(where, raw, _TEXT_KEYS)
    for key in _POSITIVE_KEYS:
        if not is_positive_int(raw.get(key)):
            raise BudgetFileError(f"{where} needs a positive integer {key!r}")
    if not is_non_negative_int(raw.get("margin_chars")):
        raise BudgetFileError(f"{where} needs a non-negative integer 'margin_chars'")
    if not isinstance(raw.get("enforce"), bool):
        raise BudgetFileError(f"{where} needs a boolean 'enforce'")
    require_iso_date(where, raw["date"])
    if raw["root"] not in roots:
        raise BudgetFileError(f"{where} 'root' {raw['root']!r} is not one of the budget roots")
    values: dict[str, Any] = {f.name: raw[f.name] for f in fields(ClaudeCodeListing)}
    listing = ClaudeCodeListing(**values)
    if listing.budget_chars <= 0:
        raise BudgetFileError(
            f"{where} leaves no chars for plugin entries: listing_cap_chars minus "
            "other_listing_chars minus margin_chars must be positive"
        )
    return listing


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


def listing_lines(fit: ListingFit | None) -> list[str]:
    """Human report for the Claude Code listing fit, with the fix when it is over."""
    if fit is None:
        return []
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
            "    Never change `enforce`, `margin_chars`, or another `claude_code_listing` value "
            "to pass.",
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
