"""Agent-and-tool friction from GitHub Actions: workflows that keep failing on main."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from datetime import datetime
from typing import Any

from scripts.friction_judge.findings import Cost, Finding, slug


def _parse(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def runs_for_failing_workflows(
    failed: list[dict[str, Any]],
    completed_for: Callable[[str], list[dict[str, Any]]],
    start: datetime,
    min_failures: int,
) -> list[dict[str, Any]]:
    """Completed runs of each workflow that failed ``min_failures`` times since ``start``.

    The newest completed runs across all workflows cover only a few hours of a
    busy default branch, so the failure rate needs each failing workflow's own
    run history. Workflows under ``.github/workflows/`` only: a dynamic
    workflow (Dependabot, Copilot) has no file to query by.
    """
    counts: dict[str, int] = defaultdict(int)
    for run in failed:
        path = run.get("workflow_path") or ""
        if path.startswith(".github/workflows/") and _parse(run["created_at"]) >= start:
            counts[path] += 1
    runs: list[dict[str, Any]] = []
    for path in sorted(p for p, n in counts.items() if n >= min_failures):
        runs += completed_for(path)
    return runs


def red_workflow_findings(
    runs: list[dict[str, Any]],
    start: datetime,
    end: datetime,
    min_failures: int,
    min_failure_rate: float,
) -> list[Finding]:
    """One finding per workflow whose completed default-branch runs fail too often in the window.

    ``runs`` are completed runs from ``get_workflow_runs.py``. Runs outside the
    window are ignored. The cost is runner minutes spent on failed runs.
    """
    by_workflow: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for run in runs:
        created = _parse(run["created_at"])
        if start <= created < end and run.get("conclusion") in {"success", "failure", "timed_out"}:
            by_workflow[run.get("workflow_path") or run.get("workflow") or run["name"]].append(run)
    findings = []
    for path, members in sorted(by_workflow.items()):
        failed = [r for r in members if r["conclusion"] != "success"]
        rate = len(failed) / len(members)
        if len(failed) < min_failures or rate < min_failure_rate:
            continue
        minutes = (
            sum((_parse(r["updated_at"]) - _parse(r["created_at"])).total_seconds() for r in failed)
            / 60
        )
        passed = [r for r in members if r["conclusion"] == "success"]
        last_green = max((r["created_at"] for r in passed), default="none in window")
        name = failed[0].get("workflow") or failed[0]["name"]
        events = sorted({r.get("event", "") for r in failed})
        findings.append(
            Finding(
                key=f"actions:red:{slug(path, 80)}",
                friction_class="agent-tool",
                title=f"{name} fails on {len(failed)} of {len(members)} default-branch runs",
                source="actions",
                cost=Cost(unit="runner_minutes_on_failed_runs", value=round(minutes, 1)),
                root_cause=(
                    f"Workflow `{path}` failed {len(failed)} times on the default branch "
                    f"(events: {', '.join(events)}). Last green run in the window: {last_green}. "
                    "A red default branch makes every agent PR triage a failure it did not cause."
                ),
                counts={
                    "failed_runs": len(failed),
                    "completed_runs": len(members),
                    "failure_rate": round(rate, 3),
                },
                first_seen=min(r["created_at"] for r in failed),
                last_seen=max(r["created_at"] for r in failed),
                ids=[
                    str(r["id"])
                    for r in sorted(failed, key=lambda r: r["created_at"], reverse=True)
                ],
                search_terms=[name],
            )
        )
    return findings
