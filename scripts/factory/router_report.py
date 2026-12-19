"""Join private T3, GitHub, and hub evidence into public router rows."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import defaultdict
from itertools import groupby
from operator import itemgetter
from pathlib import Path
from typing import TYPE_CHECKING, cast

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

if TYPE_CHECKING:
    from collections.abc import Sequence

    from scripts.factory.loop_core import Json, JsonObject
    from scripts.factory.router_types import (
        Attempt,
        AttributedPR,
        Capture,
        HubRow,
        PullLink,
        PullRequest,
        Run,
    )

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


def hub_window(attempt: Attempt, before: str) -> bool:
    """Check the recorded provider session and attempt window.

    Returns:
        True when the attempt can join to live proxy traffic.
    """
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


def pr_head_evidence(run: Run, link: PullLink, pr: PullRequest) -> str | None:
    """Match the terminal forge head against the run's tool receipts.

    Returns:
        The qualifying proof type, or None for an unbound head.
    """
    receipts = run["head_receipts"]
    head = pr["head_sha"]
    merges = receipts.get("merges")
    if merges and pr["state"] == "merged" and head == merges.get(str(link["number"])):
        return "exact_merge"
    commits = receipts.get("commits")
    return "local_commit" if commits and head in commits else None


def pr_candidate(
    run: Run, link: PullLink, pr: PullRequest, before: str
) -> tuple[Run, str, AttributedPR] | None:
    """Check the PR mapping and cutoff for one run.

    Returns:
        The candidate run, its PR close time, and the exact head evidence.
    """
    start, end = run["started_at"], run["completed_at"]
    head = pr["head_sha"]
    if not (start and end and head) or run["delivery"] or pr["state"] not in {"merged", "closed"}:
        return None
    snapshot = link["snapshot"]
    close = snapshot["mergedAt"] if pr["state"] == "merged" else snapshot["closedAt"]
    owns_link = link["source"] in {"agent", "created"} and run["branch"] == pr["head_branch"]
    if not close or not owns_link:
        return None
    linked_at = link["linkedAt"]
    if not start <= linked_at < end or not linked_at <= close < before:
        return None
    proof = pr_head_evidence(run, link, pr)
    if not proof:
        return None
    return (
        run,
        close,
        {
            "url": f"{PR_URL}{link['number']}",
            "state": pr["state"],
            "head_sha": head,
            "checks": pr["checks"],
            "head_evidence": proof,
        },
    )


def competing_run(run: Run, others: list[Run], close: str, before: str) -> bool:
    """Check for competing same-thread work during the PR's lifetime.

    Returns:
        True when another run could have contributed to the terminal head.
    """
    start = run["started_at"]
    return not start or any(
        other["run_id"] != run["run_id"]
        and other["started_at"] is not None
        and other["started_at"] <= close
        and (other["completed_at"] or before) > start
        for other in others
    )


def terminal_prs(
    runs: list[Run], pull_requests: dict[int, PullRequest], before: str
) -> dict[str, AttributedPR]:
    """Bind each unique, unambiguous terminal PR to its run.

    Returns:
        Exact-head PR evidence keyed by T3 run ID.
    """
    ordered = sorted(runs, key=itemgetter("thread_id"))
    by_thread = {thread: list(group) for thread, group in groupby(ordered, itemgetter("thread_id"))}
    candidates = [
        (link["number"], candidate)
        for run in runs
        for link in run["links"]
        if (pr := pull_requests.get(link["number"])) is not None
        if (candidate := pr_candidate(run, link, pr, before)) is not None
    ]
    candidates.sort(key=itemgetter(0))
    by_run: defaultdict[str, list[AttributedPR]] = defaultdict(list)
    for _, group in groupby(candidates, itemgetter(0)):
        entries = [entry for _, entry in group]
        if len(entries) == 1:
            run, close, attributed = entries[0]
            if not competing_run(run, by_thread[run["thread_id"]], close, before):
                by_run[run["run_id"]].append(attributed)
    return {run_id: prs[0] for run_id, prs in by_run.items() if len(prs) == 1}


def hub_totals(
    indexes: Sequence[int], attempts: list[Attempt], hub: dict[int, HubRow], before: str
) -> JsonObject:
    """Summarize recorded traffic across this run's windows.

    Returns:
        Token buckets, hub labels, and an explicit coverage category.
    """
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
        "hub_models": [
            model for model in sorted({model for row in valid for model in row[9]}) if model
        ],
        "hub_efforts": [
            effort for effort in sorted({effort for row in valid for effort in row[10]}) if effort
        ],
        **{
            field: sum(cast("int", row[position]) for row in valid) if valid else None
            for position, field in enumerate(TOKEN_FIELDS, start=3)
        },
        "cost_usd": None,
    }


def outcome(run: Run, pr: AttributedPR | None) -> tuple[str, str] | None:
    """Classify explicit terminal evidence.

    Returns:
        The outcome and its evidence class, or None if unknown.
    """
    if run["failure"] == "billing" and run["status"] in {"failed", "cancelled", "interrupted"}:
        return "failed", "provider_billing"
    if run["status"] == "failed":
        failure = run["failure"]
        if failure in PROVIDER_FAILURES:
            return "failed", failure if failure == "provider_error" else f"provider_{failure}"
        return "failed", "t3_failed"
    if run["status"] == "cancelled":
        return "cancelled", "t3_cancelled"
    if not pr or run["status"] != "completed":
        return None
    return ("merged" if pr["state"] == "merged" else "abandoned"), "github_pr"


def public_id(value: str, *, imported: bool) -> str:
    """Keep provider-native session IDs out of the public report.

    Returns:
        A stable opaque identifier for imports, or the original app ID.
    """
    if imported:
        return "import-sha256:" + hashlib.sha256(value.encode("utf-8")).hexdigest()
    return value


def hub_by_index(attempts: list[Attempt], usage: list[HubRow], before: str) -> dict[int, HubRow]:
    """Validate that recorded usage refers to eligible windows.

    Returns:
        Usage rows keyed by window index.

    Raises:
        ValueError: If gateway results contain conflicting or invalid window IDs.
    """
    eligible = {index for index, attempt in enumerate(attempts) if hub_window(attempt, before)}
    hub: dict[int, HubRow] = {}
    for row in usage:
        index = row[0]
        if index not in eligible:
            msg = f"hub result references ineligible window {index}"
            raise ValueError(msg)
        if index in hub and hub[index] != row:
            msg = f"hub results disagree for window {index}"
            raise ValueError(msg)
        hub[index] = row
    return hub


def dataset(
    extracted: Capture, github: list[PullRequest], usage: list[HubRow]
) -> list[dict[str, Json | AttributedPR]]:
    """Join the three private source exports.

    Returns:
        Public run rows, with unbound PR links kept as context.
    """
    runs = extracted["runs"]
    before = extracted["before"]
    attempts = extracted["attempts"]
    hub = hub_by_index(attempts, usage, before)
    prs = terminal_prs(runs, {pr["number"]: pr for pr in github}, before)
    ordered_attempts = sorted(enumerate(attempts), key=lambda pair: pair[1]["run_id"])
    indexes = {
        run_id: [index for index, _ in group]
        for run_id, group in groupby(ordered_attempts, key=lambda pair: pair[1]["run_id"])
    }
    results: list[dict[str, Json | AttributedPR]] = []
    for run in runs:
        pr = prs.get(run["run_id"])
        result, evidence = outcome(run, pr) or (None, None)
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
                "thread_pr_numbers": cast(
                    "list[Json]", sorted({link["number"] for link in run["links"]})
                ),
                **hub_totals(indexes.get(run["run_id"], ()), attempts, hub, before),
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
    extracted = cast("Capture", json.loads(args.capture.read_text(encoding="utf-8")))
    github = cast("list[PullRequest]", json.loads(args.github.read_text(encoding="utf-8")))
    usage = cast("list[HubRow]", json.loads(args.usage.read_text(encoding="utf-8")))
    for row in dataset(extracted, github, usage):
        print(json.dumps(row, separators=(",", ":"), ensure_ascii=True))


if __name__ == "__main__":
    main()
