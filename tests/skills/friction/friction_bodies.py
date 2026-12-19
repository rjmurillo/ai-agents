"""Friction issue bodies shared by the friction skill tests."""

from __future__ import annotations

HEADER = (
    "Friction class: `timeout`. Source: `ci-runs`.\n"
    "Scan window: 2026-12-01T00:00:00Z to 2026-12-08T00:00:00Z.\n"
)

MEASURED_COST = (
    "## Measured cost\n\n"
    "- 1,703.8 runner_minutes_on_failed_runs (measured, 2026-12-01 to 2026-12-08)\n"
    "- 12 retries (estimated, two per failed run)\n"
)

UNMEASURED_COST = (
    "## Measured cost\n\n"
    "- cost: unmeasured\n"
    "- Reason: the runner does not log billed minutes yet\n"
    "- Closing measurement: sum billed minutes per failed run for 7 days\n"
)

EVIDENCE = (
    "## Evidence\n\n"
    "- failed_runs: 7\n"
    "- total_runs: 7\n"
    "- failure_rate: 7/7 (100%)\n"
    "- run: https://github.com/example/repo/actions/runs/1\n"
)

UNMEASURED_EVIDENCE = (
    "## Evidence\n\n"
    "- failed_runs: unmeasured\n"
    "- total_runs: unmeasured\n"
    "- failure_rate: unmeasured\n"
    "- trace: abc123\n"
)

ROOT_CAUSE = "## Suspected root cause\n\nThe job cache key changes on every run.\n"
FIX_TARGET = "## Fix target\n\nenvironment and runner config: .github/workflows/ci.yml\n"


def build(**swaps: str) -> str:
    """Join the schema v1 parts, each of which a test may swap or blank.

    Keywords: header, cost, evidence, root_cause, fix_target, extra.

    Returns:
        The issue body.
    """
    parts = {
        "header": HEADER,
        "cost": MEASURED_COST,
        "evidence": EVIDENCE,
        "root_cause": ROOT_CAUSE,
        "fix_target": FIX_TARGET,
        "extra": "",
    }
    parts.update(swaps)
    return "\n".join(part for part in parts.values() if part)


VALID_MEASURED = build()
VALID_UNMEASURED = build(cost=UNMEASURED_COST, evidence=UNMEASURED_EVIDENCE)

# Issue 8207, filed 2026-12-18: schema-free sections, no cost, evidence, cause, or target.
ISSUE_8207 = (
    "Friction class: `eval-practice`. Source: `audit`.\n\n"
    "## Guidance\n\nEvals need a held-out case.\n\n"
    "## Covered today\n\nTwo skills.\n\n"
    "## Gap\n\nThe rest have none.\n\n"
    "## Step 0\n\n### Q3\n\nThe loop.\n\n### Q5\n\nThe audit.\n"
)
