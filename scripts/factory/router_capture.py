"""Export factory routing evidence from a local T3 Code state database."""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from itertools import groupby
from operator import itemgetter
from pathlib import Path
from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    from scripts.factory.loop_core import JsonObject
    from scripts.factory.router_types import (
        Attempt,
        Capture,
        HeadReceipts,
        PullLink,
        Run,
        RunTiming,
        SourceLink,
    )

RUNS = """
SELECT r.run_id, r.thread_id, r.ordinal, r.provider, r.provider_instance_id, r.status,
       r.requested_at, r.completed_at,
       json_extract(r.payload_json, '$.startedAt') AS started_at,
       json_extract(r.payload_json, '$.modelSelection') AS selection,
       json_extract(r.payload_json, '$.delegatedCompletion') IS NOT NULL AS delivery,
       t.title, json_extract(t.payload_json, '$.branch') AS branch,
       json_extract(t.payload_json, '$.pullRequests') AS links,
       (SELECT s.title FROM orchestration_v2_projection_turn_items i
        JOIN scheduled_tasks s ON s.task_id = json_extract(i.payload_json, '$.scheduledTaskId')
        WHERE i.run_id = r.run_id AND i.type = 'user_message'
        ORDER BY i.ordinal LIMIT 1) AS schedule,
       (SELECT CASE
           WHEN lower(json_extract(i.payload_json, '$.failure.message')) LIKE '%credit balance%'
             OR json_extract(i.payload_json, '$.failure.code') = 'billing_error' THEN 'billing'
           WHEN json_extract(i.payload_json, '$.failure.class') IN
                ('usage_limit', 'provider_error', 'transport_error', 'validation_error')
           THEN json_extract(i.payload_json, '$.failure.class')
         END
        FROM orchestration_v2_projection_turn_items i
        WHERE i.run_id = r.run_id AND i.type = 'error' AND i.updated_at < :before
        ORDER BY i.ordinal DESC LIMIT 1) AS failure
FROM orchestration_v2_projection_runs r
JOIN orchestration_v2_projection_threads t USING (thread_id)
WHERE t.project_id = :project AND t.deleted_at IS NULL
  AND r.requested_at >= :since AND r.requested_at < :before
ORDER BY r.requested_at, r.run_id
"""

EARLIER_RUNS = """
SELECT r.run_id, r.thread_id, r.completed_at,
       json_extract(r.payload_json, '$.startedAt') AS started_at
FROM orchestration_v2_projection_runs r
JOIN orchestration_v2_projection_threads t USING (thread_id)
WHERE t.project_id = :project AND t.deleted_at IS NULL
  AND r.requested_at < :since
  AND (r.completed_at IS NULL OR r.completed_at > :since)
  AND json_extract(r.payload_json, '$.startedAt') < :before
ORDER BY r.requested_at, r.run_id
"""

ATTEMPTS = """
SELECT a.run_id, r.thread_id, a.attempt_id, a.provider,
       json_extract(a.payload_json, '$.nativeThreadId') AS session,
       json_extract(a.payload_json, '$.startedAt') AS started,
       json_extract(a.payload_json, '$.completedAt') AS ended
FROM orchestration_v2_projection_run_attempts a
LEFT JOIN orchestration_v2_projection_runs r USING (run_id)
"""

HEAD_EVIDENCE = """
SELECT payload_json
FROM orchestration_v2_projection_turn_items
WHERE run_id = ? AND updated_at < ? AND status = 'completed' AND type = 'dynamic_tool'
  AND json_extract(payload_json, '$.toolName') IN
      ('t3-code.pull_request_merge', 'mcp__t3-code__pull_request_merge')
"""

FULL_SHA = re.compile(r"[0-9a-f]{40}")

ROUTES = {
    "claudeAgent": "claude",
    "claudeAgent_2": "claude",
    "codex": "codex",
    "antigravity": "antigravity",
}


ROLE_PREFIXES = {
    "worker": ("factory: issue ", "factory worker:", "worker:"),
    "judge": ("factory friction judge:", "friction judge cycle", "judge:"),
    "loop": (
        "factory self-improvement loop:",
        "factory improvement loop cycle",
        "sol-loop round ",
        "loop:",
    ),
    "orchestrator": ("orchestrator:",),
    "verify": ("verify ", "verify:", "verification:"),
}


def task_class(title: str, schedule: str | None) -> str:
    """Use role markers and scheduled task names as recorded by T3.

    Returns:
        The first matching role or other for unclassified work.
    """
    if schedule == "Factory issue dispatcher cycle":
        return "orchestrator"
    label = (schedule or title).casefold()
    for role, prefixes in ROLE_PREFIXES.items():
        embedded = role == "orchestrator" and " orchestrator:" in label
        if label.startswith(prefixes) or embedded:
            return role
    return "other"


def route(selection: str | None) -> tuple[str | None, str | None]:
    """Read the run's selection.

    Returns:
        The selected model and explicit effort, with nulls for missing values.
    """
    model_selection = json.loads(selection or "{}")
    options = model_selection.get("options") or []
    if isinstance(options, list):
        options = {option["id"]: option.get("value") for option in options}
    effort = options.get("reasoningEffort") or options.get("effort")
    return model_selection.get("model"), effort if isinstance(effort, str) else None


def merge_receipt(args: JsonObject, result: JsonObject) -> tuple[int, str] | None:
    """Read a recorded forge merge action.

    Returns:
        The PR number and checked head of an immediate single-PR merge.
    """
    sha, number = args.get("expectedHeadSha"), result.get("number")
    immediate = not (args.get("auto") or args.get("stack"))
    matching_pr = args.get("number", number) == number
    github = (
        result.get("host") == "github.com" and result.get("repository") == "rjmurillo/ai-agents"
    )
    merged = result.get("state") == "merged" and github
    valid_sha = isinstance(sha, str) and bool(FULL_SHA.fullmatch(sha))
    if not (immediate and matching_pr and merged and isinstance(number, int) and valid_sha):
        return None
    return number, cast("str", sha)


def head_receipts(connection: sqlite3.Connection, run: Run, before: str) -> HeadReceipts:
    """Reduce recorded forge merge actions to PR numbers and checked heads.

    Returns:
        Exact merge actions, with tool text omitted.
    """
    start, end = run["started_at"], run["completed_at"]
    if not (
        start
        and end
        and any(
            link["source"] in {"agent", "created"} and start <= link["linkedAt"] < end
            for link in run["links"]
        )
    ):
        return {}
    merges = {}
    for (payload_json,) in connection.execute(HEAD_EVIDENCE, (run["run_id"], before)):
        item = cast("JsonObject", json.loads(payload_json))
        args, result = item.get("input"), item.get("output")
        if isinstance(args, dict) and isinstance(result, dict):
            receipt = merge_receipt(args, result)
            if receipt is not None:
                number, sha = receipt
                merges[str(number)] = sha
    return {"merges": merges}


def is_factory_link(link: SourceLink) -> bool:
    """Tell whether a PR link names the public repository of the factory.

    Returns:
        True for a PR of ``rjmurillo/ai-agents`` on GitHub.
    """
    repository = str(link.get("repository", "")).lower()
    return link.get("host") == "github.com" and repository == "rjmurillo/ai-agents"


def pull_links(payload: str | None, before: str) -> list[PullLink]:
    """Read explicit ai-agents PR links from a thread snapshot.

    Returns:
        The links observed before the cutoff and their terminal timestamps.
    """
    links = cast("list[SourceLink]", json.loads(payload or "[]"))
    return [
        {
            "number": link["number"],
            "source": link.get("source"),
            "linkedAt": link["linkedAt"],
            "snapshot": {
                "closedAt": snapshot.get("closedAt"),
                "mergedAt": snapshot.get("mergedAt"),
            },
        }
        for link in links
        if is_factory_link(link)
        and (link.get("linkedAt") or before) < before
        and isinstance(link.get("number"), int)
        for snapshot in [link.get("snapshot") or {}]
    ]


def capture(database: Path, project: str, since: str, before: str) -> Capture:
    """Read the source fields in one read-only SQLite snapshot.

    Returns:
        Run evidence and private provider attempt windows for the selected project.
    """
    args = {"project": project, "since": since, "before": before}
    with closing(sqlite3.connect(f"{database.resolve().as_uri()}?mode=ro", uri=True)) as connection:
        connection.row_factory = sqlite3.Row
        connection.execute("BEGIN")
        runs = []
        for record in connection.execute(RUNS, args):
            model, effort = route(record["selection"])
            end = record["completed_at"]
            later = end is not None and end >= before
            run: Run = {
                "run_id": record["run_id"],
                "thread_id": record["thread_id"],
                "ordinal": record["ordinal"],
                "provider": record["provider"],
                "provider_instance_id": record["provider_instance_id"],
                "status": None if later else record["status"],
                "requested_at": record["requested_at"],
                "started_at": record["started_at"],
                "completed_at": None if later else end,
                "delivery": record["delivery"],
                "branch": record["branch"],
                "links": pull_links(record["links"], before),
                "failure": None if later else record["failure"],
                "task_class": task_class(record["title"], record["schedule"]),
                "model": model,
                "effort": effort,
                "head_receipts": {},
            }
            run["head_receipts"] = head_receipts(connection, run, before)
            runs.append(run)
        attempts = attempt_windows(connection, {run["run_id"] for run in runs}, before)
        earlier_runs = [
            cast("RunTiming", dict(row)) for row in connection.execute(EARLIER_RUNS, args)
        ]
    return {
        "since": since,
        "before": before,
        "project_id": project,
        "runs": runs,
        "attempts": attempts,
        "earlier_runs": earlier_runs,
    }


def attempt_windows(
    connection: sqlite3.Connection, run_ids: set[str], before: str
) -> list[Attempt]:
    """Compare native IDs against attempts in every local project.

    Returns:
        The selected runs' attempts, with a flag for a potentially ambiguous overlap
        and a flag for a provider session that another thread also used before the cutoff.
    """
    rows = list(connection.execute(ATTEMPTS))
    users: dict[str, set[str | None]] = {}
    for row in rows:
        if row["session"] and row["started"] and row["started"] < before:
            users.setdefault(row["session"], set()).add(row["thread_id"])
    attempts = [
        cast(
            "Attempt",
            {
                **{key: value for key, value in dict(row).items() if key != "thread_id"},
                "overlaps": False,
                "shared": len(users.get(row["session"], ())) > 1,
            },
        )
        for row in rows
        if row["run_id"] in run_ids
    ]
    live = sorted(
        (row for row in rows if row["session"] and row["started"] and row["started"] < before),
        key=itemgetter("session"),
    )
    by_session = {session: list(group) for session, group in groupby(live, itemgetter("session"))}
    for attempt in attempts:
        start, end = attempt["started"], attempt["ended"]
        session = attempt["session"]
        attempt["overlaps"] = bool(
            start
            and end
            and session
            and any(
                other["attempt_id"] != attempt["attempt_id"]
                and other["started"] < end
                and start < (other["ended"] or before)
                for other in by_session.get(session, ())
            )
        )
    return sorted(attempts, key=itemgetter("run_id", "attempt_id"))


def utc_timestamp(value: str) -> str:
    """Normalize a timestamp into T3's millisecond UTC format.

    Returns:
        A millisecond-resolution UTC timestamp.

    Raises:
        argparse.ArgumentTypeError: If the timestamp is invalid or lacks an offset.
    """
    try:
        stamp = datetime.fromisoformat(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError(str(error)) from error
    if stamp.tzinfo is None:
        msg = "timestamp requires a UTC offset"
        raise argparse.ArgumentTypeError(msg)
    return stamp.astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def main() -> None:
    """Write the private collection input to standard output."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--project", required=True)
    parser.add_argument("--since", required=True, type=utc_timestamp)
    parser.add_argument("--before", required=True, type=utc_timestamp)
    args = parser.parse_args()
    if args.since >= args.before:
        parser.error("--since must precede --before")
    print(json.dumps(capture(args.database, args.project, args.since, args.before)))


if __name__ == "__main__":
    main()
