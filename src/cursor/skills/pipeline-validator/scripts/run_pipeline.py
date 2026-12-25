#!/usr/bin/env python3
"""Run one Azure DevOps pipeline on the current commit and watch it.

Phase 2 of the pipeline-validator driver (ADR-127), called once per pipeline.
It skips a pipeline that already passed on ``HEAD``, resumes a run in progress
on ``HEAD``, waits for an automatic trigger when asked, or queues a new run.

One call watches for at most the shared call budget, then ends on
``NEXT: wait``. The next call passes ``--run-id``, which only watches that run
and never queues one, so a run that fails between two calls is reported and
not replaced. The time limit counts from the moment Azure DevOps queued the
run, so it holds across calls.

Exit codes (ADR-035): 0 ``NEXT: next-pipeline`` or ``NEXT: wait``; 1 a logic
STOP (run failed, pipeline file not valid, retries exhausted, HEAD not pushed,
detached HEAD, run of another commit); 2 a config STOP; 3 an Azure DevOps STOP (run canceled, time
limit, API error); 4 an auth failure.
"""

from __future__ import annotations

import argparse
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# The locator runs this under python3 -I, which leaves the script folder out of sys.path.
sys.path.insert(0, str(Path(__file__).resolve().parent))

import _pv_exec
from _pv_ado import COMMON_REASONS, RUN_ID, Parser, StopError, Target, bounded_int, script_main
from _pv_protocol import MAX_LOG_LINE_CHARS, Result, clean, write_detail

SCRIPT = "run_pipeline.py"
MAX_ATTEMPTS = 4  # the first run plus three retries
REASONS = COMMON_REASONS | {
    "head-not-pushed",
    "run-mismatch",
    "run-failed",
    "pipeline-invalid",
    "retries-exhausted",
    "run-canceled",
    "poll-timeout",
}
MAX_FAILED_TASK_LINES = 20
MAX_POLL_ERRORS = 3  # in a row; a long watch makes over 100 queries
MAX_LOGS = 5
LOG_TAIL_LINES = 100
# Time kept free for one more status query and the failure report.
END_MARGIN_SECONDS = 60
# How Azure DevOps words a pipeline file it refuses to queue.
_INVALID_RE = re.compile(r"pipeline is not valid|\(line: \d+, col: \d+", re.IGNORECASE)
_TIME_RE = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d")


def build_parser() -> Parser:
    parser = Parser(SCRIPT)
    parser.add_argument("--pipeline-id", type=RUN_ID, required=True)
    parser.add_argument("--run-id", type=RUN_ID)
    parser.add_argument("--attempt", type=bounded_int(1, MAX_ATTEMPTS), default=1)
    parser.add_argument("--auto-trigger-wait", type=bounded_int(0, 420), default=0)
    parser.add_argument("--poll-interval", type=bounded_int(10, 300), default=60)
    parser.add_argument("--timeout-minutes", type=bounded_int(1, 720), default=180)
    return parser


def _head_run(args: argparse.Namespace, target: Target, branch: str, head: str) -> dict[str, Any]:
    """Return the newest run of the pipeline on ``head``, or an empty dict."""
    runs = target.az(
        [
            "pipelines",
            "runs",
            "list",
            f"--pipeline-ids={args.pipeline_id}",
            f"--branch=refs/heads/{branch}",
            "--query-order=QueueTimeDesc",
            "--top=20",
            *target.scope,
        ]
    )
    for run in runs if isinstance(runs, list) else []:
        if isinstance(run, dict) and run.get("sourceVersion") == head:
            return run
    return {}


def _show(target: Target, run_id: int) -> dict[str, Any]:
    return target.az_dict(["pipelines", "runs", "show", f"--id={run_id}", *target.scope])


def _id_of(run: dict[str, Any]) -> int:
    value = run.get("id")
    if not isinstance(value, int):
        raise StopError("ado-error", 3, "the run entry has no integer id")
    return value


def _choose_run(
    args: argparse.Namespace, target: Target, branch: str, head: str
) -> tuple[dict[str, Any], str]:
    """Return (run, action): skip, resume, adopt an automatic trigger, or queue."""
    latest = _head_run(args, target, branch, head)
    if latest and latest.get("status") != "completed":
        return latest, "resumed"
    if latest.get("result") == "succeeded":
        return latest, "skipped"
    waited = 0
    spare = args.poll_interval + END_MARGIN_SECONDS
    while waited < args.auto_trigger_wait and _pv_exec.remaining_seconds() > spare:
        step = min(args.poll_interval, args.auto_trigger_wait - waited)
        time.sleep(step)
        waited += step
        found = _head_run(args, target, branch, head)
        if found and found.get("id") != latest.get("id"):
            return found, "auto-triggered"
    return _queue(args, target, branch, head), "queued"


def _queue(args: argparse.Namespace, target: Target, branch: str, head: str) -> dict[str, Any]:
    """Queue one run on ``head``. A pipeline file that is not valid is a failed attempt."""
    try:
        return target.az_dict(
            [
                "pipelines",
                "run",
                f"--id={args.pipeline_id}",
                f"--branch=refs/heads/{branch}",
                f"--commit-id={head}",
                *target.scope,
            ]
        )
    except StopError as exc:
        # Read before the mapped reason: "Line: 403" in a YAML error looks like an auth failure.
        errors = [line.strip() for line in exc.output.splitlines() if _INVALID_RE.search(line)]
        if not errors:
            raise
        last = args.attempt == MAX_ATTEMPTS
        raise StopError("retries-exhausted" if last else "pipeline-invalid", 1, errors[0]) from None


def _watched_run(args: argparse.Namespace, target: Target, head: str) -> dict[str, Any]:
    """Return the run ``--run-id`` names, or raise StopError when it is not this one's."""
    run = _show(target, args.run_id)
    definition = run.get("definition")
    pipeline = definition.get("id") if isinstance(definition, dict) else None
    if pipeline != args.pipeline_id or run.get("sourceVersion") != head:
        raise StopError(
            "run-mismatch",
            1,
            f"run {args.run_id} is pipeline {pipeline} on commit {run.get('sourceVersion')}",
        )
    return run


def _age_seconds(run: dict[str, Any]) -> float:
    """Seconds since Azure DevOps queued the run. Its times are in UTC."""
    match = _TIME_RE.match(str(run.get("queueTime") or ""))
    if not match:
        raise StopError("ado-error", 3, "the run entry has no queueTime")
    queued = datetime.fromisoformat(match.group()).replace(tzinfo=timezone.utc)
    return (datetime.now(timezone.utc) - queued).total_seconds()


def _watch(args: argparse.Namespace, target: Target, run: dict[str, Any]) -> dict[str, Any] | None:
    """Poll until the run completes. Return None when this call's time is spent."""
    run_id = _id_of(run)
    errors = 0
    while run.get("status") != "completed":
        if _age_seconds(run) > args.timeout_minutes * 60:
            raise StopError(
                "poll-timeout",
                3,
                f"run {run_id} is still {run.get('status')} after {args.timeout_minutes} minutes",
            )
        if _pv_exec.remaining_seconds() < args.poll_interval + END_MARGIN_SECONDS:
            return None
        time.sleep(args.poll_interval)
        try:
            run = _show(target, run_id)
            errors = 0
        except StopError as exc:
            errors += 1
            if exc.reason != "ado-error" or errors == MAX_POLL_ERRORS:
                raise
    return run


def _invoke(target: Target, resource: str, run_id: int, *route: str) -> dict[str, Any]:
    """Read one build resource. A failed read returns an empty dict."""
    try:
        return target.az_dict(
            [
                "devops",
                "invoke",
                "--area=build",
                f"--resource={resource}",
                "--route-parameters",
                f"project={target.project}",
                f"buildId={run_id}",
                *route,
                f"--organization={target.org}",
            ]
        )
    except StopError:
        return {}


def _log_tail(target: Target, run_id: int, record: dict[str, Any]) -> list[str]:
    log = record.get("log")
    log_id = log.get("id") if isinstance(log, dict) else None
    if not isinstance(log_id, int):
        return ["(this task has no log)"]
    lines = _invoke(target, "logs", run_id, f"logId={log_id}").get("value")
    if not isinstance(lines, list):
        return ["(the log could not be read)"]
    return [clean(line, MAX_LOG_LINE_CHARS) for line in lines[-LOG_TAIL_LINES:]]


def _validation_errors(run: dict[str, Any]) -> list[str]:
    """Return why Azure DevOps refused the pipeline file of a run that never started a task."""
    return [
        f"error: {clean(item.get('message', ''), MAX_LOG_LINE_CHARS)}"
        for item in run.get("validationResults") or []
        if isinstance(item, dict) and item.get("result") == "error"
    ]


def _report_failure(target: Target, run: dict[str, Any], result: Result) -> None:
    """Print the failed tasks, and write their errors and log tails to a detail file."""
    run_id = _id_of(run)
    detail = _validation_errors(run)
    records = _invoke(target, "timeline", run_id).get("records")
    if not isinstance(records, list):
        if not detail:
            result.add("FAILURE_FILE", "unavailable")
            return
        records = []
    failed = [r for r in records if isinstance(r, dict) and r.get("result") == "failed"]
    tasks = [r for r in failed if r.get("type") == "Task"] or failed
    tasks.sort(key=lambda record: str(record.get("startTime") or ""))
    result.add("FAILED_TASK_COUNT", len(tasks))
    for index, record in enumerate(tasks):
        name = clean(record.get("name", ""))
        if index < MAX_FAILED_TASK_LINES:
            result.add("FAILED_TASK", name)
        detail.append(f"== failed task {index + 1}: {name}")
        for issue in record.get("issues") or []:
            if isinstance(issue, dict):
                text = clean(issue.get("message", ""), MAX_LOG_LINE_CHARS)
                detail.append(f"{clean(issue.get('type', ''))}: {text}")
        if index < MAX_LOGS:
            detail.append(f"-- last {LOG_TAIL_LINES} log lines")
            detail.extend(_log_tail(target, run_id, record))
    result.add(
        "FAILURE_FILE", write_detail("pipeline-failure", "\n".join(detail) + "\n", target.root)
    )


def _check_pushed(target: Target, branch: str, head: str) -> None:
    pushed = target.git("rev-parse", "--verify", "--quiet", f"refs/remotes/origin/{branch}")
    if pushed.code != 0 or pushed.stdout.strip() != head:
        raise StopError("head-not-pushed", 1, f"origin/{branch} does not point at HEAD")


def run_pipeline(args: argparse.Namespace, target: Target, result: Result) -> Result:
    branch = target.branch()
    head = target.head()
    result.add("PIPELINE_ID", args.pipeline_id)
    result.add("HEAD_SHA", head)
    result.add("ATTEMPT", args.attempt)
    _check_pushed(target, branch, head)
    if args.run_id:
        run, action = _watched_run(args, target, head), "watched"
    else:
        run, action = _choose_run(args, target, branch, head)
    run_id = _id_of(run)
    result.add("ACTION", action)
    result.add("RUN_ID", run_id)
    result.add("RUN_URL", target.run_url(run_id))
    done = _watch(args, target, run)
    if done is None:
        return result.next("wait")
    result.add("RUN_REASON", done.get("reason") or "unknown")
    outcome = str(done.get("result") or "unknown")
    result.add("RESULT", outcome)
    if outcome == "succeeded":
        return result.next("next-pipeline")
    if outcome == "canceled":
        raise StopError("run-canceled", 3, f"run {run_id} was canceled")
    _report_failure(target, done, result)
    result.add("RETRIES_LEFT", MAX_ATTEMPTS - args.attempt)
    if args.attempt == MAX_ATTEMPTS:
        raise StopError("retries-exhausted", 1, f"run {run_id} {outcome} on the last attempt")
    raise StopError("run-failed", 1, f"run {run_id} {outcome}")


def main(argv: list[str] | None = None) -> int:
    return script_main(
        sys.argv[1:] if argv is None else argv, build_parser(), REASONS, run_pipeline
    )


if __name__ == "__main__":
    sys.exit(main())
