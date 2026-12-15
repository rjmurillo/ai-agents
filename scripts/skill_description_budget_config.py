"""Budget file loader for `skill_description_budget.py` (issue #5762, PR #7871).

Parses `scripts/skill_description_budget.json` into typed limits. Any bad shape
raises `BudgetFileError`, which the CLI maps to exit 2.

Two optional top-level objects have their own modules: `description_cap`
(`skill_description_budget_cap.py`) and `claude_code_listing`
(`skill_description_budget_claude.py`).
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
    require_iso_date,
    require_object,
    require_text,
)

__all__ = [
    "GATE_STATES",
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


# Evidence states that may gate a root. A DISPUTED budget reports only.
GATE_STATES = ("MEASURED", "INFERRED")


@dataclass(frozen=True)
class HostBudget:
    """A published or observed host listing budget, with its evidence state.

    `gate_roots` names the roots this budget gates: the trees that host loads as
    its shipped listing. Empty means the entry feeds the fit report only.
    """

    host: str
    chars: int
    state: str
    source: str
    date: str
    gate_roots: tuple[str, ...] = ()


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


def _parse_gate_roots(
    where: str, raw: dict[str, object], chars: int, roots: dict[str, RootBudget]
) -> tuple[str, ...]:
    """Roots a host budget gates. No `roots` value can loosen the gate: the budget must
    be in a gating state, name known roots, and sit at or above each root's ratchet.
    A change to the entry itself (`chars`, `state`, `gate_roots`) does move the gate;
    `tests/test_skill_description_budget_host.py` pins the live entry."""
    gate_roots = raw.get("gate_roots", [])
    if not isinstance(gate_roots, list) or not all(isinstance(r, str) for r in gate_roots):
        raise BudgetFileError(f"{where} 'gate_roots' must be a list of root names")
    if len(set(gate_roots)) != len(gate_roots):
        raise BudgetFileError(f"{where} 'gate_roots' names a root more than once")
    if gate_roots and raw["state"] not in GATE_STATES:
        raise BudgetFileError(
            f"{where} is {raw['state']}: only a {' or '.join(GATE_STATES)} budget may gate a root"
        )
    for root in gate_roots:
        if root not in roots:
            raise BudgetFileError(f"{where} 'gate_roots' {root!r} is not one of the budget roots")
        ceiling = roots[root].max_listing_chars
        if ceiling is not None and ceiling > chars:
            raise BudgetFileError(
                f"root {root!r} sets 'max_listing_chars' {ceiling}, above the {raw['host']} "
                f"budget of {chars} chars that gates it ({where}); a ceiling may only sit "
                "at or under the host budget"
            )
    return tuple(gate_roots)


def _parse_host_budget(index: int, entry: object, roots: dict[str, RootBudget]) -> HostBudget:
    where = f"host_budgets[{index}]"
    raw = require_object(where, entry)
    require_text(where, raw, ("host", "state", "source", "date"))
    chars = raw.get("chars")
    if not isinstance(chars, int) or not is_positive_int(chars):
        raise BudgetFileError(f"{where} needs a positive integer 'chars'")
    require_iso_date(where, raw["date"])
    return HostBudget(
        host=str(raw["host"]),
        chars=chars,
        state=str(raw["state"]),
        source=str(raw["source"]),
        date=str(raw["date"]),
        gate_roots=_parse_gate_roots(where, raw, chars, roots),
    )


def _require_one_gate_per_root(hosts: tuple[HostBudget, ...]) -> None:
    """Two budgets on one root would leave the gate to entry order."""
    seen: dict[str, HostBudget] = {}
    for budget in hosts:
        for root in budget.gate_roots:
            if root in seen:
                raise BudgetFileError(
                    f"host_budgets gates root {root!r} twice ({seen[root].host} "
                    f"{seen[root].chars} and {budget.host} {budget.chars}); name it in one entry"
                )
            seen[root] = budget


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
    hosts = tuple(_parse_host_budget(i, entry, parsed_roots) for i, entry in enumerate(raw_hosts))
    _require_one_gate_per_root(hosts)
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
