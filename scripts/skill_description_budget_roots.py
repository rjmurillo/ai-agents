"""Per-root results of a budget file run for `skill_description_budget.py`.

Measures each root named in a budget file against its limits: the description
budget, the listing ceiling, the description cap, the Claude Code listing, and
the host budget gate. Renders one root result as text or JSON.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from scripts import skill_description_budget_cap as cap_check
from scripts import skill_description_budget_claude as claude_listing
from scripts import skill_description_budget_host as host_listing
from scripts.skill_description_budget_config import BudgetFileError
from scripts.skill_description_budget_measure import (
    BudgetReport,
    estimate_tokens,
    measure_corpus,
    to_json,
)

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.skill_description_budget_config import BudgetConfig, HostBudget


@dataclass(frozen=True)
class RootResult:
    """One skill root measured against its budget."""

    label: str
    budget: int
    report: BudgetReport
    max_listing_chars: int | None = None
    host_budgets: tuple[HostBudget, ...] = ()
    cap: cap_check.CapResult | None = None
    claude_code: claude_listing.ListingFit | None = None
    host_gate: host_listing.HostGate | None = None

    @property
    def within(self) -> bool:
        return self.report.total_chars <= self.budget

    @property
    def within_listing_ceiling(self) -> bool:
        return self.max_listing_chars is None or self.report.listing_chars <= self.max_listing_chars

    @property
    def passed(self) -> bool:
        guards = (self.cap, self.claude_code, self.host_gate)
        ceilings = self.within and self.within_listing_ceiling
        return ceilings and all(g is None or g.passed for g in guards)


def root_to_human(result: RootResult, *, top: int) -> str:
    report = result.report
    status = "OK" if result.passed else "OVER BUDGET"
    lines = [
        f"[{status}] {result.label}: {report.count} skill(s), {report.total_chars} chars "
        f"(~{report.total_tokens} est. tokens), budget {result.budget} chars "
        f"(~{estimate_tokens(result.budget)} est. tokens)",
    ]
    ceiling = "none" if result.max_listing_chars is None else str(result.max_listing_chars)
    lines.append(f"  listing: {report.listing_chars} chars, ceiling {ceiling}")
    if result.max_listing_chars is not None and not result.within_listing_ceiling:
        lines.append(
            f"  listing over ceiling by {report.listing_chars - result.max_listing_chars} chars; "
            "largest entries:"
        )
        largest = sorted(report.skills, key=lambda s: (-s.listing_chars, s.name))[:top]
        lines.extend(f"    {s.listing_chars:>5} chars  {s.name}" for s in largest)
    lines.extend(host_listing.fit_lines(report, result.host_budgets))
    lines.extend(host_listing.gate_lines(result.host_gate))
    if not result.within:
        lines.append(f"  over by {report.total_chars - result.budget} chars; largest contributors:")
        lines.extend(f"    {s.chars:>5} chars  {s.name}" for s in report.top(top))
    lines.extend(cap_check.cap_lines(result.cap))
    lines.extend(claude_listing.listing_lines(result.claude_code))
    return "\n".join(lines)


def root_to_json(result: RootResult, *, top: int) -> dict[str, object]:
    payload = to_json(result.report, top=top)
    payload.update(
        root=result.label,
        budget_chars=result.budget,
        budget_tokens_est=estimate_tokens(result.budget),
        within_budget=result.within,
        listing_chars=result.report.listing_chars,
        max_listing_chars=result.max_listing_chars,
        within_listing_ceiling=result.within_listing_ceiling,
        host_fit=host_listing.fit_to_json(result.report, result.host_budgets),
    )
    if result.host_gate is not None:
        payload["host_budget_gate"] = host_listing.gate_to_json(result.host_gate)
    if result.cap is not None:
        payload["description_cap"] = cap_check.cap_to_json(result.cap)
    if result.claude_code is not None:
        payload["claude_code_listing"] = claude_listing.listing_to_json(result.claude_code)
    return payload


def measure_roots(config: BudgetConfig, repo_root: Path) -> list[RootResult]:
    """Measure every root under `repo_root`.

    Raises:
        BudgetFileError: A root is not a directory, or has no described skills.
    """
    results: list[RootResult] = []
    for label, limits in config.roots.items():
        root = repo_root / label
        if not root.is_dir():
            raise BudgetFileError(f"budget root {label} is not a directory at {root}")
        report = measure_corpus(root)
        if report.count == 0:
            raise BudgetFileError(f"budget root {label} has no skills with a description")
        cap, listing = config.description_cap, config.claude_code_listing
        ceiling = limits.max_over_cap_descriptions
        capped = cap_check.check_description_cap(report.skills, cap, ceiling) if cap else None
        here = listing if listing is not None and listing.root == label else None
        fit = claude_listing.claude_code_fit(report.skills, here) if here else None
        results.append(
            RootResult(
                label=label,
                budget=limits.max_total_chars,
                report=report,
                max_listing_chars=limits.max_listing_chars,
                host_budgets=config.host_budgets,
                cap=capped,
                claude_code=fit,
                host_gate=host_listing.host_gate(label, report, config.host_budgets),
            )
        )
    return results
