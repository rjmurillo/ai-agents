"""Measure the tokens that factory workers used for each merged PR.

Both commands read a private capture from ``router_capture.py``. ``calls`` prints the hub
queries, and ``report`` joins their rows. ``.project-toolkit/factory/router/ANALYSIS.md``,
section "Tokens per merged PR", owns the method.

Usage:
    python -m scripts.factory.merge_tokens calls CAPTURE > HUB_CALLS
    python -m scripts.factory.merge_tokens report CAPTURE USAGE
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple, cast

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.factory.router_capture import ROUTES
from scripts.factory.router_hub import hub_queries
from scripts.factory.router_report import LIVE_SINCE, TOKEN_FIELDS, hub_window

if TYPE_CHECKING:
    from collections.abc import Sequence

    from scripts.factory.loop_core import JsonObject
    from scripts.factory.router_types import Attempt, Capture, HubRow, Run

# Reasoning tokens are part of the output tokens, so the total leaves them out.
BUCKETS = tuple(name for name in TOKEN_FIELDS if name != "reasoning_tokens")


class Delivery(NamedTuple):
    """Worker threads that share merged PRs, so their tokens cannot be split by PR."""

    threads: set[str]
    prs: set[int]


def merged_links(run: Run, capture: Capture) -> set[int]:
    """List the PRs that a run delivered and that merged inside the window.

    Returns:
        The PR numbers.
    """
    return {
        link["number"]
        for link in run["links"]
        if link["source"] in {"agent", "created"}
        and capture["since"] <= (link["snapshot"]["mergedAt"] or "") < capture["before"]
    }


def deliveries(capture: Capture) -> list[Delivery]:
    """Group the worker threads and the PRs that merged inside the window.

    Returns:
        One group per set of threads and PRs that no other group shares.
    """
    groups: list[Delivery] = []
    for run in capture["runs"]:
        merged = merged_links(run, capture)
        if run["task_class"] != "worker" or not merged:
            continue
        group = Delivery({run["thread_id"]}, merged)
        apart = []
        for other in groups:
            if other.threads & group.threads or other.prs & group.prs:
                group = Delivery(other.threads | group.threads, other.prs | group.prs)
            else:
                apart.append(other)
        groups = [*apart, group]
    return groups


def incomplete_threads(capture: Capture, groups: list[Delivery]) -> dict[str, str]:
    """Find the worker threads whose capture cannot hold all of their traffic.

    Returns:
        The reason for each thread ID.
    """
    reasons: dict[str, str] = {}
    first: dict[str, int] = {}
    others: set[int] = set()
    for run in capture["runs"]:
        thread = run["thread_id"]
        first[thread] = min(first.get(thread, run["ordinal"]), run["ordinal"])
        if run["task_class"] != "worker":
            others |= merged_links(run, capture)
    started = {attempt["run_id"] for attempt in merged_spans(capture)}
    for group in groups:
        for thread in group.threads:
            if first[thread] > 1:
                reasons[thread] = "a thread has runs before the window"
            elif group.prs & others:
                reasons[thread] = "a thread of another task class shares the PR"
            elif thread not in started:
                reasons[thread] = "a thread has no attempt that started"
    return reasons


def session_spans(capture: Capture, threads: set[str]) -> list[Attempt]:
    """Join the attempts of each thread, hub provider and session into one window.

    The window stops at the cutoff, also when the work went on.

    Work of the same session between two runs is inside the window. The hub knows no
    threads, so a session that two threads used counts as an overlap.

    Returns:
        One attempt per thread and session, with the thread ID in place of the run ID.
    """
    thread_of = {run["run_id"]: run["thread_id"] for run in capture["runs"]}
    before = capture["before"]
    spans: dict[tuple[str, str, str | None], Attempt] = {}
    for attempt in capture["attempts"]:
        thread, start = thread_of.get(attempt["run_id"]), attempt["started"]
        if thread not in threads or thread is None or start is None or start >= before:
            continue
        end = min(attempt["ended"] or before, before)
        # Two T3 providers can use one hub provider, and the hub query joins on that one.
        hub = ROUTES.get(attempt["provider"], attempt["provider"])
        span = spans.setdefault(
            (thread, hub, attempt["session"]), {**attempt, "run_id": thread, "ended": end}
        )
        span["started"] = min(cast("str", span["started"]), start)
        span["ended"] = max(cast("str", span["ended"]), end)
        span["overlaps"] = span["overlaps"] or attempt["overlaps"] or attempt["shared"]
    return list(spans.values())


def merged_spans(capture: Capture) -> list[Attempt]:
    """List the session windows of every worker thread with a merged PR.

    Returns:
        The windows, in the order that both commands use as window IDs.
    """
    return session_spans(capture, {t for group in deliveries(capture) for t in group.threads})


def report(capture: Capture, usage: list[HubRow]) -> JsonObject:
    """Divide the measured tokens by the count of the same measured merges.

    Args:
        capture: The private T3 capture.
        usage: The hub rows for the windows of ``merged_spans``.

    Returns:
        The window, the coverage, the token totals and the ratio.

    Raises:
        ValueError: When a usage row names no window or names one twice.
    """
    spans = merged_spans(capture)
    rows = {row[0]: row for row in usage}
    if len(rows) != len(usage) or not all(0 <= index < len(spans) for index in rows):
        message = "the usage rows do not belong to this capture: run calls again"
        raise ValueError(message)
    groups = deliveries(capture)
    unmeasured = incomplete_threads(capture, groups)
    tokens: dict[str, list[int]] = {}
    for index, span in enumerate(spans):
        row = rows.get(index)
        if not hub_window(span, capture["before"]) or cast("str", span["started"]) < LIVE_SINCE:
            unmeasured[span["run_id"]] = "a session has no window that can join to the hub"
        elif row is None:
            unmeasured[span["run_id"]] = "the hub has no request for a session"
        elif row[1] != row[2]:
            unmeasured[span["run_id"]] = "the hub holds a request twice"
        elif not any(buckets := [cast("int", row[3 + TOKEN_FIELDS.index(n)]) for n in BUCKETS]):
            unmeasured[span["run_id"]] = "the hub holds no tokens for a session"
        else:
            old = tokens.get(span["run_id"], [0] * len(BUCKETS))
            tokens[span["run_id"]] = [a + b for a, b in zip(old, buckets, strict=True)]
    measured = [group for group in groups if group.threads <= tokens.keys() - unmeasured.keys()]
    merges = sum(len(group.prs) for group in groups)
    covered = sum(len(group.prs) for group in measured)
    counted = [tokens[thread] for group in measured for thread in group.threads]
    totals = [sum(column) for column in zip(*counted, strict=True)] or [0] * len(BUCKETS)
    reasons = sorted({unmeasured[t] for g in groups for t in g.threads if t in unmeasured})
    billed = {thread for group in measured for thread in group.threads}
    failed = sum(rows[i][8] for i, span in enumerate(spans) if span["run_id"] in billed)
    ratio = round(sum(totals) / covered) if covered else None
    return cast(
        "JsonObject",
        {
            "since": capture["since"],
            "before": capture["before"],
            "merged_prs": merges,
            "measured_prs": covered,
            "tokens": sum(totals),
            **dict(zip(BUCKETS, totals, strict=True)),
            "failed_requests": failed,
            "tokens_per_merged_pr": ratio if covered == merges else None,
            "tokens_per_measured_pr": ratio,
            "unmeasured": reasons,
        },
    )


def main(argv: Sequence[str] | None = None) -> int:
    """Run one command.

    Returns:
        0 on success, 2 when an input file is missing or does not fit.
    """
    parser = argparse.ArgumentParser(description="Measure the tokens for each merged PR.")
    sub = parser.add_subparsers(dest="command", required=True)
    calls = sub.add_parser("calls", help="print one hub query per line, for the gateway")
    joined = sub.add_parser("report", help="join the hub rows and print the ratio")
    for command in (calls, joined):
        command.add_argument("capture", type=Path, help="private output of router_capture")
    joined.add_argument("usage", type=Path, help="JSON array with the rows of every hub query")
    args = parser.parse_args(argv)
    try:
        capture = cast("Capture", json.loads(args.capture.read_text(encoding="utf-8")))
        if args.command == "calls":
            for call in hub_queries({**capture, "attempts": merged_spans(capture)}):
                print(json.dumps(call))
        else:
            usage = cast("list[HubRow]", json.loads(args.usage.read_text(encoding="utf-8")))
            print(json.dumps(report(capture, usage), indent=2))
    except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
        print(f"error: cannot use the input: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
