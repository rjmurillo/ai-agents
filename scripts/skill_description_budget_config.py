"""Budget file loader for `skill_description_budget.py` (issue #5762, PR #7871).

Parses `scripts/skill_description_budget.json` into typed limits. Any bad shape
raises `BudgetFileError`, which the CLI maps to exit 2.

Three optional top-level values have their own modules: `description_cap`
(`skill_description_budget_cap.py`), `claude_code_listing`
(`skill_description_budget_claude.py`), and `host_budgets`
(`skill_description_budget_host_config.py`).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from scripts.skill_description_budget_cap import DescriptionCap, parse_description_cap
from scripts.skill_description_budget_claude import ClaudeCodeListing, parse_claude_code_listing
from scripts.skill_description_budget_fields import (
    BudgetFileError,
    is_non_negative_int,
    is_positive_int,
)
from scripts.skill_description_budget_host_config import HostBudget, parse_host_budgets

__all__ = [
    "BudgetConfig",
    "BudgetFileError",
    "HostBudget",
    "RootBudget",
    "load_budget_config",
]


@dataclass(frozen=True)
class RootBudget:
    """Limits for one skill root. Only `max_total_chars` is required."""

    max_total_chars: int
    max_listing_chars: int | None = None
    max_over_cap_descriptions: int | None = None


@dataclass(frozen=True)
class BudgetConfig:
    """Parsed budget file."""

    roots: dict[str, RootBudget]
    host_budgets: tuple[HostBudget, ...] = ()
    description_cap: DescriptionCap | None = None
    claude_code_listing: ClaudeCodeListing | None = None


def _parse_root_budget(root: str, entry: object) -> RootBudget:
    fields = entry if isinstance(entry, dict) else {}
    limit = fields.get("max_total_chars")
    if not isinstance(limit, int) or not is_positive_int(limit):
        raise BudgetFileError(f"root {root!r} needs a positive integer 'max_total_chars'")
    ceiling = fields.get("max_listing_chars")
    if "max_listing_chars" in fields and not is_positive_int(ceiling):
        raise BudgetFileError(f"root {root!r} needs a positive integer 'max_listing_chars'")
    over_cap = fields.get("max_over_cap_descriptions")
    if "max_over_cap_descriptions" in fields and not is_non_negative_int(over_cap):
        raise BudgetFileError(
            f"root {root!r} needs a non-negative integer 'max_over_cap_descriptions'"
        )
    return RootBudget(
        max_total_chars=limit, max_listing_chars=ceiling, max_over_cap_descriptions=over_cap
    )


def _require_ratchets_under_gates(
    roots: dict[str, RootBudget], hosts: tuple[HostBudget, ...]
) -> None:
    """Reject a `max_listing_chars` ratchet above the host budget that gates its root.

    With it, no value in the `roots` block can loosen a host budget gate.

    Raises:
        BudgetFileError: A ratchet sits above the host budget that gates its root.
    """
    for index, host in enumerate(hosts):
        for root in host.gate_roots:
            ceiling = roots[root].max_listing_chars
            if ceiling is not None and ceiling > host.chars:
                raise BudgetFileError(
                    f"root {root!r} sets 'max_listing_chars' {ceiling}, above the {host.host} "
                    f"budget of {host.chars} chars that gates it (host_budgets[{index}]); a "
                    "ceiling may only sit at or under the host budget"
                )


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
    hosts = parse_host_budgets(str(path), data, parsed_roots)
    _require_ratchets_under_gates(parsed_roots, hosts)
    cap = parse_description_cap(data["description_cap"]) if "description_cap" in data else None
    claude = (
        parse_claude_code_listing(data["claude_code_listing"], parsed_roots)
        if "claude_code_listing" in data
        else None
    )
    return BudgetConfig(
        roots=parsed_roots, host_budgets=hosts, description_cap=cap, claude_code_listing=claude
    )


def load_root_budgets(path: Path) -> dict[str, int]:
    """Return `{root: max_total_chars}` from a budget file, or raise BudgetFileError."""
    return {root: b.max_total_chars for root, b in load_budget_config(path).roots.items()}
