"""Agent arm stats and receipt checks of the rewrite gate (ADR-057 Amendment 2026-12-02).

The gate scores an agent through the skillopt adapter's agent rules: declared graders, stored
classes, genuine runs only. A refusal or unknown run makes the case inconclusive.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

_SKILLOPT_SCRIPTS = Path(__file__).resolve().parents[2] / "src/claude/skills/skillopt/scripts"
if str(_SKILLOPT_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SKILLOPT_SCRIPTS))
from _skillopt_agent_classes import agent_arm_stats  # noqa: E402
from _skillopt_agent_receipt import check_agent_receipt  # noqa: E402
from _skillopt_evidence_receipt import check_receipt  # noqa: E402

Record = dict[str, Any]


def arm_findings(case_id: str, arm: Record, *, strict_scoring: bool) -> list[str]:
    """Findings for the agent arm stats of one case.

    Returns:
        Missing explicit scoring under strict scoring, and an inconclusive arm.
    """
    found = []
    if strict_scoring and not arm["explicit"]:
        found.append(f"case {case_id} lacks explicit deterministic scoring evidence")
    if arm["inconclusive"]:
        found.append(
            f"case {case_id} is inconclusive: {arm['refused']} refused and {arm['unknown']} "
            f"unknown of {arm['attempted']} runs; agent evidence cannot certify a pass"
        )
    return found


def strict_skill_findings(case_id: str, runs: list[Record], expected: set[str]) -> list[str]:
    """The strict scoring finding for one skill case arm (ADR-057 Amendment 2026-12-12).

    Skill aggregates store no run class, so only the agent explicit-scoring check applies.

    Returns:
        The missing explicit scoring finding, or nothing.
    """
    clean = [r for r in runs if isinstance(r, dict)]
    if len(clean) == len(runs) and agent_arm_stats(clean, expected)["explicit"]:
        return []
    return [f"case {case_id} lacks explicit deterministic scoring evidence"]


def agent_counts(
    case_id: str,
    runs: list[Any],
    expected: set[str],
    timeout: float | None,
    *,
    strict_scoring: bool,
) -> tuple[tuple[int, int, tuple[tuple[str, int], ...]], list[str]]:
    """Agent counts of one case arm, and its findings.

    Returns:
        The passes, eligible runs, and sorted class counts, then the findings.
    """
    arm = agent_arm_stats(runs, expected, timeout)
    counts = (arm["passes"], arm["eligible"], tuple(sorted(arm["classes"].items())))
    return counts, arm_findings(case_id, arm, strict_scoring=strict_scoring)


def receipt_findings(receipt: Record, aggregate: Record, *, agent: bool) -> list[str]:
    """The refusal reasons of one receipt, with the agent provenance checks for an agent.

    Returns:
        The reasons, empty when the receipt matches its aggregate.
    """
    findings: list[str] = (check_agent_receipt if agent else check_receipt)(receipt, aggregate)
    return findings
