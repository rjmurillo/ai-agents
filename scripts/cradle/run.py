"""Run one worker copy on one scenario and write down what it did."""

from __future__ import annotations

import base64
import json
import os
import secrets
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, NamedTuple

from scripts.cradle.proxy import GatewayLog, serving
from scripts.cradle.record import HTTP_OK, REPO_ROOT, SCHEMA_VERSION, TOKEN_FIELDS, Record
from scripts.cradle.sandbox import CradleError, Sandbox, check_sandbox, read_upstream
from scripts.cradle.settings import check_settings
from scripts.cradle.stream import read_transcript
from scripts.cradle.tree import Finished, Limit, collect_result, launch, prepare
from scripts.oneshot_cases.sandbox import SandboxError

if TYPE_CHECKING:
    from collections.abc import Mapping
    from threading import Event

    from scripts.cradle.scenario import Scenario
    from scripts.cradle.stream import Transcript
    from scripts.friction_judge.schema import JsonValue

TIMEOUT_SECONDS = 3600.0
STALLED = "failures of the gateway used up the time"
MAX_REQUESTS = 400
MAX_BUDGET_USD = 10.0
#: Claude Code keeps the dollar limit, but the worker can call the gateway without it.
#: So the proxy stops a run at about twice the limit. One dollar bought 277,000 and
#: 303,000 input tokens or their worth in the two committed records (claude-opus-5-6).
UNITS_PER_USD = 283_000
#: These two make the provider fetch pages. The proxy refuses them as well.
WEB_TOOLS = "WebSearch,WebFetch"
NO_RESULT: Mapping[str, JsonValue] = MappingProxyType(
    {"tree_sha": None, "diff": None, "diff_encoding": "utf-8", "changed_paths": None}
)
#: What a stream with a wrong type or a very deep value raises.
UNREADABLE = (AttributeError, KeyError, TypeError, ValueError, RecursionError)
NO_SETTINGS: Mapping[str, str] = MappingProxyType({})


class Subject(NamedTuple):
    """What runs: the model pick, the settings under test, and the limits."""

    model: str
    effort: str
    arm: str = "baseline"
    attempt: int = 1
    #: Environment settings that an experiment changes, such as the compaction window.
    settings: Mapping[str, str] = NO_SETTINGS
    max_budget_usd: float = MAX_BUDGET_USD
    max_requests: int = MAX_REQUESTS
    timeout: float = TIMEOUT_SECONDS


def worker_argv(subject: Subject) -> list[str]:
    """Build the Claude Code command. The brief comes in on stdin.

    Returns:
        The command line.
    """
    return [
        "/opt/cradle/bin/claude",
        "--print",
        *("--model", subject.model, "--effort", subject.effort),
        *("--setting-sources", "project"),
        *("--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}'),
        *("--permission-mode", "bypassPermissions", "--disallowedTools", WEB_TOOLS),
        *("--output-format", "stream-json", "--verbose", "--no-session-persistence"),
        *("--max-budget-usd", str(subject.max_budget_usd)),
    ]


def _session(script: Transcript) -> str:
    """
    Returns:
        The session of the worker's own harness, or nothing when it never started.
    """
    return str(script.start.get("session_id") or "")


def unseen_calls(script: Transcript, log: GatewayLog) -> list[Record]:
    """Find the calls of the worker's own harness that its stream does not show.

    A workflow does not show the calls of its agents, and a reply can hold a call that the
    harness never runs, such as an answer to a request for a summary.

    Returns:
        The id, the tool, and the model of each call.
    """
    seen, nested = {action["id"] for action in script.actions}, log.nested(_session(script))
    return [
        {"id": use, "tool": call.tool, "model": log.requests[call.row]["model"]}
        for use, call in log.tool_uses.items()
        if use not in seen and call.row not in nested
    ]


def judge_status(done: Finished, script: Transcript, log: GatewayLog) -> tuple[str, str]:
    """Say how the run ended. It says nothing about the answer.

    Returns:
        The status, and why.
    """
    result = script.result
    kind = str(result.get("subtype"))
    error = bool(result.get("is_error"))
    nested = log.nested(_session(script))
    sent = {use for use, call in log.tool_uses.items() if call.row not in nested}
    strays = {action["id"] for action in script.actions} - sent
    silence = f"no result, exit {done.code}: {done.stderr.strip()[-300:]}"
    broken = error and (kind == "success" or not script.actions)
    late = done.code is None
    #: The first line that holds decides.
    ends = (
        (done.fault, "infrastructure_error", done.fault),
        (late and log.stalled(done.wall_seconds), "infrastructure_error", STALLED),
        (late, "timed_out", f"stopped after {done.wall_seconds} s"),
        (strays, "infrastructure_error", "the stream has tool calls that the gateway never sent"),
        (log.starved(), "infrastructure_error", "failures of the gateway used up the run"),
        (log.exhausted, "budget_exhausted", "used all the model calls or tokens"),
        (kind == "error_max_budget_usd", "budget_exhausted", "used the dollar limit"),
        (not result, "infrastructure_error", silence),
        (broken, "infrastructure_error", str(result.get("result") or kind)[:300]),
        (error or kind != "success", "failed", kind),
    )
    return next(((status, why) for hit, status, why in ends if hit), ("completed", ""))


def _usage(log: GatewayLog, script: Transcript, wall: float) -> Record:
    """Add up the host-side log, so subagents count and the worker cannot change it.

    Returns:
        The ``usage`` part of a record.
    """
    totals: Record = {}
    for name in TOKEN_FIELDS:
        counts = [row[name] for row in log.requests if row["http_status"] == HTTP_OK]
        totals[name] = None if not counts or None in counts else sum(counts)
    cost = script.result.get("total_cost_usd")
    known = cost if isinstance(cost, int | float) else None
    return {**totals, "cost_usd": known, "wall_seconds": wall}


def _reasons(record: Record) -> dict[str, str]:
    """Explain each null that has no reason in its own row.

    Returns:
        The ``unmeasured`` part of a record.
    """
    cut = "a model reply ended before it reported tokens, or none arrived"
    fixed = {
        "subject.harness_version": "the run ended before the harness reported it",
        "final_message": "the run ended before a message",
        "usage.cost_usd": "the harness reports cost at the end of a run only",
        **{f"usage.{name}": cut for name in TOKEN_FIELDS},
    }
    held = {
        "subject.harness_version": record["subject"]["harness_version"],
        "final_message": record["final_message"],
        **{f"usage.{name}": value for name, value in record["usage"].items()},
    }
    reasons = {path: fixed[path] for path, value in held.items() if value is None}
    reasons |= {
        f"result.{name}": "the host could not read the final files"
        for name, value in record["result"].items()
        if value is None
    }
    reasons |= {
        f"inputs.{name}": "the run ended before the harness reported it"
        for name in ("tools", "skills")
        if record["inputs"][name] is None
    }
    if any(row["http_status"] is None for row in record["requests"]):
        reasons["requests[].http_status"] = "the run ended before the gateway answered"
    reasons |= {
        f"requests[].{name}": "the reply was an error or ended early"
        for name in TOKEN_FIELDS
        if any(row[name] is None for row in record["requests"])
    }
    if any(row["tokens_before"] is None for row in record["compactions"]):
        reasons["compactions[].tokens_before"] = "the harness did not report it"
    return reasons


def _swap(record: Record, old: str, new: str) -> Record:
    """Replace text in every string of a record.

    Returns:
        A changed copy.
    """
    before, after = (json.dumps(text, ensure_ascii=False)[1:-1] for text in (old, new))
    changed: Record = json.loads(json.dumps(record, ensure_ascii=False).replace(before, after))
    return changed


def publishable(record: Record, token: str) -> Record:
    """Take the host's home path out of the text. The diff keeps its bytes.

    A record that holds the gateway token means that the sandbox leaked, so the
    token is removed everywhere and the run does not count.

    Returns:
        A record that can be committed.
    """
    result = record["result"]
    cleaned = _swap(record, str(Path.home()), "~")
    cleaned["result"]["diff"] = result["diff"]
    safe = _swap(cleaned, token, "[removed]")
    if result["diff_encoding"] == "base64":
        raw = base64.b64decode(result["diff"]).replace(token.encode(), b"[removed]")
        safe["result"]["diff"] = base64.b64encode(raw).decode("ascii")
    if safe != cleaned:
        safe["status"] = "infrastructure_error"
        safe["status_detail"] = "the run saw the gateway token"
    return safe


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


class _Work(NamedTuple):
    """What one worker process got and what it left behind."""

    brief: str
    done: Finished
    log: GatewayLog
    result: Record
    started_at: str
    ended_at: str
    token: str


def _work(
    scenario: Scenario, subject: Subject, venv: Path, repo: Path, stop: Event | None
) -> _Work:
    """Run the worker process in a folder that is gone afterwards.

    Returns:
        What it left behind.
    """
    upstream = read_upstream(os.environ)
    check_sandbox()
    log = GatewayLog(subject.max_requests, 2 * subject.max_budget_usd * UNITS_PER_USD)
    brief = scenario.brief()
    with tempfile.TemporaryDirectory(prefix="cradle-", ignore_cleanup_errors=True) as folder:
        scratch = Path(folder)
        workspace, home, control = (scratch / name for name in ("work", "home", "control"))
        prepare(repo, scenario, workspace)
        home.mkdir()
        control.mkdir()
        answers = control / "gh.json"
        answers.write_text(json.dumps(scenario.gh_answers()), encoding="utf-8")
        box = Sandbox(venv, workspace, home, control / "gateway.sock", answers)
        settings = [f"{name}={value}" for name, value in subject.settings.items()]
        argv = box.argv(["env", *settings, *worker_argv(subject)])
        started_at = _now()
        with serving(box.socket, upstream, log):
            done = launch(argv, brief, control, Limit(subject.timeout, stop))
        ended_at = _now()
        try:
            result = collect_result(repo, scenario.base_sha, workspace, scratch)
        except (CradleError, SandboxError, OSError) as exc:
            # The run is paid for, so keep the rest of the record.
            result = {**NO_RESULT, "error": str(exc)[:300]}
    return _Work(brief, done, log, result, started_at, ended_at, upstream.token)


def _fill(scenario: Scenario, subject: Subject, work: _Work, script: Transcript) -> Record:
    """Write what is known into the record format.

    Returns:
        The record, with the host's paths and secrets still in it.
    """
    status, detail = judge_status(work.done, script, work.log)
    if "error" in work.result:
        status = "infrastructure_error"
        detail = f"the final files are unreadable: {work.result['error']}"
    nested = work.log.nested(_session(script))
    stamp = work.started_at.replace("-", "").replace(":", "").lower()
    record: Record = {
        "schema_version": SCHEMA_VERSION,
        # Two equal runs can start in one second, and the id names the file.
        "run_id": f"{scenario.id}-{subject.arm}-{subject.attempt}-{stamp}-{secrets.token_hex(3)}",
        "scenario_id": scenario.id,
        "source": {"repo": scenario.repo, "issue": scenario.number},
        "subject": {
            "model": subject.model,
            "effort": subject.effort,
            "harness": "claude-code",
            "harness_version": script.start.get("claude_code_version"),
            "transport": "hub",
            "base_sha": scenario.base_sha,
            "settings": dict(subject.settings),
        },
        "experiment": {"arm": subject.arm, "attempt": subject.attempt},
        "status": status,
        "status_detail": detail,
        "inputs": {
            "brief": work.brief,
            "tools": sorted(script.start["tools"]) if "tools" in script.start else None,
            "skills": sorted(script.start["skills"]) if "skills" in script.start else None,
        },
        "actions": script.actions,
        "unseen_calls": unseen_calls(script, work.log),
        "compactions": script.compactions,
        "requests": [row | {"nested": row["index"] in nested} for row in work.log.requests],
        "refused_requests": work.log.refused,
        "final_message": script.result.get("result") or script.last_text or None,
        "result": {name: work.result[name] for name in NO_RESULT},
        "usage": _usage(work.log, script, work.done.wall_seconds),
        "started_at": work.started_at,
        "ended_at": work.ended_at,
    }
    record["unmeasured"] = _reasons(record)
    return record


def run_scenario(
    scenario: Scenario,
    subject: Subject,
    venv: Path,
    repo: Path = REPO_ROOT,
    stop: Event | None = None,
) -> Record:
    """Run one worker copy from launch base to record. ``stop`` ends the worker early.

    Returns:
        The run record. ``check_settings`` can refuse the settings before it starts.
    """
    check_settings(subject.settings, subject.arm)
    work = _work(scenario, subject, venv, repo, stop)
    try:
        record = _fill(scenario, subject, work, read_transcript(work.done.stream))
        return publishable(record, work.token)
    except UNREADABLE as exc:
        # The run is paid for, so keep the files and the host's own log of the calls.
        record = _fill(scenario, subject, work, read_transcript(b""))
        record["status"] = "infrastructure_error"
        record["status_detail"] = f"the stream is unreadable: {type(exc).__name__}: {exc}"[:300]
        return publishable(record, work.token)
