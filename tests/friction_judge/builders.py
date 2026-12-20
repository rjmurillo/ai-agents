"""Finding builders shared by the friction judge tests."""

from __future__ import annotations

from typing import TYPE_CHECKING, TypedDict, Unpack

from scripts.friction_judge import hub
from scripts.friction_judge.filing_gate import check_body
from scripts.friction_judge.findings import Cost, Finding, FindingFields, issue_body
from tests.lib.expectations import expect

if TYPE_CHECKING:
    from collections.abc import Callable

    from scripts.friction_judge.schema import HubRow, JsonObject

FAILED_REQUESTS = 611
HUB_REQUESTS = 5000
WINDOW = ("2026-12-11T00:00:00Z", "2026-12-18T00:00:00Z")


class FindingOverrides(TypedDict, total=False):
    key: str
    friction_class: str
    title: str
    source: str
    cost: Cost
    root_cause: str
    fix_detail: str
    counts: dict[str, float]
    first_seen: str
    last_seen: str
    ids: list[str]
    search_terms: list[str]
    score: JsonObject | None


def hub_finding(**overrides: Unpack[FindingOverrides]) -> Finding:
    """A hub error finding that conforms to schema v1. ``overrides`` replace any field.

    Returns:
        The finding.
    """
    fields = FindingFields(
        key="hub:error:503:none:auth-unavailable",
        friction_class="model-provider",
        title="t",
        source="hub",
        cost=Cost(unit="failed_requests", value=FAILED_REQUESTS),
        root_cause="cause",
        fix_detail="none status 503",
        counts={
            "failed_runs": FAILED_REQUESTS,
            "total_runs": HUB_REQUESTS,
            "failed_requests": FAILED_REQUESTS,
            "sessions": 564,
        },
        first_seen="2026-12-15T10:40:28Z",
        last_seen="2026-12-18T02:19:28Z",
        ids=["s1"],
    )
    fields.update(overrides)
    return Finding(**fields)


def expect_conforms(finding: Finding) -> None:
    """Fail unless the body of ``finding`` passes friction schema v1 (the friction skill)."""
    result = check_body(issue_body(finding, WINDOW))
    expect(result.valid, f"{finding.key} breaks schema v1: {result.errors}")


def spend_findings_for(
    query: Callable[[str], list[HubRow]], start: str, end: str, multiplier: float, min_tokens: int
) -> list[Finding]:
    """Read the spend rows, then the client sessions, then build the findings, as ``read_hub`` does.

    Returns:
        The spend findings, or none when the window has no session.
    """
    spend = hub.spend_rows(query, start, end, multiplier, min_tokens)
    if spend is None:
        return []
    return hub.spend_findings(spend, hub.client_sessions(query, spend))
