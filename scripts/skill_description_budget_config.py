"""Budget file loader for `skill_description_budget.py` (issue #5762, PR #7871).

Parses `scripts/skill_description_budget.json` into typed limits. Any bad shape
raises `BudgetFileError`, which the CLI maps to exit 2.

Two optional top-level objects feed `skill_description_budget_guard.py`:
`description_cap` (the per-skill cap and its grandfather map) and
`claude_code_listing` (the measured Claude Code listing budget for one root).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

_ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


class BudgetFileError(ValueError):
    """The budget file is missing, unparseable, or has an invalid entry."""


@dataclass(frozen=True)
class RootBudget:
    """Limits for one skill root. Only `max_total_chars` is required."""

    max_total_chars: int
    max_listing_chars: int | None = None
    max_over_cap_descriptions: int | None = None


@dataclass(frozen=True)
class HostBudget:
    """A published or observed host listing budget, with its evidence state."""

    host: str
    chars: int
    state: str
    source: str
    date: str


@dataclass(frozen=True)
class DescriptionCap:
    """Per-skill description cap. `grandfathered` maps a skill name to the
    fingerprint of the over-cap description it had when the cap landed."""

    max_chars: int
    grandfathered: dict[str, str]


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


@dataclass(frozen=True)
class BudgetConfig:
    """Parsed budget file."""

    roots: dict[str, RootBudget]
    host_budgets: tuple[HostBudget, ...] = ()
    description_cap: DescriptionCap | None = None
    claude_code_listing: ClaudeCodeListing | None = None


def _is_positive_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def _is_non_negative_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _is_text(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _check_iso_date(where: str, value: str) -> None:
    try:
        if not _ISO_DATE.fullmatch(value):
            raise ValueError(value)
        date.fromisoformat(value)
    except ValueError as exc:
        raise BudgetFileError(f"{where} 'date' must be an ISO date (YYYY-MM-DD)") from exc


def _parse_root_budget(root: str, entry: object) -> RootBudget:
    fields = entry if isinstance(entry, dict) else {}
    limit = fields.get("max_total_chars")
    if not isinstance(limit, int) or not _is_positive_int(limit):
        raise BudgetFileError(f"root {root!r} needs a positive integer 'max_total_chars'")
    ceiling = fields.get("max_listing_chars")
    if "max_listing_chars" in fields and not _is_positive_int(ceiling):
        raise BudgetFileError(f"root {root!r} needs a positive integer 'max_listing_chars'")
    over_cap = fields.get("max_over_cap_descriptions")
    if "max_over_cap_descriptions" in fields and not _is_non_negative_int(over_cap):
        raise BudgetFileError(
            f"root {root!r} needs a non-negative integer 'max_over_cap_descriptions'"
        )
    return RootBudget(
        max_total_chars=limit, max_listing_chars=ceiling, max_over_cap_descriptions=over_cap
    )


def _parse_host_budget(index: int, entry: object) -> HostBudget:
    where = f"host_budgets[{index}]"
    if not isinstance(entry, dict):
        raise BudgetFileError(f"{where} must be an object")
    for key in ("host", "state", "source", "date"):
        value = entry.get(key)
        if not isinstance(value, str) or not value.strip():
            raise BudgetFileError(f"{where} needs a non-empty string {key!r}")
    if not _is_positive_int(entry.get("chars")):
        raise BudgetFileError(f"{where} needs a positive integer 'chars'")
    _check_iso_date(where, entry["date"])
    return HostBudget(
        host=entry["host"],
        chars=entry["chars"],
        state=entry["state"],
        source=entry["source"],
        date=entry["date"],
    )


def _parse_description_cap(entry: object) -> DescriptionCap:
    where = "description_cap"
    if not isinstance(entry, dict):
        raise BudgetFileError(f"{where} must be an object")
    if not _is_positive_int(entry.get("max_chars")):
        raise BudgetFileError(f"{where} needs a positive integer 'max_chars'")
    grandfathered = entry.get("grandfathered", {})
    if not isinstance(grandfathered, dict):
        raise BudgetFileError(f"{where} 'grandfathered' must be an object")
    for name, fingerprint in grandfathered.items():
        if not _is_text(name) or not _is_text(fingerprint):
            raise BudgetFileError(
                f"{where} 'grandfathered' maps a skill name to a fingerprint string; "
                f"bad entry {name!r}"
            )
    return DescriptionCap(max_chars=entry["max_chars"], grandfathered=dict(grandfathered))


_CLAUDE_TEXT_KEYS = ("root", "version", "state", "source", "date")
_CLAUDE_POSITIVE_KEYS = ("listing_cap_chars", "other_listing_chars", "entry_overhead_chars")


def _parse_claude_code_listing(entry: object, roots: dict[str, RootBudget]) -> ClaudeCodeListing:
    where = "claude_code_listing"
    if not isinstance(entry, dict):
        raise BudgetFileError(f"{where} must be an object")
    for key in _CLAUDE_TEXT_KEYS:
        if not _is_text(entry.get(key)):
            raise BudgetFileError(f"{where} needs a non-empty string {key!r}")
    for key in _CLAUDE_POSITIVE_KEYS:
        if not _is_positive_int(entry.get(key)):
            raise BudgetFileError(f"{where} needs a positive integer {key!r}")
    if not _is_non_negative_int(entry.get("margin_chars")):
        raise BudgetFileError(f"{where} needs a non-negative integer 'margin_chars'")
    if not isinstance(entry.get("enforce"), bool):
        raise BudgetFileError(f"{where} needs a boolean 'enforce'")
    _check_iso_date(where, entry["date"])
    if entry["root"] not in roots:
        raise BudgetFileError(f"{where} 'root' {entry['root']!r} is not one of the budget roots")
    listing = ClaudeCodeListing(**{key: entry[key] for key in ClaudeCodeListing.__annotations__})
    if listing.budget_chars <= 0:
        raise BudgetFileError(
            f"{where} leaves no chars for plugin entries: listing_cap_chars minus "
            "other_listing_chars minus margin_chars must be positive"
        )
    return listing


def load_budget_config(path: Path) -> BudgetConfig:
    """Parse a budget file, or raise BudgetFileError on any bad shape."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise BudgetFileError(f"cannot read budget file {path}: {exc}") from exc
    roots = data.get("roots") if isinstance(data, dict) else None
    if not isinstance(roots, dict) or not roots:
        raise BudgetFileError(f"budget file {path} needs a non-empty 'roots' object")
    parsed_roots = {root: _parse_root_budget(root, entry) for root, entry in roots.items()}
    raw_hosts = data.get("host_budgets", [])
    if not isinstance(raw_hosts, list):
        raise BudgetFileError(f"budget file {path} 'host_budgets' must be a list")
    hosts = tuple(_parse_host_budget(i, entry) for i, entry in enumerate(raw_hosts))
    cap = _parse_description_cap(data["description_cap"]) if "description_cap" in data else None
    claude = (
        _parse_claude_code_listing(data["claude_code_listing"], parsed_roots)
        if "claude_code_listing" in data
        else None
    )
    return BudgetConfig(
        roots=parsed_roots, host_budgets=hosts, description_cap=cap, claude_code_listing=claude
    )


def load_root_budgets(path: Path) -> dict[str, int]:
    """Return `{root: max_total_chars}` from a budget file, or raise BudgetFileError."""
    return {root: b.max_total_chars for root, b in load_budget_config(path).roots.items()}
