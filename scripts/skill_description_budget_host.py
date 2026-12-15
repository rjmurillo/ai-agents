"""Host listing budget fit and gate for `skill_description_budget.py` (ADR-131).

Every root gets one fit line per `host_budgets` entry: how many skills keep a
full entry under a name-order model. A fit line is a report. It does not gate.

An entry that names `gate_roots` is also a gate for those roots, the trees that
host loads as its shipped listing. A gated root fails the run (exit 1) when:

1. ListingChars is over the entry's `chars`, or
2. a skill does not keep a full entry under the fit model, or
3. a skill has no parseable description. The script cannot measure such a skill,
   so a broken frontmatter block must not make the listing look smaller.

The gate reads the host budget, not the root's `max_listing_chars`. That value
stays a ratchet under the budget, and the loader rejects one above it (exit 2),
so no number in the roots block can move the gate.

Under the name-order, first-miss-stop model checks 1 and 2 fail together: the
last entry fits exactly when the whole listing fits. Both are reported, so a
measured fill order can replace the model without a change to check 1.

The budget keeps its recorded state in every line. An INFERRED budget is not a
measured host limit: the real cap or fill order may differ.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, NamedTuple, NoReturn, Protocol

from scripts.skill_description_budget_cap import EDIT_HINT, LOCAL_COMMAND
from scripts.skill_description_budget_fields import (
    BudgetFileError,
    is_positive_int,
    require_iso_date,
    require_object,
    require_text,
)

if TYPE_CHECKING:
    from collections.abc import Collection, Sequence

FIT_MODEL = "name-order, first-miss stop (INFERRED; Copilot fill order not determined)"

# Evidence states that may gate a root. A DISPUTED budget reports only.
GATE_STATES = ("MEASURED", "INFERRED")

_LARGEST_SHOWN = 5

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


class ListedSkill(Protocol):
    """What the gate needs from one measured skill."""

    @property
    def name(self) -> str: ...

    @property
    def listing_chars(self) -> int: ...


class Listing(Protocol):
    """What the fit report and the gate need from a measured root."""

    @property
    def skills(self) -> Sequence[ListedSkill]: ...

    @property
    def count(self) -> int: ...

    @property
    def listing_chars(self) -> int: ...

    @property
    def skills_without_description(self) -> int: ...

    @property
    def undescribed(self) -> Sequence[str]: ...

    def fit_count(self, budget_chars: int) -> int: ...


class HostGate(NamedTuple):
    """One root measured against the host budget that gates it."""

    budget: HostBudget
    skills: int
    listing_chars: int
    fitted: int
    largest: tuple[tuple[str, int], ...] = ()
    unmeasured: int = 0
    undescribed: tuple[str, ...] = ()

    @property
    def over_chars(self) -> int:
        return max(0, self.listing_chars - self.budget.chars)

    @property
    def within_budget(self) -> bool:
        """A listing that lands exactly on the budget is within it."""
        return self.over_chars == 0

    @property
    def all_fit(self) -> bool:
        """Model-dependent. It equals `within_budget` under the name-order model.

        The two differ only when a measured fill order replaces `fit_count`.
        """
        return self.fitted == self.skills

    @property
    def passed(self) -> bool:
        return self.within_budget and self.all_fit and self.unmeasured == 0


def host_gate(label: str, report: Listing, budgets: Sequence[HostBudget]) -> HostGate | None:
    """Measure `label` against the host budget that gates it.

    The loader allows at most one gating entry per root.

    Returns:
        The gate result, or None when no entry gates `label`.
    """
    budget = next((b for b in budgets if label in b.gate_roots), None)
    if budget is None:
        return None
    largest = sorted(report.skills, key=lambda s: (-s.listing_chars, s.name))
    return HostGate(
        budget=budget,
        skills=report.count,
        listing_chars=report.listing_chars,
        fitted=report.fit_count(budget.chars),
        largest=tuple((s.name, s.listing_chars) for s in largest[:_LARGEST_SHOWN]),
        unmeasured=report.skills_without_description,
        undescribed=tuple(report.undescribed),
    )


def fit_lines(report: Listing, budgets: Sequence[HostBudget]) -> list[str]:
    """Report how many skills fit each host budget. These lines do not gate.

    Returns:
        One report line per host budget.
    """
    return [
        f"  fit [{b.state}] {b.host} {b.chars}: "
        f"{report.fit_count(b.chars)} of {report.count} skills keep a full entry "
        f"(model: {FIT_MODEL})"
        for b in budgets
    ]


def fit_to_json(report: Listing, budgets: Sequence[HostBudget]) -> list[JsonObject]:
    return [
        {
            "host": b.host,
            "chars": b.chars,
            "state": b.state,
            "source": b.source,
            "date": b.date,
            "fit_count": report.fit_count(b.chars),
            "skills": report.count,
            "fit_model": FIT_MODEL,
        }
        for b in budgets
    ]


def gate_lines(gate: HostGate | None) -> list[str]:
    """Report the host budget gate for people, with the fix when it fails.

    Returns:
        The report lines. Empty when no host budget gates the root.
    """
    if gate is None:
        return []
    budget = gate.budget
    room = (
        f"{budget.chars - gate.listing_chars} spare"
        if gate.within_budget
        else f"over by {gate.over_chars}"
    )
    head = (
        f"  host budget gate [{budget.state}] {budget.host} {budget.chars}: "
        f"listing {gate.listing_chars} chars, {room}; "
        f"{gate.fitted} of {gate.skills} skills keep a full entry"
    )
    if gate.passed:
        return [head]
    lines = [head, f"  fit model: {FIT_MODEL}"]
    if gate.unmeasured:
        named = f" ({', '.join(gate.undescribed)})" if gate.undescribed else ""
        lines.append(
            f"  {gate.unmeasured} skill(s) have no parseable description{named}: the gate cannot "
            "measure them. Repair the frontmatter `description` in the `SKILL.md` of each one."
        )
    if gate.within_budget and gate.all_fit:
        return lines
    largest = ", ".join(f"{name} ({chars})" for name, chars in gate.largest)
    cut = (
        f"Cut {gate.over_chars} listing chars from this tree"
        if gate.over_chars
        else f"{gate.skills - gate.fitted} skill(s) lose a full entry under the fit model. "
        "Cut listing chars until every skill keeps a full entry"
    )
    return [
        *lines,
        "  How to fix:",
        f"    1. {cut}: fold a skill or shorten a description. Largest entries: {largest}.",
        (
            "       ADR-131 Decision 2 governs both: a fold needs an owner-approved CutList entry "
            "and a RoutingEval, and a shorten needs a RoutingEval. The owner decides, not an agent."
        ),
        f"    2. {EDIT_HINT}",
        f"    3. Check before you push: `{LOCAL_COMMAND}`",
        (
            "    Never change `chars`, `state`, or `gate_roots` in `host_budgets` to pass. "
            "A host budget changes only with a dated ADR-131 amendment that cites new evidence."
        ),
    ]


def gate_to_json(gate: HostGate) -> JsonObject:
    budget = gate.budget
    return {
        "host": budget.host,
        "chars": budget.chars,
        "state": budget.state,
        "source": budget.source,
        "date": budget.date,
        "listing_chars": gate.listing_chars,
        "over_chars": gate.over_chars,
        "within_budget": gate.within_budget,
        "fit_count": gate.fitted,
        "skills": gate.skills,
        "all_fit": gate.all_fit,
        "skills_without_description": gate.unmeasured,
        "undescribed": list(gate.undescribed),
        "largest": [list(entry) for entry in gate.largest],
        "passed": gate.passed,
        "fit_model": FIT_MODEL,
    }
