"""Join private T3, GitHub, and hub evidence into public router rows."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from scripts.factory.router_capture import ROUTES

PR_URL = "https://github.com/rjmurillo/ai-agents/pull/"
TOKEN_FIELDS = (
    "input_tokens",
    "output_tokens",
    "cache_read_tokens",
    "cache_write_tokens",
    "reasoning_tokens",
)
PROVIDER_FAILURES = {"billing", "provider_error", "transport_error", "usage_limit"}
LIVE_SINCE = "2026-11-15T00:00:00.000Z"


def hub_window(attempt: dict[str, Any], before: str) -> bool:
    """Check whether a closed attempt can join to live proxy traffic."""
    start, end = attempt["started"], attempt["ended"]
    return bool(
        attempt["provider"] in ROUTES
        and attempt["session"]
        and not attempt["overlaps"]
        and start
        and end
        and start < end <= before
        and end > LIVE_SINCE
    )


def terminal_prs(
    runs: list[dict[str, Any]], pull_requests: dict[int, dict[str, Any]], before: str
) -> dict[str, dict[str, Any]]:
    """Assign a PR result only when the creating run has unambiguous evidence."""
    by_thread = defaultdict(list)
    by_pr = defaultdict(list)
    for run in runs:
        if run["started_at"]:
            by_thread[run["thread_id"]].append(run)
        if not run["started_at"] or not run["completed_at"] or run["delivery"]:
            continue
        for link in run["links"]:
            pr = pull_requests.get(link["number"])
            if not pr or pr["state"] not in {"merged", "closed"} or not pr["head_sha"]:
                continue
            receipts = run["head_receipts"]
            head = pr["head_sha"]
            if (
                head == receipts.get("merges", {}).get(str(link["number"]))
                and pr["state"] == "merged"
            ):
                proof = "exact_merge"
            elif head in receipts.get("commits", []):
                proof = "local_commit"
            else:
                continue
            snapshot = link["snapshot"]
            close = snapshot["mergedAt"] if pr["state"] == "merged" else snapshot["closedAt"]
            if (
                link["source"] in {"agent", "created"}
                and run["branch"] == pr["head_branch"]
                and run["started_at"] <= link["linkedAt"] < run["completed_at"]
                and close
                and link["linkedAt"] <= close < before
            ):
                by_pr[link["number"]].append((run, close, proof))
    by_run = defaultdict(list)
    for number, candidates in by_pr.items():
        if len(candidates) != 1:
            continue
        run, close, proof = candidates[0]
        if any(
            other["run_id"] != run["run_id"]
            and other["started_at"] <= close
            and (other["completed_at"] or before) > run["started_at"]
            for other in by_thread[run["thread_id"]]
        ):
            continue
        pr = pull_requests[number]
        by_run[run["run_id"]].append(
            {
                "url": f"{PR_URL}{number}",
                "state": pr["state"],
                "head_sha": pr["head_sha"],
                "checks": pr["checks"],
                "head_evidence": proof,
            }
        )
    return {run_id: prs[0] for run_id, prs in by_run.items() if len(prs) == 1}


def hub_totals(
    indexes: list[int], attempts: list[dict[str, Any]], hub: dict[int, list[Any]], before: str
) -> dict[str, Any]:
    """Keep spend observed for this run and indicate missing attempt coverage."""
    matched = [hub[index] for index in indexes if index in hub]
    valid = [row for row in matched if row[1] == row[2]]
    started = [attempts[index] for index in indexes if attempts[index]["started"]]
    if valid:
        coverage = "all_started_attempts_matched" if len(valid) == len(started) else "partial"
    elif matched:
        coverage = "duplicate_request_files"
    elif any(hub_window(attempts[index], before) for index in indexes):
        coverage = "no_matching_live_requests"
    else:
        coverage = "no_eligible_window"
    return {
        "hub_coverage": coverage,
        "hub_requests": sum(row[1] for row in valid) if valid else None,
        "hub_error_requests": sum(row[8] for row in valid) if valid else None,
        "hub_models": sorted({model for row in valid for model in row[9] if model}),
        "hub_efforts": sorted({effort for row in valid for effort in row[10] if effort}),
        **{
            field: sum(row[position] for row in valid) if valid else None
            for position, field in enumerate(TOKEN_FIELDS, start=3)
        },
        "cost_usd": None,
    }


def outcome(run: dict[str, Any], pr: dict[str, Any] | None) -> tuple[str | None, str | None]:
    """Classify explicit terminal evidence while preserving unknown outcomes."""
    if run["failure"] == "billing" and run["status"] in {"failed", "cancelled", "interrupted"}:
        return "failed", "provider_billing"
    if run["status"] == "failed":
        failure = run["failure"]
        if failure in PROVIDER_FAILURES:
            return "failed", failure if failure == "provider_error" else f"provider_{failure}"
        return "failed", "t3_failed"
    if run["status"] == "cancelled":
        return "cancelled", "t3_cancelled"
    if pr and run["status"] == "completed":
        return ("merged" if pr["state"] == "merged" else "abandoned"), "github_pr"
    return None, None


def public_id(value: str, *, imported: bool) -> str:
    """Replace imported IDs, which embed their private native session IDs."""
    if imported:
        return "import-sha256:" + hashlib.sha256(value.encode("utf-8")).hexdigest()
    return value


def dataset(
    extracted: dict[str, Any], github: list[dict[str, Any]], usage: list[list[Any]]
) -> list[dict[str, Any]]:
    """Produce one public row per T3 run and keep unbound PR links as context."""
    runs = extracted["runs"]
    before = extracted["before"]
    attempts = extracted["attempts"]
    hub: dict[int, list[Any]] = {}
    for row in usage:
        index = row[0]
        if not (0 <= index < len(attempts) and hub_window(attempts[index], before)):
            msg = f"hub result references ineligible window {index}"
            raise ValueError(msg)
        if index in hub and hub[index] != row:
            msg = f"hub results disagree for window {index}"
            raise ValueError(msg)
        hub[index] = row
    prs = terminal_prs(runs, {pr["number"]: pr for pr in github}, before)
    indexes = defaultdict(list)
    for index, attempt in enumerate(attempts):
        indexes[attempt["run_id"]].append(index)
    results = []
    for run in runs:
        pr = prs.get(run["run_id"])
        result, evidence = outcome(run, pr)
        provider = run["provider"]
        imported = run["thread_id"].startswith("import:")
        results.append(
            {
                "thread_id": public_id(run["thread_id"], imported=imported),
                "run_id": public_id(run["run_id"], imported=imported),
                "run_ordinal": run["ordinal"],
                "requested_at": run["requested_at"],
                "task_class": run["task_class"],
                "provider": ROUTES.get(provider, provider),
                "provider_instance_id": run["provider_instance_id"],
                "model": run["model"],
                "effort": run["effort"],
                "run_status": run["status"],
                "outcome": result,
                "outcome_evidence": evidence,
                "pr": pr,
                "thread_pr_numbers": sorted({link["number"] for link in run["links"]}),
                **hub_totals(indexes[run["run_id"]], attempts, hub, before),
            }
        )
    return results


def main() -> None:
    """Read the three source exports and write the dataset as JSON Lines."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("github", type=Path)
    parser.add_argument("usage", type=Path)
    args = parser.parse_args()
    sources = [
        json.loads(path.read_text(encoding="utf-8"))
        for path in (args.capture, args.github, args.usage)
    ]
    for row in dataset(*sources):
        print(json.dumps(row, separators=(",", ":"), ensure_ascii=True))


if __name__ == "__main__":
    main()
