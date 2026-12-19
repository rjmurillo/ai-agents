"""Export factory routing evidence from a local T3 Code state database."""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
from collections import defaultdict
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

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

ATTEMPTS = """
SELECT a.run_id, a.attempt_id, a.provider,
       json_extract(a.payload_json, '$.nativeThreadId') AS session,
       json_extract(a.payload_json, '$.startedAt') AS started,
       json_extract(a.payload_json, '$.completedAt') AS ended
FROM orchestration_v2_projection_run_attempts a
"""

HEAD_EVIDENCE = """
SELECT payload_json
FROM orchestration_v2_projection_turn_items
WHERE run_id = ? AND updated_at < ? AND status = 'completed'
  AND (
    (type = 'dynamic_tool' AND json_extract(payload_json, '$.toolName') IN
      ('t3-code.pull_request_merge', 'mcp__t3-code__pull_request_merge'))
    OR (type = 'command_execution' AND json_extract(payload_json, '$.exitCode') = 0
      AND (instr(json_extract(payload_json, '$.input'), 'git commit') > 0
           OR instr(json_extract(payload_json, '$.input'), 'rev-parse') > 0))
  )
"""

COMMIT_RESULT = re.compile(r"^\[(?P<branch>[^\n\]]+) (?P<sha>[0-9a-f]{7,40})\] ", re.MULTILINE)
FULL_SHA = re.compile(r"[0-9a-f]{40}")

ROUTES = {
    "claudeAgent": "claude",
    "claudeAgent_2": "claude",
    "codex": "codex",
    "antigravity": "antigravity",
}


def task_class(title: str, schedule: str | None) -> str:
    """Use role markers and scheduled task names as recorded by T3."""
    if schedule == "Factory issue dispatcher cycle":
        return "orchestrator"
    title = (schedule or title).casefold()
    if title.startswith(("factory: issue ", "factory worker:", "worker:")):
        return "worker"
    if title.startswith(("factory friction judge:", "friction judge cycle", "judge:")):
        return "judge"
    if title.startswith(
        (
            "factory self-improvement loop:",
            "factory improvement loop cycle",
            "sol-loop round ",
            "loop:",
        )
    ):
        return "loop"
    if title.startswith("orchestrator:") or " orchestrator:" in title:
        return "orchestrator"
    if title.startswith(("verify ", "verify:", "verification:")):
        return "verify"
    return "other"


def route(selection: str | None) -> tuple[str | None, str | None]:
    """Return the run's selected model and explicit effort, when recorded."""
    model_selection = json.loads(selection or "{}")
    options = model_selection.get("options") or []
    if isinstance(options, list):
        options = {option["id"]: option.get("value") for option in options}
    effort = options.get("reasoningEffort") or options.get("effort")
    return model_selection.get("model"), effort if isinstance(effort, str) else None


def head_receipts(
    connection: sqlite3.Connection, run: dict[str, Any], before: str
) -> dict[str, Any]:
    """Extract exact merge actions and locally created heads without exporting tool text."""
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
    prefixes: set[str] = set()
    checked: set[str] = set()
    merges = {}
    for (payload_json,) in connection.execute(HEAD_EVIDENCE, (run["run_id"], before)):
        item = json.loads(payload_json)
        args, result = item.get("input"), item.get("output")
        if isinstance(args, dict) and isinstance(result, dict):
            sha, number = args.get("expectedHeadSha"), result.get("number")
            if (
                isinstance(sha, str)
                and FULL_SHA.fullmatch(sha)
                and isinstance(number, int)
                and args.get("number", number) == number
                and not args.get("auto")
                and not args.get("stack")
                and result.get("state") == "merged"
                and result.get("repository") == "rjmurillo/ai-agents"
            ):
                merges[str(number)] = sha
        if isinstance(args, str) and isinstance(result, str):
            if "git commit" in args:
                prefixes.update(
                    match["sha"]
                    for match in COMMIT_RESULT.finditer(result)
                    if match["branch"] == run["branch"]
                )
            if re.search(r"\brev-parse\s+(?:--verify\s+)?HEAD\b", args):
                checked.update(line for line in result.splitlines() if FULL_SHA.fullmatch(line))
    return {
        "merges": merges,
        "commits": sorted(
            sha for sha in checked if any(sha.startswith(prefix) for prefix in prefixes)
        ),
    }


def capture(database: Path, project: str, since: str, before: str) -> dict[str, Any]:
    """Read run evidence and private session windows in one SQLite snapshot."""
    args = {"project": project, "since": since, "before": before}
    with closing(sqlite3.connect(f"{database.resolve().as_uri()}?mode=ro", uri=True)) as connection:
        connection.row_factory = sqlite3.Row
        connection.execute("BEGIN")
        runs = []
        for record in connection.execute(RUNS, args):
            run = dict(record)
            run["task_class"] = task_class(run.pop("title"), run.pop("schedule"))
            run["model"], run["effort"] = route(run.pop("selection"))
            run["links"] = [
                {field: link.get(field) for field in ("number", "source", "linkedAt", "snapshot")}
                for link in json.loads(run["links"] or "[]")
                if link.get("host") == "github.com"
                and str(link.get("repository", "")).lower() == "rjmurillo/ai-agents"
                and (link.get("linkedAt") or before) < before
            ]
            for link in run["links"]:
                snapshot = link.get("snapshot") or {}
                link["snapshot"] = {key: snapshot.get(key) for key in ("closedAt", "mergedAt")}
            if run["completed_at"] and run["completed_at"] >= before:
                run.update(status=None, completed_at=None, failure=None)
            run["head_receipts"] = head_receipts(connection, run, before)
            runs.append(run)
        attempts = attempt_windows(connection, {run["run_id"] for run in runs}, before)
    return {
        "since": since,
        "before": before,
        "project_id": project,
        "runs": runs,
        "attempts": attempts,
    }


def attempt_windows(
    connection: sqlite3.Connection, run_ids: set[str], before: str
) -> list[dict[str, Any]]:
    """Flag overlapping windows even when the other attempt is outside this project."""
    attempts = []
    by_session = defaultdict(list)
    for row in connection.execute(ATTEMPTS):
        if row["session"] and row["started"] and row["started"] < before:
            by_session[row["session"]].append(row)
        if row["run_id"] in run_ids:
            attempts.append(dict(row))
    for attempt in attempts:
        start, end = attempt["started"], attempt["ended"]
        attempt["overlaps"] = bool(
            start
            and end
            and any(
                other["attempt_id"] != attempt["attempt_id"]
                and other["started"] < end
                and start < (other["ended"] or before)
                for other in by_session[attempt["session"]]
            )
        )
    return sorted(attempts, key=lambda attempt: (attempt["run_id"], attempt["attempt_id"]))


def utc_timestamp(value: str) -> str:
    """Normalize a timestamp into T3's millisecond UTC format.

    Raises:
        argparse.ArgumentTypeError: If the timestamp is invalid or lacks an offset.
    """
    try:
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if stamp.tzinfo is None:
            msg = "timestamp requires a UTC offset"
            raise ValueError(msg)
    except ValueError as error:
        raise argparse.ArgumentTypeError(str(error)) from error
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
