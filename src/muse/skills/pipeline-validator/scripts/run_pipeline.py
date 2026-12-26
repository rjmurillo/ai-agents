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
detached HEAD, run of another commit, id of no validation pipeline); 2 a config STOP; 3 an Azure DevOps STOP
(run canceled, time limit, API error); 4 an auth failure.
"""

from __future__ import annotations

import calendar
import re
import sys
import time
from pathlib import Path
from typing import TYPE_CHECKING

# The locator runs this under python3 -I, which leaves the script folder out of sys.path.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from pv_ado import (
    COMMON_REASONS,
    RUN_ID,
    Parser,
    StopError,
    Target,
    as_dict,
    as_list,
    az,
    az_dict,
    bounded_int,
    int_field,
    script_main,
)
from pv_exec import Budget
from pv_pipelines import classify_pipeline, list_pipelines
from pv_protocol import MAX_LOG_LINE_CHARS, Json, JsonValue, Result, clean, write_detail

if TYPE_CHECKING:
    import argparse

SCRIPT = "run_pipeline.py"
MAX_ATTEMPTS = 4  # the first run plus three retries
REASONS = COMMON_REASONS | {
    "head-not-pushed",
    "pipeline-not-listed",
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
INVALID_RE = re.compile(r"pipeline is not valid|\(line: \d+, col: \d+", re.IGNORECASE)
TIME_RE = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d")


def build_parser() -> Parser:
    """Declare the arguments.

    Returns:
        The parser.
    """
    parser = Parser(SCRIPT)
    parser.add_argument("--pipeline-id", type=RUN_ID, required=True)
    parser.add_argument("--run-id", type=RUN_ID)
    parser.add_argument("--attempt", type=bounded_int(1, MAX_ATTEMPTS), default=1)
    parser.add_argument("--auto-trigger-wait", type=bounded_int(0, 420), default=0)
    parser.add_argument("--poll-interval", type=bounded_int(10, 300), default=60)
    parser.add_argument("--timeout-minutes", type=bounded_int(1, 720), default=180)
    return parser


def check_pipeline(target: Target, pipeline_id: int) -> None:
    """Refuse an id that is no PR or Buddy pipeline of this repository.

    A wrong id could start an official release.

    Raises:
        StopError: Detection would not print the id.
    """
    known = {
        number for number, name in list_pipelines(target) if classify_pipeline(name, target.repo)
    }
    if pipeline_id not in known:
        detail = f"{pipeline_id} is no enabled PR or Buddy pipeline of {target.repo}"
        raise StopError(1, "pipeline-not-listed", detail)


def head_run(args: argparse.Namespace, target: Target, branch: str, head: str) -> Json:
    """Find the newest run of the pipeline on ``head``.

    Returns:
        The run, or an empty dict.
    """
    runs = az(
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
    on_head = (run for run in map(as_dict, as_list(runs)) if run.get("sourceVersion") == head)
    return next(on_head, {})


def show_run(target: Target, run_id: int) -> Json:
    """Read one run.

    Returns:
        The run.
    """
    return az_dict(["pipelines", "runs", "show", f"--id={run_id}", *target.scope])


def choose_run(
    args: argparse.Namespace, target: Target, branch: str, head: str
) -> tuple[Json, str]:
    """Skip, resume, adopt an automatic trigger, or queue.

    Returns:
        The run and the action.
    """
    check_pipeline(target, args.pipeline_id)
    latest = head_run(args, target, branch, head)
    if latest and latest.get("status") != "completed":
        return latest, "resumed"
    if latest.get("result") == "succeeded":
        return latest, "skipped"
    waited = 0
    spare = args.poll_interval + END_MARGIN_SECONDS
    while waited < args.auto_trigger_wait and Budget.remaining() > spare:
        step = min(args.poll_interval, args.auto_trigger_wait - waited)
        time.sleep(step)
        waited += step
        found = head_run(args, target, branch, head)
        if found and found.get("id") != latest.get("id"):
            return found, "auto-triggered"
    return queue_run(args, target, branch, head), "queued"


def queue_run(args: argparse.Namespace, target: Target, branch: str, head: str) -> Json:
    """Queue one run on ``head``. A pipeline file that is not valid is a failed attempt.

    Returns:
        The queued run.

    Raises:
        StopError: Azure DevOps refused the run.
    """
    try:
        return az_dict(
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
        errors = [
            line.strip() for line in exc.failure.output.splitlines() if INVALID_RE.search(line)
        ]
        if not errors:
            raise
        reason = "retries-exhausted" if args.attempt == MAX_ATTEMPTS else "pipeline-invalid"
        raise StopError(1, reason, errors[0]) from None


def watched_run(args: argparse.Namespace, target: Target, head: str) -> Json:
    """Read the run that ``--run-id`` names.

    Returns:
        The run.

    Raises:
        StopError: It belongs to another pipeline or commit.
    """
    run = show_run(target, args.run_id)
    pipeline = as_dict(run.get("definition")).get("id")
    if pipeline != args.pipeline_id or run.get("sourceVersion") != head:
        detail = f"run {args.run_id} is pipeline {pipeline} on commit {run.get('sourceVersion')}"
        raise StopError(1, "run-mismatch", detail)
    return run


def age_seconds(run: Json) -> float:
    """Measure the time since Azure DevOps queued the run. Its times are in UTC.

    Returns:
        The seconds.

    Raises:
        StopError: The run carries no queue time.
    """
    match = TIME_RE.match(str(run.get("queueTime") or ""))
    if not match:
        raise StopError(3, "ado-error", "the run entry has no queueTime")
    return time.time() - calendar.timegm(time.strptime(match.group(), "%Y-%m-%dT%H:%M:%S"))


def watch(args: argparse.Namespace, target: Target, run: Json) -> Json:
    """Poll until the run completes or this call's time is spent.

    Returns:
        The completed run, or an empty dict when the time is spent.

    Raises:
        StopError: The run is past its time limit, or its state cannot be read.
    """
    run_id = int_field(run, "id", "the run entry")
    errors = 0
    while run.get("status") != "completed":
        if age_seconds(run) > args.timeout_minutes * 60:
            state = run.get("status")
            detail = f"run {run_id} is still {state} after {args.timeout_minutes} minutes"
            raise StopError(3, "poll-timeout", detail)
        if Budget.remaining() < args.poll_interval + END_MARGIN_SECONDS:
            return {}
        time.sleep(args.poll_interval)
        try:
            run = show_run(target, run_id)
            errors = 0
        except StopError as exc:
            errors += 1
            if exc.failure.reason != "ado-error" or errors == MAX_POLL_ERRORS:
                raise
    return run


def invoke(target: Target, resource: str, run_id: int, *route: str) -> tuple[Json, str]:
    """Read one build resource.

    Returns:
        Its JSON object, then an empty string or why the read failed.
    """
    try:
        found = az_dict(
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
    except StopError as exc:
        return {}, clean(f"{exc.failure.reason} {exc.failure.detail}")
    return found, ""


def log_tail(target: Target, run_id: int, record: Json) -> list[str]:
    """Read the last lines of a task log.

    Returns:
        The cleaned lines, or one line that says why there are none.
    """
    log_id = as_dict(record.get("log")).get("id")
    if not log_id:
        return ["(this task has no log)"]
    log, why = invoke(target, "logs", run_id, f"logId={log_id}")
    lines = as_list(log.get("value"))[-LOG_TAIL_LINES:]
    tail = [clean(line, MAX_LOG_LINE_CHARS) for line in lines]
    return tail or [f"(no log lines: {why or 'the log is empty'})"]


def issue_line(kind: JsonValue, issue: Json) -> str:
    """Format one error or warning that Azure DevOps recorded.

    Returns:
        The cleaned line.
    """
    return f"{clean(kind)}: {clean(issue.get('message', ''), MAX_LOG_LINE_CHARS)}"


def failed_tasks(records: list[JsonValue]) -> list[Json]:
    """Pick the failed tasks of a run timeline, or its failed jobs when no task failed.

    Returns:
        The records, first started first.
    """
    failed = [record for record in map(as_dict, records) if record.get("result") == "failed"]
    tasks = [record for record in failed if record.get("type") == "Task"] or failed
    return sorted(tasks, key=lambda record: str(record.get("startTime") or ""))


def report_failure(target: Target, run: Json, result: Result) -> None:
    """Print the failed tasks, and write their errors and log tails to a detail file."""
    run_id = int_field(run, "id", "the run entry")
    # Set when Azure DevOps refused the pipeline file of a run that never started a task.
    refusals = [
        issue_line("error", item)
        for item in map(as_dict, as_list(run.get("validationResults")))
        if item.get("result") == "error"
    ]
    timeline, why = invoke(target, "timeline", run_id)
    records = timeline.get("records")
    if not isinstance(records, list) and not refusals:
        result.add("FAILURE_FILE", "unavailable")
        result.add("FAILURE_REASON", why or "the run has no timeline")
        return
    tasks = failed_tasks(as_list(records))
    result.add("FAILED_TASK_COUNT", len(tasks))
    detail = list(refusals)
    for index, record in enumerate(tasks):
        name = clean(record.get("name", ""))
        if index < MAX_FAILED_TASK_LINES:
            result.add("FAILED_TASK", name)
        detail.append(f"== failed task {index + 1}: {name}")
        issues = map(as_dict, as_list(record.get("issues")))
        detail.extend(issue_line(issue.get("type", ""), issue) for issue in issues if issue)
        if index < MAX_LOGS:
            detail.append(f"-- last {LOG_TAIL_LINES} log lines")
            detail.extend(log_tail(target, run_id, record))
    path = write_detail("pipeline-failure", "\n".join(detail) + "\n", target.root)
    result.add("FAILURE_FILE", path)
    if path == "unavailable":
        result.add("FAILURE_REASON", "the scratch folder cannot be written")


def check_pushed(target: Target, branch: str, head: str) -> None:
    """Refuse to run pipelines on a commit that ``origin`` does not hold.

    Raises:
        StopError: ``origin`` holds another commit.
    """
    if target.origin_head(branch) == head:
        return
    target.fetch(branch)
    if target.origin_head(branch) != head:
        raise StopError(1, "head-not-pushed", f"origin/{branch} does not point at HEAD")


def end_failed(args: argparse.Namespace, target: Target, run: Json, result: Result) -> Result:
    """End on the STOP of a run that completed without success.

    Returns:
        The ended result.
    """
    summary = f"run {run.get('id')} {run.get('result') or 'unknown'}"
    if run.get("result") == "canceled":
        return result.stop("run-canceled", 3, summary)
    report_failure(target, run, result)
    result.add("RETRIES_LEFT", MAX_ATTEMPTS - args.attempt)
    if args.attempt == MAX_ATTEMPTS:
        return result.stop("retries-exhausted", 1, f"{summary} on the last attempt")
    return result.stop("run-failed", 1, summary)


def run_pipeline(args: argparse.Namespace, target: Target, result: Result) -> Result:
    """Get a run on HEAD and watch it.

    Returns:
        The ended result.
    """
    branch = target.branch()
    head = target.head()
    result.add("PIPELINE_ID", args.pipeline_id)
    result.add("HEAD_SHA", head)
    result.add("ATTEMPT", args.attempt)
    check_pushed(target, branch, head)
    if args.run_id:
        run, action = watched_run(args, target, head), "watched"
    else:
        run, action = choose_run(args, target, branch, head)
    run_id = int_field(run, "id", "the run entry")
    result.add("ACTION", action)
    result.add("RUN_ID", run_id)
    result.add("RUN_URL", target.run_url(run_id))
    done = watch(args, target, run)
    if not done:
        return result.next("wait")
    result.add("RUN_REASON", done.get("reason") or "unknown")
    result.add("RESULT", done.get("result") or "unknown")
    if done.get("result") == "succeeded":
        return result.next("next-pipeline")
    return end_failed(args, target, done, result)


if __name__ == "__main__":
    sys.exit(script_main(build_parser(), REASONS, run_pipeline, sys.argv[1:]))
