"""Host listing limits of a budget file for `skill_description_budget.py` (ADR-131).

Parses the `host_budgets` list into `HostBudget` values and the
`claude_code_listing` object into a `ClaudeCodeListing`. Any bad shape raises
`BudgetFileError`, which the CLI maps to exit 2.

A `host_budgets` entry that names `gate_roots` binds the budget to those roots
as a gate. `skill_description_budget_host.py` measures a root against its gate.
`skill_description_budget_claude.py` measures a root against the Claude Code
listing.
"""

from __future__ import annotations

from dataclasses import dataclass, fields
from typing import TYPE_CHECKING, Any, NoReturn

from scripts.skill_description_budget_fields import (
    BudgetFileError,
    is_non_negative_int,
    is_positive_int,
    require_iso_date,
    require_object,
    require_text,
)

if TYPE_CHECKING:
    from collections.abc import Collection

# Evidence states that may gate a root. A DISPUTED budget reports only.
GATE_STATES = ("MEASURED", "INFERRED")

JsonObject = dict[str, object]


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


def _reject(where: str, problem: str) -> NoReturn:
    message = f"{where} {problem}"
    raise BudgetFileError(message)


def _parse_gate_roots(where: str, raw: JsonObject, roots: Collection[str]) -> tuple[str, ...]:
    """Read the roots a host budget gates. Only a budget in a gating state may name one.

    The loader also rejects a root ratchet above the budget, so no `roots` value can
    loosen the gate. A change to the entry itself (`chars`, `state`, `gate_roots`) does
    move the gate; `tests/test_skill_description_budget_host.py` pins the live entry.

    Returns:
        The gated root names. Empty when the entry gates no root.
    """
    if "gate_roots" not in raw:
        return ()
    gate_roots = raw["gate_roots"]
    if not isinstance(gate_roots, list) or not all(isinstance(r, str) for r in gate_roots):
        _reject(where, "'gate_roots' must be a list of root names")
    if len(set(gate_roots)) != len(gate_roots):
        _reject(where, "'gate_roots' names a root more than once")
    if gate_roots and raw["state"] not in GATE_STATES:
        _reject(
            where, f"is {raw['state']}: only a {' or '.join(GATE_STATES)} budget may gate a root"
        )
    unknown = [root for root in gate_roots if root not in roots]
    if unknown:
        _reject(where, f"'gate_roots' {unknown[0]!r} is not one of the budget roots")
    return tuple(gate_roots)


def _parse_host_budget(index: int, entry: object, roots: Collection[str]) -> HostBudget:
    where = f"host_budgets[{index}]"
    raw = require_object(where, entry)
    require_text(where, raw, ("host", "state", "source", "date"))
    chars = raw.get("chars")
    if not isinstance(chars, int) or not is_positive_int(chars):
        _reject(where, "needs a positive integer 'chars'")
    require_iso_date(where, raw["date"])
    return HostBudget(
        host=str(raw["host"]),
        chars=chars,
        state=str(raw["state"]),
        source=str(raw["source"]),
        date=str(raw["date"]),
        gate_roots=_parse_gate_roots(where, raw, roots),
    )


def parse_host_budgets(
    origin: str, data: JsonObject, roots: Collection[str]
) -> tuple[HostBudget, ...]:
    """Parse the `host_budgets` list of a budget file. `roots` holds the budget root names.

    Two budgets on one root would leave the gate to entry order, so that is an error.

    Returns:
        One `HostBudget` per entry, in file order. Empty when the file has no list.
    """
    raw_hosts = data.get("host_budgets", [])
    if not isinstance(raw_hosts, list):
        _reject(f"budget file {origin}", "'host_budgets' must be a list")
    hosts = tuple(_parse_host_budget(i, entry, roots) for i, entry in enumerate(raw_hosts))
    seen: dict[str, HostBudget] = {}
    for budget in hosts:
        for root in budget.gate_roots:
            if root in seen:
                _reject(
                    "host_budgets",
                    f"gates root {root!r} twice ({seen[root].host} {seen[root].chars} and "
                    f"{budget.host} {budget.chars}); name it in one entry",
                )
            seen[root] = budget
    return hosts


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
