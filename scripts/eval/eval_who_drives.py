#!/usr/bin/env python3
# taste-lint: ignore file-size, run, pipeline, and score share one task and record schema.
"""Who drives? Five-condition capability eval on frozen repository tasks.

Each task in `evals/who-drives/fixtures/tasks.json` runs under five conditions:

    no_skill         the agent with read-only repository tools only
    map              the agent plus decision-branch and outcome-check guidance
    gps              the agent plus a rigid step-by-step recipe for the task
    agent_hybrid     the agent plus the map guidance, and it may call the
                     read-only helper scripts in HELPER_SCRIPTS when it chooses
    pipeline_hybrid  this script runs the task's fixed helper steps (the same
                     HELPER_SCRIPTS), then calls the model once, with no tools,
                     on a narrowed sub-step that sees only the helper output

`run` writes one JSON line per cell to `<runs-root>/<RUN_ID>/runs.jsonl`.
`score` re-grades every stored answer against the frozen gold and writes
`<reports-root>/<RUN_ID>/report.json` and `REPORT.md` with a SUPPORTED,
FALSIFIED, or INCONCLUSIVE verdict on the Post 8 claim.

Usage:
    python3 scripts/eval/eval_who_drives.py run --checkout <standalone clone> \\
        --run-id <RUN_ID> [--reps 3] [--task ID] [--condition C]
    python3 scripts/eval/eval_who_drives.py score --run-id <RUN_ID>

Guards on `run`:
    - A metered credential in the environment (METERED_ENV, or a
      CLAUDE_CODE_USE_* cloud switch): refuse (exit 4). Runs go through the
      CLI's subscription login only. Every call also passes
      `--setting-sources ""`, so no user or project settings file can add an
      apiKeyHelper. Managed (policy) settings still apply; the README run
      procedure checks for a managed apiKeyHelper before the smoke run.
    - The cells need a subscription credential before the first cell (exit 4):
      CLAUDE_CODE_OAUTH_TOKEN, or a claude.ai login in `claude auth status`.
      Each record stores which one in `login_source`.
    - A run uses subscription quota, so it has no price limit. `--ceiling-usd`
      is an optional best-effort stop. When it is set, stop before a cell
      (exit 1) when the spend so far, plus the most expensive cell so far,
      would pass it. One cell can still cost more than that estimate. A cell
      whose cost the CLI does not report also stops the run, and a resume
      refuses until that record has a cost.
    - One writer per run id: a lock file next to runs.jsonl (exit 2 if held).
    - Before each cell, `run` writes in_flight.json naming it, and removes it
      after the record. A resume moves a marker that is left to charges.jsonl
      and runs the cell again. With `--ceiling-usd`, the resume first refuses
      (exit 2) until the operator adds the cell's `cost_usd`, so the budget
      counts it.
    - Ctrl+C kills the CLI's process group before the runner exits.
    - Each cell's raw stream-json goes to `<RUN_ID>/traces/`, and the record
      names it in `trace_file`.
    - A checkout that holds the tasks file, or whose refs reach a commit that
      touched it, is refused (exit 2). Use a standalone clone at base_commit.
    - The checkout HEAD must equal the tasks file base_commit, with no local
      changes to tracked files and no untracked files (exit 2).
    - Each record stores `inputs_sha`, a hash of the tasks file without the
      gold. `run` and `score` refuse runs whose inputs differ (exit 2).

wrong_turns (frozen 2026-12-17, before any scored run): the sum of
    failed_or_denied_calls  distinct tool calls whose tool_result has
                            is_error true, or that the result event lists in
                            permission_denials (matched on tool_use_id)
    repeated_calls          tool_use blocks whose tool name and input equal an
                            earlier tool_use block in the same cell
    helper_failures         pipeline_hybrid only: helper steps that timed out
                            or exited outside the step's ok_exits
    invalid_answer          1 when the final reply has no fenced JSON object
                            whose answer_key holds a list, else 0
For pipeline_hybrid the trace terms come from its one model sub-step.

Exit codes:
    0 ok
    1 logic (a cell errored, 3 or more cells in a row errored over more than
      one task or repetition and stopped the run, or `score` found an errored
      or incomplete matrix; with --ceiling-usd also: the ceiling stopped the
      run, or a cost was not reported)
    2 config (bad tasks file, gold exposure, HEAD not base_commit, local
      changes, a held lock, unreadable or confounded runs, bad ceiling, an
      in-flight marker with a bad cost; with --ceiling-usd also: an in-flight
      marker with no cost, or a resume with unknown cost)
    3 external (Claude CLI missing, or git HEAD unreadable)
    4 auth (a metered credential is set, or no claude.ai subscription login)
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import importlib
import json
import math
import os
import shutil
import signal
import statistics
import sys
import time
import uuid
from collections import Counter
from itertools import pairwise
from pathlib import Path
from typing import Any, Protocol, TextIO

_EVAL_DIR = Path(__file__).resolve().parent
if str(_EVAL_DIR) not in sys.path:
    sys.path.insert(0, str(_EVAL_DIR))

# The precedent runner owns the grader, the gold-exposure check, and the process
# helpers. This eval imports that module and reuses them instead of copying them.
cap = importlib.import_module("eval_skill_bootstrap_capability")
parse_stream = importlib.import_module("_claude_stream").parse_stream
# `claude auth status` reads the local login; it makes no model call.
claude_login_probe = importlib.import_module("_cli_credential_sources").claude_login_probe
process = cap.subprocess
_PRECEDENT = vars(cap)
gold_exposure = _PRECEDENT["_gold_exposure"]
checkout_head = _PRECEDENT["_checkout_head"]
kill_group = _PRECEDENT["_kill_group"]
failure_record = _PRECEDENT["_failure_record"]
tail = _PRECEDENT["_tail"]
mean = _PRECEDENT["_mean"]

# A task, a pipeline step, a run record, or a report row, as parsed JSON.
JsonObject = dict[str, Any]
# A value inside parsed JSON, before a check narrows it.
JsonValue = str | int | float | bool | list[Any] | dict[str, Any] | None

REPO_ROOT = _EVAL_DIR.parents[1]
EVAL_ROOT = REPO_ROOT / "evals" / "who-drives"
DEFAULT_TASKS = EVAL_ROOT / "fixtures" / "tasks.json"
DEFAULT_RUNS_ROOT = EVAL_ROOT / "runs"
DEFAULT_REPORTS_ROOT = EVAL_ROOT / "reports"
DEFAULT_MODEL = "claude-haiku-5-5"
RUN_TIMEOUT_S = cap.RUN_TIMEOUT_S
HELPER_TIMEOUT_S = 300
# The CLI is already killed, so its pipes close fast unless a detached tool holds them.
DRAIN_TIMEOUT_S = 10
MIN_TASKS, MAX_TASKS = 4, 6
MIN_UNEXPECTED_BRANCHES = 2
MIN_PIPELINE_STEPS = 2
# Credentials that Claude Code ranks above the subscription login, so a set
# one bills a metered account (scripts/eval/_claude_cli.py gives the order).
METERED_ENV = (
    "ANTHROPIC_API_KEY",
    "ANTHROPIC_AUTH_TOKEN",
    "ANTHROPIC_BASE_URL",
    "ANTHROPIC_CUSTOM_HEADERS",
)
CLOUD_SWITCH_PREFIX = "CLAUDE_CODE_USE_"
# A subscription token. Claude Code uses it before the stored login, so when it
# is set, it is the credential the cells run on.
SUBSCRIPTION_ENV = "CLAUDE_CODE_OAUTH_TOKEN"
# No user or project settings file (so no apiKeyHelper, hook, or permission
# rule from them) and no MCP server reaches a cell. Managed (policy) settings
# still apply. Same flags as scripts/eval/_claude_cli.py.
ISOLATION_ARGS = (
    "--setting-sources",
    "",
    "--strict-mcp-config",
    "--mcp-config",
    json.dumps({"mcpServers": {}}, separators=(",", ":")),
)
AGENT_BUILTIN_TOOLS = "Read,Grep,Glob,Bash"
# Task fields that only score reads. A change to them does not change a run.
GOLD_FIELDS = ("gold", "gold_derivation")
# Run-directory names: the raw stream per cell, and the cell that is running now.
TRACES_DIR = "traces"
IN_FLIGHT_FILE = "in_flight.json"
# Charges of interrupted cells. They are not records. A budget counts them. A run with no
# ceiling can write one with a null cost, and a later run with a ceiling refuses it.
CHARGES_FILE = "charges.jsonl"
# This many errored cells in a row, over more than one task or repetition, point at the
# CLI or the login. One hard task can error in each condition, back to back.
ERROR_STREAK = 3
# Changed paths named in a dirty-checkout refusal.
SHOWN_CHANGES = 5

CONDITIONS = ("no_skill", "map", "gps", "agent_hybrid", "pipeline_hybrid")
BASELINES = ("no_skill", "map", "gps")
MAP_CONDITIONS = frozenset({"map", "agent_hybrid"})

# One source for the helper scripts. agent_hybrid gets a Bash grant for each
# entry, and pipeline_hybrid runs the same interpreter and path, so the two
# hybrids differ only in who decides when to call them.
HELPER_INTERPRETER = "python3"
HELPER_SCRIPTS = {"bootstrap_mine": ".claude/skills/skill-bootstrap/scripts/bootstrap_mine.py"}
HELPER_USAGE = {
    "bootstrap_mine": (
        "`candidates --repo . --rev HEAD` prints JSON with reverts and reverts_truncated, "
        "churn and churn_tie_at_cutoff, and todo_hotspots and todo_tie_at_cutoff "
        "(flags: --max-commits, --churn-window, --top, --exclude PREFIX). "
        "`claims --repo . --rev HEAD TARGET...` prints JSON findings for the repository "
        "paths that markdown files name, each with file, line, path, status, and context."
    ),
}
# Flags that write files or run repository commands. Denied to the agent and
# refused in a pipeline step.
# The import flags read files the eval did not provide, so they are denied too.
FORBIDDEN_HELPER_FLAGS = (
    "--out",
    "--allow-commands",
    "--allow-in-repo",
    "--prs-json",
    "--dispositions-json",
    "--sessions-json",
    "--hosted-json",
    "--sweep-json",
    "--authored",
)
# `--repo` must stay `.`, the checkout. These deny the forms that leave it: an
# `=` value, an absolute, home, parent, or variable path, and a second --repo
# (argparse keeps the last one).
HELPER_REPO_DENY = (
    "*--repo=*",
    "*--repo /*",
    "*--repo ~*",
    "*--repo ..*",
    "*--repo ./*",
    "*--repo $*",
    "*--repo *--repo*",
)

READ_ONLY_TOOLS = (
    "Read",
    "Grep",
    "Glob",
    "Bash(git log:*)",
    "Bash(git show:*)",
    "Bash(git ls-tree:*)",
    "Bash(git rev-parse:*)",
    "Bash(git rev-list:*)",
    "Bash(git diff-tree:*)",
)
DISALLOWED_TOOLS = (
    *cap.WRITE_TOOLS,
    cap.DENY_DRIFT_COMMANDS,
    cap.DENY_EVAL_IN_REPO,
    *cap.DENY_WRITES,
    *(
        f"Bash({HELPER_INTERPRETER} {path} *{flag}*)"
        for path in HELPER_SCRIPTS.values()
        for flag in FORBIDDEN_HELPER_FLAGS
    ),
    *(
        f"Bash({HELPER_INTERPRETER} {path} {pattern})"
        for path in HELPER_SCRIPTS.values()
        for pattern in HELPER_REPO_DENY
    ),
)

SUBSTEP_PREAMBLE = (
    "You are one step inside a fixed pipeline. A script already ran the helper "
    "commands listed below and gives you their output. You have no tools. Answer "
    "from this output alone. End your reply with exactly one fenced ```json block "
    "holding the answer object described below."
)
GPS_HEADER = "Follow these steps exactly, in order. Do not skip, reorder, or add steps."
WRONG_TURN_TERMS = ("failed_or_denied_calls", "repeated_calls", "helper_failures", "invalid_answer")
EMPTY_TRACE: JsonObject = {"failed_or_denied_calls": 0, "repeated_calls": 0, "cost_usd": None}


# ---------------------------------------------------------------- tasks file


def _is_text(value: JsonValue) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _is_text_list(value: JsonValue) -> bool:
    return isinstance(value, list) and bool(value) and all(isinstance(v, str) for v in value)


def _leaves_checkout(arg: str) -> bool:
    # A tasks file runs helpers with the runner's read access, so every path
    # argument must stay inside the checkout: no absolute, home, variable, or
    # parent path. An option such as `--exclude=~/x` is checked by its value
    # after the `=`; a positional argument is one path, `=` included.
    value = arg.split("=", 1)[-1] if arg.startswith("-") else arg
    return value.startswith(("/", "~", "$", "\\")) or ".." in Path(value).parts


def _flag_is_forbidden(arg: str) -> bool:
    return any(arg == flag or arg.startswith(f"{flag}=") for flag in FORBIDDEN_HELPER_FLAGS)


def _helper_step_problems(step: JsonObject) -> list[str]:
    problems = []
    helper = step.get("helper")
    if not isinstance(helper, str) or helper not in HELPER_SCRIPTS:
        problems.append(f"names unknown helper {helper!r}")
    args = step.get("args")
    if not _is_text_list(args):
        problems.append("helper step needs a list of string 'args'")
    arg_list = [a for a in args if isinstance(a, str)] if isinstance(args, list) else []
    repos = [b for a, b in pairwise(arg_list) if a == "--repo"]
    if repos != ["."]:
        problems.append(f"helper step needs exactly one '--repo .', got {repos}")
    problems += [
        f"helper step argument {arg!r} reads outside the checkout"
        for arg in arg_list
        if _leaves_checkout(arg)
    ]
    problems += [
        f"helper step passes forbidden flag {arg!r}"
        for arg in (args if isinstance(args, list) else [])
        if isinstance(arg, str) and _flag_is_forbidden(arg)
    ]
    exits = step.get("ok_exits")
    int_list = isinstance(exits, list) and all(isinstance(e, int) for e in exits)
    if not (int_list and exits):
        problems.append("helper step needs a list of int 'ok_exits'")
    return problems


def _pipeline_problems(steps: JsonValue) -> list[str]:
    """Check that a pipeline is helper steps, then one model step, last.

    Returns:
        One message per problem, empty when the pipeline is valid.
    """
    shaped = isinstance(steps, list) and len(steps) >= MIN_PIPELINE_STEPS
    if not (shaped and isinstance(steps, list) and all(isinstance(s, dict) for s in steps)):
        return ["needs helper steps and a model step, as objects"]
    *helpers, last = steps
    problems = [p for step in helpers if "helper" in step for p in _helper_step_problems(step)]
    if any("helper" not in step for step in helpers):
        problems.append("only the last pipeline step may call the model")
    if not _is_text(last.get("model")):
        problems.append("last pipeline step must be a 'model' step")
    if not isinstance(last.get("source_lines", False), bool):
        problems.append("'source_lines' must be a boolean")
    return problems


def _task_problems(task: JsonObject) -> list[str]:
    problems = [
        f"needs a non-empty string '{key}'"
        for key in ("lens", "gold_derivation")
        if not _is_text(task.get(key))
    ]
    if "unexpected_branch" not in task:
        problems.append("needs 'unexpected_branch' (string or null)")
    elif task["unexpected_branch"] is not None and not _is_text(task["unexpected_branch"]):
        problems.append("'unexpected_branch' must be text or null")
    if not _is_text_list(task.get("gps_steps")):
        problems.append("needs a list of string 'gps_steps'")
    return problems + _pipeline_problems(task.get("pipeline_steps"))


def _file_problems(data: JsonObject) -> list[str]:
    problems = []
    if "base_commit" not in data or not data["base_commit"]:
        problems.append("'base_commit' is required")
    if not _is_text(data.get("map_guidance")):
        problems.append("'map_guidance' must be a non-empty string")
    count = len(data["tasks"])
    if not MIN_TASKS <= count <= MAX_TASKS:
        problems.append(f"expected {MIN_TASKS} to {MAX_TASKS} tasks, found {count}")
    branches = sum(t.get("unexpected_branch") is not None for t in data["tasks"])
    if branches < MIN_UNEXPECTED_BRANCHES:
        problems.append(
            f"{branches} task(s) name an unexpected_branch; need at least {MIN_UNEXPECTED_BRANCHES}"
        )
    return problems


def load_tasks(path: Path) -> JsonObject:
    """Load the tasks file with the precedent checks, then the who-drives fields.

    Returns:
        The parsed tasks file.

    Raises:
        ValueError: The file breaks the precedent schema or a who-drives field rule.
    """
    data: JsonObject = cap.load_tasks(path)
    problems = _file_problems(data)
    problems += [f"task {t['id']!r} {p}" for t in data["tasks"] for p in _task_problems(t)]
    if problems:
        msg = f"{path}: {'; '.join(problems)}"
        raise ValueError(msg)
    return data


# ---------------------------------------------------------------- prompts and commands


def helper_grants() -> tuple[str, ...]:
    return tuple(f"Bash({HELPER_INTERPRETER} {path}:*)" for path in HELPER_SCRIPTS.values())


def instruments_text() -> str:
    intro = (
        "Deterministic helper scripts are available as instruments. You decide whether "
        "and when to call them. Run them from the repository root. Never pass --out."
    )
    rows = [
        f"- `{HELPER_INTERPRETER} {path}`: {HELPER_USAGE[name]}"
        for name, path in HELPER_SCRIPTS.items()
    ]
    return "\n".join([intro, *rows])


def agent_prompt(data: JsonObject, task: JsonObject, condition: str) -> str:
    parts = [data["preamble"]]
    if condition in MAP_CONDITIONS:
        parts.append(data["map_guidance"])
    if condition == "agent_hybrid":
        parts.append(instruments_text())
    if condition == "gps":
        steps = "\n".join(f"{n}. {s}" for n, s in enumerate(task["gps_steps"], start=1))
        parts.append(f"{GPS_HEADER}\n{steps}")
    parts.append(task["prompt"])
    return "\n\n".join(parts)


def agent_command(prompt: str, model: str, condition: str) -> list[str]:
    tools = READ_ONLY_TOOLS + (helper_grants() if condition == "agent_hybrid" else ())
    return [
        "claude",
        "-p",
        prompt,
        "--model",
        model,
        "--output-format",
        "stream-json",
        "--verbose",
        *ISOLATION_ARGS,
        "--tools",
        AGENT_BUILTIN_TOOLS,
        "--allowedTools",
        *tools,
        "--disallowedTools",
        *DISALLOWED_TOOLS,
    ]


def substep_command(prompt: str, model: str) -> list[str]:
    # `--tools ""` makes no built-in tool available (claude --help, CLI 2.1.351).
    return [
        "claude",
        "-p",
        prompt,
        "--model",
        model,
        "--output-format",
        "stream-json",
        "--verbose",
        *ISOLATION_ARGS,
        "--tools",
        "",
        "--disallowedTools",
        *DISALLOWED_TOOLS,
    ]


# ---------------------------------------------------------------- trace and wrong turns


def _content_blocks(event: JsonObject) -> list[JsonObject]:
    message = event.get("message")
    blocks = message.get("content") if isinstance(message, dict) else None
    return [b for b in blocks if isinstance(b, dict)] if isinstance(blocks, list) else []


def _stream_events(text: str) -> list[JsonObject]:
    events: list[JsonObject] = []
    for line in (text or "").splitlines():
        try:
            event = json.loads(line)
        except (ValueError, RecursionError):
            continue
        if isinstance(event, dict):
            events.append(event)
    return events


class _TraceCounter:
    """Collects the trace terms of wrong_turns, one stream event at a time."""

    def __init__(self) -> None:
        self.seen: set[tuple[str, str]] = set()
        self.repeated = 0
        self.error_ids: set[str] = set()
        self.denied_ids: set[str] = set()
        self.anonymous = 0
        self.cost: float | None = None

    def _note(self, tool_id: JsonValue, ids: set[str]) -> None:
        if isinstance(tool_id, str):
            ids.add(tool_id)
        else:
            self.anonymous += 1

    def assistant(self, event: JsonObject) -> None:
        for block in _content_blocks(event):
            if block.get("type") == "tool_use":
                key = (str(block.get("name", "")), json.dumps(block.get("input"), sort_keys=True))
                self.repeated += key in self.seen
                self.seen.add(key)

    def user(self, event: JsonObject) -> None:
        for block in _content_blocks(event):
            if block.get("type") == "tool_result" and block.get("is_error"):
                self._note(block.get("tool_use_id"), self.error_ids)

    def result(self, event: JsonObject) -> None:
        raw = event.get("total_cost_usd")
        if isinstance(raw, (int, float)):
            self.cost = float(raw)
        denials = event.get("permission_denials")
        for denial in denials if isinstance(denials, list) else []:
            self._note(
                denial.get("tool_use_id") if isinstance(denial, dict) else None, self.denied_ids
            )


def scan_trace(text: str) -> JsonObject:
    """Count the trace terms of wrong_turns in stream-json output, and read the raw cost.

    Returns:
        failed_or_denied_calls, repeated_calls, and cost_usd (None when the result
        event names no cost).
    """
    counter = _TraceCounter()
    handlers = {"assistant": counter.assistant, "user": counter.user, "result": counter.result}
    for event in _stream_events(text):
        handler = handlers.get(str(event.get("type")))
        if handler is not None:
            handler(event)
    return {
        "failed_or_denied_calls": len(counter.error_ids | counter.denied_ids) + counter.anonymous,
        "repeated_calls": counter.repeated,
        "cost_usd": counter.cost,
    }


def answer_is_valid(task: JsonObject, answer: JsonObject | None) -> bool:
    return isinstance(answer, dict) and isinstance(answer.get(task["answer_key"]), list)


def wrong_turns(
    trace: JsonObject, *, answer_valid: bool, helper_failures: int
) -> tuple[int, dict[str, int]]:
    detail = {
        "failed_or_denied_calls": int(trace["failed_or_denied_calls"]),
        "repeated_calls": int(trace["repeated_calls"]),
        "helper_failures": helper_failures,
        "invalid_answer": int(not answer_valid),
    }
    return sum(detail.values()), detail


# ---------------------------------------------------------------- process seams


def _completed_record(stdout: str, stderr: str, returncode: int, elapsed: float) -> JsonObject:
    facts = parse_stream(stdout)
    trace = scan_trace(stdout)
    failed = not facts.completed or returncode != 0
    record: JsonObject = {
        # The raw stream-json events. `run` writes them to traces/ and drops them here.
        "stream": stdout,
        "result": facts.final_text,
        # The model names the API responses carry; `score` refuses runs whose sets differ.
        "observed_models": list(facts.models),
        "is_error": failed,
        "num_turns": facts.turns,
        "cost_usd": trace["cost_usd"],
        "output_tokens": facts.output_tokens,
        "wall_s": round(elapsed, 1),
        "trace": trace,
    }
    if facts.limit_hit:
        record["limit_hit"] = facts.limit_hit
    if failed:
        record |= {
            "error_kind": "cli_error",
            "failure": facts.failure,
            "returncode": returncode,
            "stderr": tail(stderr),
        }
    return record


class _Child(Protocol):
    pid: int

    def kill(self) -> None: ...

    def communicate(self, timeout: float | None = None) -> tuple[str, str]: ...


def _stop_and_drain(child: _Child) -> tuple[str, str]:
    """Kill the child's process group, then read everything it wrote.

    A second communicate() returns all output, including what the timed-out
    call already read, so the trace keeps the events before the hang.

    When a detached tool keeps a pipe open, the drain stops after
    DRAIN_TIMEOUT_S and keeps the partial output it read.

    Returns:
        stdout and stderr, complete or partial.
    """
    if hasattr(os, "killpg"):
        with contextlib.suppress(OSError):
            os.killpg(child.pid, signal.SIGKILL)
    child.kill()
    try:
        stdout, stderr = child.communicate(timeout=DRAIN_TIMEOUT_S)
    except process.TimeoutExpired as held:
        return _partial(held.stdout), _partial(held.stderr)
    return stdout or "", stderr or ""


def _partial(captured: bytes | None) -> str:
    # TimeoutExpired carries raw bytes even for a text-mode child.
    return (captured or b"").decode("utf-8", errors="replace")


def invoke_cli(command: list[str], checkout: Path) -> JsonObject:
    """Run one `claude -p` stream-json call. Tests replace this seam.

    Returns:
        The run fields of one record, plus its `trace` counts.
    """
    started = time.monotonic()
    # Own session, so a timeout can kill the CLI and every tool process it spawned.
    child = process.Popen(
        command,
        cwd=checkout,
        stdout=process.PIPE,
        stderr=process.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        stdin=process.DEVNULL,
        start_new_session=True,
    )
    try:
        stdout, stderr = child.communicate(timeout=RUN_TIMEOUT_S)
    except process.TimeoutExpired:
        stdout, stderr = _stop_and_drain(child)
        failure: JsonObject = failure_record("timeout", time.monotonic() - started, None, stderr)
        trace = scan_trace(stdout)
        return failure | {"observed_models": [], "trace": trace, "stream": stdout}
    except BaseException:
        # The CLI runs in its own session, so Ctrl+C does not reach it. Stop it here.
        kill_group(child)
        raise
    return _completed_record(stdout, stderr, child.returncode, time.monotonic() - started)


def run_helper(argv: list[str], checkout: Path) -> JsonObject:
    """Run one helper script step. Tests replace this seam.

    Returns:
        returncode (None on a timeout or a launch failure), stdout, and stderr.
    """
    try:
        proc = process.run(
            argv,
            cwd=checkout,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            stdin=process.DEVNULL,
            timeout=HELPER_TIMEOUT_S,
            check=False,
        )
    except process.TimeoutExpired as exc:
        return {"returncode": None, "stdout": "", "stderr": tail(exc.stderr)}
    except OSError as exc:
        return {"returncode": None, "stdout": "", "stderr": str(exc)}
    return {"returncode": proc.returncode, "stdout": proc.stdout, "stderr": tail(proc.stderr)}


# ---------------------------------------------------------------- cells


def _expand(arg: str, checkout: Path) -> list[str]:
    if "*" not in arg:
        return [arg]
    matches = sorted(p.relative_to(checkout).as_posix() for p in checkout.glob(arg))
    if not matches:
        msg = f"helper argument {arg!r} matches nothing in {checkout}"
        raise ValueError(msg)
    return matches


def helper_argv(step: JsonObject, checkout: Path) -> list[str]:
    """Build the argv for a helper step. An argument with `*` expands against the checkout.

    Returns:
        The interpreter, the helper script path, and the expanded arguments.
    """
    args = [word for arg in step["args"] for word in _expand(arg, checkout)]
    return [HELPER_INTERPRETER, HELPER_SCRIPTS[step["helper"]], *args]


def _file_lines(checkout: Path, name: str) -> list[str]:
    # resolve() follows the .claude/skills symlinks into src/, which stays inside the checkout.
    target = (checkout / name).resolve()
    readable = target.is_relative_to(checkout.resolve()) and target.is_file()
    return target.read_text(encoding="utf-8", errors="replace").splitlines() if readable else []


def attach_source_lines(stdout: str, checkout: Path) -> str:
    """Add `source_line` to each finding that names a file and a line in the checkout.

    Returns:
        The helper JSON with source lines added, or `stdout` unchanged when it holds
        no findings list.
    """
    try:
        data = json.loads(stdout)
    except ValueError:
        return stdout
    found = data.get("findings") if isinstance(data, dict) else None
    findings = [f for f in found if isinstance(f, dict)] if isinstance(found, list) else []
    if not findings:
        return stdout
    names = {f["file"] for f in findings if isinstance(f.get("file"), str)}
    lines = {name: _file_lines(checkout, name) for name in names}
    for item in findings:
        name = item.get("file")
        text = lines.get(name, ())
        line = item.get("line")
        if isinstance(line, int) and 1 <= line <= len(text):
            item["source_line"] = text[line - 1]
    return json.dumps(data, indent=1)


def substep_prompt(data: JsonObject, task: JsonObject, step: JsonObject, outputs: list[str]) -> str:
    return "\n\n".join(
        [
            SUBSTEP_PREAMBLE,
            data["map_guidance"],
            f"Question:\n{task['prompt']}",
            f"This step: {step['model']}",
            "Helper output:\n" + "\n\n".join(outputs),
        ]
    )


def _helper_output(step: JsonObject, model_step: JsonObject, checkout: Path) -> JsonObject:
    argv = helper_argv(step, checkout)
    result = run_helper(argv, checkout)
    ok = result["returncode"] in step["ok_exits"]
    shown = " ".join(argv)
    if not ok:
        text = f"$ {shown}\nFAILED (exit {result['returncode']}): {result['stderr']}"
    elif model_step.get("source_lines"):
        text = f"$ {shown}\n{attach_source_lines(result['stdout'], checkout)}"
    else:
        text = f"$ {shown}\n{result['stdout']}"
    return {"log": {"argv": argv, "returncode": result["returncode"], "ok": ok}, "text": text}


def run_pipeline(checkout: Path, data: JsonObject, task: JsonObject, model: str) -> JsonObject:
    """pipeline_hybrid: run the fixed helper steps, then one tool-less model sub-step.

    Returns:
        The run fields of one record, with `helper_failures` and the `steps` log.
    """
    started = time.monotonic()
    *helpers, model_step = task["pipeline_steps"]
    outputs = [_helper_output(step, model_step, checkout) for step in helpers]
    prompt = substep_prompt(data, task, model_step, [o["text"] for o in outputs])
    record: JsonObject = invoke_cli(substep_command(prompt, model), checkout)
    return record | {
        "helper_failures": sum(not o["log"]["ok"] for o in outputs),
        "steps": [o["log"] for o in outputs],
        "wall_s": round(time.monotonic() - started, 1),
    }


def run_cell(
    checkout: Path, data: JsonObject, task: JsonObject, condition: str, model: str
) -> JsonObject:
    """Run one task under one condition and grade it.

    Returns:
        The run fields of one record, with answer, score, and wrong turns.
    """
    if condition == "pipeline_hybrid":
        record = run_pipeline(checkout, data, task, model)
    else:
        command = agent_command(agent_prompt(data, task, condition), model, condition)
        record = invoke_cli(command, checkout) | {"helper_failures": 0}
    answer: JsonObject | None = cap.extract_answer(record["result"])
    total, detail = wrong_turns(
        record.pop("trace"),
        answer_valid=answer_is_valid(task, answer),
        helper_failures=record.pop("helper_failures"),
    )
    return record | {
        "answer": answer,
        "score": cap.grade(task, answer),
        "wrong_turns": total,
        "wrong_turn_detail": detail,
    }


# ---------------------------------------------------------------- run


def _prior_records(path: Path) -> list[JsonObject]:
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def _preflight(args: argparse.Namespace) -> tuple[int, str]:
    """Find the first guard that refuses the run.

    Returns:
        The exit code and message of the refusal, or (0, "") when no guard refuses.
    """
    claude = shutil.which("claude")
    metered = [name for name in METERED_ENV if os.environ.get(name)]
    metered += sorted(n for n in os.environ if n.startswith(CLOUD_SWITCH_PREFIX))
    refusals = [
        (
            bool(metered),
            4,
            (
                f"set: {', '.join(metered)}. The CLI bills these before the subscription "
                "login. Unset them and run again."
            ),
        ),
        (
            args.ceiling_usd is not None
            and not (math.isfinite(args.ceiling_usd) and args.ceiling_usd > 0),
            2,
            "--ceiling-usd must be a positive, finite number",
        ),
        (args.reps < 1, 2, "--reps must be >= 1"),
        (claude is None, 3, "claude CLI not found"),
        (
            bool(claude) and login_source(str(claude)) is None,
            4,
            (
                "`claude auth status` does not report a claude.ai subscription login. "
                "Run `claude auth login` with the subscription account and run again."
            ),
        ),
    ]
    return next(((code, message) for hit, code, message in refusals if hit), (0, ""))


def subscription_login(executable: str) -> bool:
    """Check the CLI's active login before any cell. Tests replace this seam.

    Returns:
        True when `claude auth status` reports a claude.ai subscription login.
    """
    return bool(claude_login_probe(executable, os.environ))


def login_source(executable: str) -> str | None:
    """Name the subscription credential the cells will use.

    Returns:
        "env-oauth-token" when CLAUDE_CODE_OAUTH_TOKEN is set (the CLI uses it
        first), "stored-login" when `claude auth status` reports a claude.ai
        login, else None.
    """
    if os.environ.get(SUBSCRIPTION_ENV):
        return "env-oauth-token"
    return "stored-login" if subscription_login(executable) else None


def _checkout_refusal(checkout: Path, tasks_path: Path, data: JsonObject) -> tuple[int, str]:
    """Refuse a checkout that can see the gold, lacks a helper, or is not at base_commit.

    Returns:
        (0, HEAD) when the checkout may run, else the exit code and the message.
    """
    exposure = gold_exposure(checkout, tasks_path)
    missing = [p for p in HELPER_SCRIPTS.values() if not (checkout / p).is_file()]
    if exposure or missing:
        reason = (
            f"{exposure}; run from a standalone clone at base_commit"
            if exposure
            else f"{checkout} has no helper script(s) {missing}"
        )
        return 2, reason
    try:
        head = str(checkout_head(checkout))
    except cap.HeadError as exc:
        return 3, f"cannot read git HEAD of {checkout}: {exc}"
    if head != data["base_commit"]:
        return 2, f"checkout HEAD {head[:9]} is not base_commit {data['base_commit'][:9]}"
    changes = checkout_changes(checkout)
    if changes:
        return 2, f"{checkout} is not a clean base_commit checkout: {changes}"
    return 0, head


def checkout_changes(checkout: Path) -> str:
    """Name local changes that would make a cell read files other than base_commit.

    Tests replace this seam.

    Returns:
        The first changed paths, or "" when the checkout is clean.
    """
    proc = process.run(
        ["git", "-C", str(checkout), "status", "--porcelain", "--untracked-files=normal"],
        capture_output=True,
        encoding="utf-8",
        check=False,
        timeout=HELPER_TIMEOUT_S,
    )
    if proc.returncode:
        return f"git status failed: {proc.stderr.strip()}"
    lines = proc.stdout.splitlines()
    shown = lines[:SHOWN_CHANGES]
    extra = len(lines) - len(shown)
    return "; ".join(shown) + (f" (+{extra} more)" if extra else "")


def inputs_sha(data: JsonObject) -> str:
    """Hash everything in the tasks file that a run reads, so gold-only fixes still score.

    Returns:
        The first 16 hex characters of a SHA-256 over the canonical JSON.
    """
    inputs = data | {
        "tasks": [{k: v for k, v in t.items() if k not in GOLD_FIELDS} for t in data["tasks"]]
    }
    text = json.dumps(inputs, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


class _Budget:
    """Spend so far against the ceiling. The largest cell so far estimates the next one.

    With no ceiling, nothing blocks a cell and an unreported cost is left out.
    """

    def __init__(self, ceiling: float | None, prior: list[JsonObject]) -> None:
        costs = [float(r["cost_usd"]) for r in prior if r["cost_usd"] is not None]
        self.ceiling = ceiling
        self.spent = sum(costs)
        self.largest = max(costs, default=0.0)

    def blocks_next_cell(self) -> bool:
        return self.ceiling is not None and (
            self.spent >= self.ceiling or self.spent + self.largest > self.ceiling
        )

    def add(self, cost: float) -> None:
        self.spent += cost
        self.largest = max(self.largest, cost)


def _cells(
    reps: int, tasks: list[JsonObject], conditions: list[str], done: set[tuple[str, str, int]]
) -> list[tuple[int, JsonObject, str]]:
    # Conditions vary fastest, so an early stop leaves every condition at almost the same depth.
    return [
        (rep, task, condition)
        for rep in range(reps)
        for task in tasks
        for condition in conditions
        if (condition, task["id"], rep) not in done
    ]


def _print_cell(record: JsonObject) -> None:
    outcome = (
        f"err={record['error_kind']}" if record["is_error"] else f"f1={record['score']['f1']:.2f}"
    )
    print(
        f"{record['condition']} {record['task']} rep{record['rep']} {outcome} "
        f"wrong_turns={record['wrong_turns']} cost={record['cost_usd']} wall={record['wall_s']}s",
        flush=True,
    )


def _selection(args: argparse.Namespace, data: JsonObject) -> tuple[list[JsonObject], list[str]]:
    """Pick the tasks and conditions that `--task` and `--condition` name.

    Returns:
        The selected tasks and conditions, in file and CONDITIONS order.

    Raises:
        ValueError: `--task` names a task the tasks file lacks.
    """
    unknown = sorted(set(args.task or ()) - {t["id"] for t in data["tasks"]})
    if unknown:
        msg = f"unknown task(s) {unknown}"
        raise ValueError(msg)
    tasks = [t for t in data["tasks"] if not args.task or t["id"] in args.task]
    return tasks, [c for c in CONDITIONS if not args.condition or c in args.condition]


def _stop(message: str) -> int:
    print(f"STOP: {message}", file=sys.stderr)
    return 1


def _run_matrix(args: argparse.Namespace, checkout: Path, data: JsonObject, head: str) -> int:
    """Hold the run-id lock for the whole run, so a second writer cannot repeat a cell.

    Returns:
        The exit code of the run.
    """
    out_path = Path(args.runs_root) / args.run_id / "runs.jsonl"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    lock = out_path.with_suffix(".lock")
    try:
        os.close(os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
    except FileExistsError:
        print(
            f"ERROR: {lock} exists, so another run may be writing this run id. "
            "Remove the lock file only when no run is active.",
            file=sys.stderr,
        )
        return 2
    try:
        return _run_locked(args, checkout, data, head, out_path)
    finally:
        lock.unlink(missing_ok=True)


def _unknown_spend(spends: list[JsonObject]) -> str | None:
    """Refuse a ceiling over cells with no reported cost, because it cannot bound them.

    Returns:
        The refusal, or None when each cell has a cost.
    """
    unknown = [
        f"{r['task']}/{r['condition']}/rep{r['rep']}" for r in spends if r["cost_usd"] is None
    ]
    if not unknown:
        return None
    return (
        f"cell(s) {', '.join(unknown)} have no reported cost, so the spend is unknown. "
        f"Set their cost_usd here or in {CHARGES_FILE} from the account usage, use a new run "
        "id, or run without --ceiling-usd."
    )


def _resume_problem(prior: list[JsonObject], current: JsonObject) -> str | None:
    confound = confound_error([*prior, current], check_reps=False)
    return f"the runs file already holds other runs: {confound}" if confound else None


def _is_amount(value: JsonValue) -> bool:
    # str() rejects bools ("True") and non-finite floats ("nan", "inf").
    return isinstance(value, (int, float)) and not str(value).isalpha() and value >= 0


def reconcile_in_flight(run_dir: Path, *, need_cost: bool = True) -> str | None:
    """Turn an in-flight marker into a charge, so its cell can run again.

    The marker names a cell that started and has no record. A run with a
    ceiling needs its cost: the operator adds `"cost_usd": <amount>` from the
    account usage, and every later budget counts it. A run with no ceiling
    keeps the charge with a null cost. A cost that is present and is not an
    amount refuses in both cases, so the operator's figure is not lost.

    Returns:
        None when no marker is left, else the refusal message.
    """
    marker = run_dir / IN_FLIGHT_FILE
    if not marker.exists():
        return None
    entry: JsonObject = json.loads(marker.read_text(encoding="utf-8"))
    cost = entry.setdefault("cost_usd", None)
    if _is_amount(cost) or (cost is None and not need_cost):
        charges_path = run_dir / CHARGES_FILE
        # A run that stopped after the append and before the unlink leaves the
        # same entry in both files. Each marker has its own attempt id, so an
        # equal entry is that one charge, not a second one.
        if entry not in _prior_records(charges_path):
            with charges_path.open("a", encoding="utf-8") as charges:
                charges.write(json.dumps(entry) + "\n")
        marker.unlink()
        if cost is None:
            cell = f"{entry['task']}/{entry['condition']}/rep{entry['rep']}"
            print(f"NOTE: {cell} was interrupted; {charges_path} has no cost.", file=sys.stderr)
        return None
    return (
        f"{marker} names a cell that started and has no record, so it may have "
        f"billed. It has no valid cost_usd (found {cost!r}). "
        'Add "cost_usd": <amount> from the account usage to that file, '
        "then run again. Do not remove the file."
    )


def _record_cell(
    args: argparse.Namespace, checkout: Path, data: JsonObject, out: TextIO, base: JsonObject
) -> JsonObject:
    """Run one cell between an in-flight marker and its record.

    The marker names the cell before the CLI starts. It goes away only after
    the record is written, so a run that dies mid-cell leaves it behind. The
    next resume then calls reconcile_in_flight, which needs the cost of that
    cell only when the run has a ceiling.

    Returns:
        The record written to runs.jsonl.
    """
    run_dir = Path(args.runs_root) / args.run_id
    marker = run_dir / IN_FLIGHT_FILE
    attempt = {"attempt": uuid.uuid4().hex}
    marker.write_text(json.dumps(base | attempt) + "\n", encoding="utf-8")
    task = next(t for t in data["tasks"] if t["id"] == base["task"])
    record = base | run_cell(checkout, data, task, base["condition"], args.model)
    trace = Path(TRACES_DIR) / f"{base['condition']}__{base['task']}__rep{base['rep']}.jsonl"
    (run_dir / trace).parent.mkdir(exist_ok=True)
    (run_dir / trace).write_text(record.pop("stream", ""), encoding="utf-8")
    record["trace_file"] = trace.as_posix()
    out.write(json.dumps(record) + "\n")
    out.flush()
    marker.unlink()
    return record


def _run_locked(
    args: argparse.Namespace, checkout: Path, data: JsonObject, head: str, out_path: Path
) -> int:
    tasks, conditions = _selection(args, data)
    prior = _prior_records(out_path)
    identity = {
        "model": args.model,
        "checkout_head": head,
        "inputs_sha": inputs_sha(data),
        "login_source": login_source(str(shutil.which("claude"))),
    }
    capped = args.ceiling_usd is not None
    if problem := reconcile_in_flight(out_path.parent, need_cost=capped):
        print(f"ERROR: {problem}", file=sys.stderr)
        return 2
    charges = _prior_records(out_path.with_name(CHARGES_FILE))
    problem = _unknown_spend([*prior, *charges]) if capped else None
    if problem := problem or _resume_problem(prior, identity):
        print(f"ERROR: {out_path}: {problem}", file=sys.stderr)
        return 2
    budget = _Budget(args.ceiling_usd, [*prior, *charges])
    errored = any(r["is_error"] for r in prior)
    streak: list[tuple[str, int]] = []
    done = {(r["condition"], r["task"], r["rep"]) for r in prior}
    with out_path.open("a", encoding="utf-8") as out:
        for rep, task, condition in _cells(args.reps, tasks, conditions, done):
            if budget.blocks_next_cell():
                return _stop(
                    f"spent ${budget.spent:.2f}; the next cell could pass the "
                    f"${args.ceiling_usd:.2f} ceiling. Completed records stay in {out_path}."
                )
            cell = {"run_id": args.run_id, "condition": condition, "task": task["id"]}
            record = _record_cell(args, checkout, data, out, cell | {"rep": rep} | identity)
            _print_cell(record)
            errored = errored or record["is_error"]
            if record["cost_usd"] is not None:
                budget.add(record["cost_usd"])
            elif capped:
                return _stop(
                    "the CLI reported no cost for this cell, so the ceiling cannot bound it."
                )
            streak = [*streak, (record["task"], rep)] if record["is_error"] else []
            if len(streak) >= ERROR_STREAK and len(set(streak)) > 1:
                return _stop(
                    f"{len(streak)} cells in a row errored, the last with {record['error_kind']}. "
                    "A resume does not run them again. Fix the cause, then use a new run id."
                )
    return int(errored)


def cmd_run(args: argparse.Namespace) -> int:
    code, message = _preflight(args)
    if not code:
        checkout = Path(args.checkout).resolve()
        data = load_tasks(Path(args.tasks))
        code, message = _checkout_refusal(checkout, Path(args.tasks), data)
    if code:
        print(f"ERROR: {message}", file=sys.stderr)
        return code
    return _run_matrix(args, checkout, data, message)


# ---------------------------------------------------------------- score


def _is_count(value: JsonValue) -> bool:
    # str() rejects bools ("True") and negatives ("-1"), which isinstance(int) accepts.
    return isinstance(value, int) and str(value).isdigit()


def _extra_field_problems(rec: JsonObject) -> list[str]:
    detail = rec.get("wrong_turn_detail")
    checks = [
        (isinstance(rec.get("run_id"), str), "'run_id' must be a string"),
        (isinstance(rec.get("inputs_sha"), str), "'inputs_sha' must be a string"),
        (isinstance(rec.get("login_source"), str), "'login_source' must be a string"),
        (_is_count(rec.get("rep")), "'rep' must be a count"),
        (_is_count(rec.get("wrong_turns")), "'wrong_turns' must be a count"),
        (rec.get("condition") in CONDITIONS, f"unknown condition {rec.get('condition')!r}"),
        (
            isinstance(detail, dict) and all(_is_count(detail.get(t)) for t in WRONG_TURN_TERMS),
            "'wrong_turn_detail' must hold a count for every wrong-turn term",
        ),
    ]
    return [message for ok, message in checks if not ok]


def load_records(path: Path, task_ids: set[str]) -> list[JsonObject]:
    """Parse a runs file with the precedent record checks, then the who-drives fields.

    Returns:
        The run records in file order.

    Raises:
        ValueError: A line is not a usable who-drives record.
    """
    records: list[JsonObject] = cap.load_records(str(path), task_ids)
    problems = [
        f"{path}: record {n}: {p}"
        for n, rec in enumerate(records, start=1)
        for p in _extra_field_problems(rec)
    ]
    if problems:
        raise ValueError("; ".join(problems))
    return records


def _identity_problems(records: list[JsonObject], base_commit: str | None) -> list[str]:
    models = sorted({r["model"] for r in records})
    # `--model` is one string per run, so it cannot show a silent switch. The model
    # names in the stream can. Records without an observed name are not compared.
    observed = sorted(
        {tuple(sorted(r["observed_models"])) for r in records if r.get("observed_models")}
    )
    heads = sorted({r["checkout_head"] for r in records})
    inputs = sorted({r["inputs_sha"] for r in records})
    logins = sorted({str(r["login_source"]) for r in records})
    checks = [
        (len(logins) > 1, f"runs mix login sources {logins}"),
        (len(inputs) > 1, f"runs mix task inputs {inputs}"),
        (len(models) > 1, f"runs mix models {models}"),
        (len(observed) > 1, f"runs observed different models {[list(o) for o in observed]}"),
        (len(heads) > 1, f"runs mix checkouts {[h[:9] for h in heads]}"),
        (
            len(heads) == 1 and bool(base_commit) and heads != [base_commit],
            f"runs used checkout {heads[0][:9] if heads else ''}, not base_commit",
        ),
    ]
    return [message for hit, message in checks if hit]


def _rep_problems(records: list[JsonObject]) -> list[str]:
    cells = Counter((r["task"], r["condition"], r["rep"]) for r in records)
    repeated = sorted(f"{t}/{c}/rep{n}" for (t, c, n), k in cells.items() if k > 1)
    if repeated:
        return [f"duplicate records for {', '.join(repeated)}"]
    counts = Counter((r["task"], r["condition"]) for r in records)
    if len(set(counts.values())) <= 1:
        return []
    uneven = ", ".join(f"{t}/{c}={n}" for (t, c), n in sorted(counts.items()))
    return [f"unequal reps across cells: {uneven}"]


def confound_error(
    records: list[JsonObject], base_commit: str | None = None, *, check_reps: bool = True
) -> str | None:
    """Refuse a comparison that varies anything but the condition.

    One model and one checkout HEAD across every record (and that HEAD is the
    base_commit when one is given). With `check_reps`, also the same number of
    reps in every task x condition cell that has records. `run` skips the rep
    check, because a run that the ceiling stopped is uneven until it resumes.

    Returns:
        The first confound found, or None.
    """
    problems = _identity_problems(records, base_commit)
    if check_reps:
        problems += _rep_problems(records)
    return problems[0] if problems else None


def missing_cells(records: list[JsonObject], task_ids: list[str]) -> list[str]:
    present = {(r["task"], r["condition"]) for r in records}
    return [f"{t}/{c}" for t in task_ids for c in CONDITIONS if (t, c) not in present]


def _raw_mean(values: list[float]) -> float | None:
    # Unrounded, so the verdict never compares display-rounded values.
    return statistics.fmean(values) if values else None


def _cell(recs: list[JsonObject]) -> JsonObject:
    graded = [r for r in recs if not r["is_error"]]
    terms = {
        f"wt_{term}": _raw_mean([r["wrong_turn_detail"][term] for r in graded])
        for term in WRONG_TURN_TERMS
    }
    return {
        "runs": len(recs),
        "errors": len(recs) - len(graded),
        "f1": _raw_mean([r["score"]["f1"] for r in graded]),
        "precision": _raw_mean([r["score"]["precision"] for r in graded]),
        "recall": _raw_mean([r["score"]["recall"] for r in graded]),
        "wrong_turns": _raw_mean([r["wrong_turns"] for r in graded]),
        "turns": _raw_mean([r["num_turns"] for r in graded if r["num_turns"] is not None]),
        "cost_usd": _raw_mean([r["cost_usd"] for r in graded if r["cost_usd"] is not None]),
        "wall_s": _raw_mean([r["wall_s"] for r in graded]),
        **terms,
    }


MACRO_FIELDS = (
    "f1",
    "precision",
    "recall",
    "wrong_turns",
    *(f"wt_{term}" for term in WRONG_TURN_TERMS),
    "turns",
    "cost_usd",
    "wall_s",
)


def _macro_row(cells: list[JsonObject | None], task_count: int) -> JsonObject:
    present = [c for c in cells if c]
    row: JsonObject = {
        "errors": sum(c["errors"] for c in present),
        "runs": sum(c["runs"] for c in present),
    }
    for field in MACRO_FIELDS:
        values = [c[field] for c in present]
        complete = len(values) == task_count and all(v is not None for v in values)
        row[field] = _raw_mean(values) if complete else None
    return row


def summarize(records: list[JsonObject], task_ids: list[str]) -> JsonObject:
    """Aggregate graded records per task and condition, then macro-average per condition.

    Returns:
        `per_task` cells and `macro` rows, each macro row with its F1 spread by rep.
    """
    keys = {(rec["task"], rec["condition"]) for rec in records}
    by_cell = {key: [r for r in records if (r["task"], r["condition"]) == key] for key in keys}
    per_task = {
        task: {c: _cell(by_cell[task, c]) for c in CONDITIONS if (task, c) in by_cell}
        for task in task_ids
    }
    macro = {
        condition: _macro_row([per_task[t].get(condition) for t in task_ids], len(task_ids))
        | {"f1_by_rep": _rep_spread(records, condition, task_ids)}
        for condition in CONDITIONS
    }
    return {"per_task": per_task, "macro": macro}


def _rep_spread(records: list[JsonObject], condition: str, task_ids: list[str]) -> JsonObject:
    """Macro F1 of each rep that has a graded record for every task, and its spread.

    Returns:
        values, min, max, and stdev (None for fewer than two complete reps).
    """
    graded = [r for r in records if r["condition"] == condition and not r["is_error"]]
    by_rep: dict[int, dict[str, float]] = {}
    for rec in graded:
        by_rep.setdefault(rec["rep"], {}).update({rec["task"]: rec["score"]["f1"]})
    values = [
        round(statistics.fmean(scores[t] for t in task_ids), 3)
        for _, scores in sorted(by_rep.items())
        if all(t in scores for t in task_ids)
    ]
    return {
        "values": values,
        "min": min(values, default=None),
        "max": max(values, default=None),
        "stdev": round(statistics.stdev(values), 3) if len(values) > 1 else None,
    }


def verdict(macro: dict[str, JsonObject], *, complete: bool) -> tuple[str, list[str]]:
    """Post 8 verdict on the agent_hybrid versus pipeline_hybrid claim.

    FALSIFIED when agent_hybrid has a lower macro F1 or more macro wrong turns than
    pipeline_hybrid. SUPPORTED when it is not falsified and agent_hybrid macro F1
    beats every baseline. Anything else is INCONCLUSIVE.

    Returns:
        The label and the reasons for it.
    """
    raw_agent, raw_pipe = macro["agent_hybrid"], macro["pipeline_hybrid"]
    agent, pipe = _shown(raw_agent), _shown(raw_pipe)
    needed = [agent["f1"], agent["wrong_turns"], pipe["f1"], pipe["wrong_turns"]]
    needed += [macro[b]["f1"] for b in BASELINES]
    if not complete or None in needed:
        why = (
            "has a gap or an errored cell" if not complete else "has a condition with no graded run"
        )
        return "INCONCLUSIVE", [f"the task x condition matrix {why}"]
    reasons = [
        message
        for hit, message in (
            (
                raw_agent["f1"] < raw_pipe["f1"],
                f"agent_hybrid macro F1 {agent['f1']} < pipeline_hybrid {pipe['f1']}",
            ),
            (
                raw_agent["wrong_turns"] > raw_pipe["wrong_turns"],
                (
                    f"agent_hybrid macro wrong turns {agent['wrong_turns']} > "
                    f"pipeline_hybrid {pipe['wrong_turns']}"
                ),
            ),
        )
        if hit
    ]
    if reasons:
        return "FALSIFIED", reasons
    best = max(BASELINES, key=lambda b: macro[b]["f1"])
    beats = raw_agent["f1"] > macro[best]["f1"]
    versus = (
        f"agent_hybrid macro F1 {agent['f1']} vs best baseline {best} {_shown(macro[best])['f1']}"
    )
    if beats:
        return "SUPPORTED", [
            f"agent_hybrid macro F1 {agent['f1']} >= pipeline_hybrid {pipe['f1']}",
            (
                f"agent_hybrid macro wrong turns {agent['wrong_turns']} <= "
                f"pipeline_hybrid {pipe['wrong_turns']}"
            ),
            versus,
        ]
    return "INCONCLUSIVE", [f"not falsified, but agent_hybrid does not beat a baseline: {versus}"]


def _shown(row: JsonObject) -> JsonObject:
    # Six places: enough to tell a near tie apart in a reason line.
    return {k: round(v, 6) if isinstance(v, float) else v for k, v in row.items()}


def _rounded(report: JsonObject) -> JsonObject:
    """Round every float to 3 places for the written report, after the verdict.

    Returns:
        A copy of the report with rounded floats.
    """
    text = json.dumps(report)
    rounded: JsonObject = json.loads(text, parse_float=lambda x: round(float(x), 3))
    return rounded


def _fmt(value: float | str | None) -> str:
    return str(value) if value is not None else "n/a"


def _macro_table(report: JsonObject) -> list[str]:
    lines = [
        "## Macro means by condition",
        "",
        (
            "| Condition | F1 | Precision | Recall | Wrong turns | Turns | Cost USD | Wall s | "
            "F1 by rep (min to max, stdev) | Errors |"
        ),
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for condition, row in report["macro"].items():
        spread = row["f1_by_rep"]
        cells = [row[f] for f in ("f1", "precision", "recall", "wrong_turns", "turns")]
        cells += [row["cost_usd"], row["wall_s"]]
        spread_text = f"{_fmt(spread['min'])} to {_fmt(spread['max'])}, {_fmt(spread['stdev'])}"
        shown = " | ".join(_fmt(c) for c in cells)
        lines.append(f"| {condition} | {shown} | {spread_text} | {row['errors']} |")
    return lines


def _terms_table(report: JsonObject) -> list[str]:
    head = [
        "## Macro wrong turns by term",
        "",
        "The pipeline_hybrid sub-step has no tools, so its first two terms are 0 by construction.",
        "",
        "| Condition | " + " | ".join(WRONG_TURN_TERMS) + " |",
        "|---|" + "---|" * len(WRONG_TURN_TERMS),
    ]
    rows = [
        f"| {condition} | "
        + " | ".join(_fmt(row[f"wt_{term}"]) for term in WRONG_TURN_TERMS)
        + " |"
        for condition, row in report["macro"].items()
    ]
    return head + rows


def _task_table(report: JsonObject) -> list[str]:
    head = [
        "## Per task: F1 / wrong turns",
        "",
        "| Task | " + " | ".join(CONDITIONS) + " |",
        "|---|" + "---|" * len(CONDITIONS),
    ]
    rows = [
        f"| {task} | "
        + " | ".join(
            f"{_fmt(cells[c]['f1'])} / {_fmt(cells[c]['wrong_turns'])}" if c in cells else "missing"
            for c in CONDITIONS
        )
        + " |"
        for task, cells in report["per_task"].items()
    ]
    return head + rows


def render_markdown(report: JsonObject) -> str:
    header = [
        f"# Who drives? Report: {report['run_id']}",
        "",
        f"**Verdict: {report['verdict']}**",
        "",
        *[f"- {reason}" for reason in report["verdict_reasons"]],
        "",
        f"- Model: `{report['model']}`",
        f"- base_commit: `{report['base_commit']}`",
        f"- Records: {report['records']}, errored: {report['errors']}",
        f"- Missing cells: {', '.join(report['missing_cells']) or 'none'}",
        "",
        (
            "FALSIFIED means agent_hybrid has a lower macro F1 or more macro wrong turns than "
            "pipeline_hybrid. SUPPORTED needs neither, plus a macro F1 above every baseline."
        ),
        "",
    ]
    footer = [
        "",
        (
            "Errored cells are excluded from the means. Wrong turns follow the frozen "
            "definition in `scripts/eval/eval_who_drives.py`."
        ),
        "",
    ]
    tables = [*_macro_table(report), "", *_terms_table(report), "", *_task_table(report)]
    return "\n".join(header + tables + footer)


def _build_report(
    args: argparse.Namespace, data: JsonObject, records: list[JsonObject]
) -> JsonObject:
    tasks = {t["id"]: t for t in data["tasks"]}
    task_ids = list(tasks)
    # Re-grade stored answers so a gold correction applies to every condition alike.
    for rec in records:
        answer = rec["answer"] if isinstance(rec["answer"], dict) else None
        rec["score"] = cap.grade(tasks[rec["task"]], answer)
    missing = missing_cells(records, task_ids)
    errors = sum(1 for r in records if r["is_error"])
    summary = summarize(records, task_ids)
    label, reasons = verdict(summary["macro"], complete=not missing and not errors)
    return {
        "run_id": args.run_id,
        "model": records[0]["model"],
        "base_commit": data["base_commit"],
        "records": len(records),
        "errors": errors,
        "missing_cells": missing,
        "verdict": label,
        "verdict_reasons": reasons,
        **summary,
    }


def _scorable_records(args: argparse.Namespace, data: JsonObject) -> list[JsonObject]:
    """Load the run records and refuse an empty or confounded set.

    Returns:
        The records of the run id.

    Raises:
        ValueError: The runs file is unreadable, empty, or confounded.
    """
    runs_path = Path(args.runs_root) / args.run_id / "runs.jsonl"
    try:
        records = load_records(runs_path, {t["id"] for t in data["tasks"]})
    except (OSError, ValueError) as exc:
        msg = f"cannot read {runs_path}: {exc}"
        raise ValueError(msg) from exc
    expected = inputs_sha(data)
    stale = [r["inputs_sha"] for r in records if r["inputs_sha"] != expected][:1]
    problem = (
        confound_error(records, data["base_commit"]) if records else f"{runs_path} holds no records"
    ) or (
        f"runs used task inputs {stale[0]}, not {expected} from the tasks file" if stale else None
    )
    if problem:
        raise ValueError(problem)
    return records


def cmd_score(args: argparse.Namespace) -> int:
    data = load_tasks(Path(args.tasks))
    records = _scorable_records(args, data)
    report = _rounded(_build_report(args, data, records))
    out_dir = Path(args.reports_root) / args.run_id
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    (out_dir / "REPORT.md").write_text(render_markdown(report), encoding="utf-8")
    print(f"{report['verdict']}: {'; '.join(report['verdict_reasons'])}")
    print(f"wrote {out_dir / 'report.json'} and {out_dir / 'REPORT.md'}")
    if report["missing_cells"]:
        print(f"ERROR: no runs for {', '.join(report['missing_cells'])}", file=sys.stderr)
    if report["errors"]:
        print(f"ERROR: {report['errors']} errored record(s), excluded from means", file=sys.stderr)
    return int(bool(report["missing_cells"] or report["errors"]))


# ---------------------------------------------------------------- main


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(allow_abbrev=False, description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_run = sub.add_parser("run", allow_abbrev=False, help="run cells in one standalone clone")
    p_run.add_argument("--checkout", required=True)
    p_run.add_argument("--run-id", required=True)
    p_run.add_argument(
        "--ceiling-usd",
        type=float,
        help="optional best-effort spend ceiling; one cell can pass it (default: no limit)",
    )
    p_run.add_argument("--tasks", default=str(DEFAULT_TASKS))
    p_run.add_argument("--task", action="append", help="limit to these task ids")
    p_run.add_argument("--condition", action="append", choices=CONDITIONS, help="limit conditions")
    p_run.add_argument("--model", default=DEFAULT_MODEL)
    p_run.add_argument("--reps", type=int, default=3)
    p_run.add_argument("--runs-root", default=str(DEFAULT_RUNS_ROOT))
    p_score = sub.add_parser("score", allow_abbrev=False, help="re-grade and report one run id")
    p_score.add_argument("--run-id", required=True)
    p_score.add_argument("--tasks", default=str(DEFAULT_TASKS))
    p_score.add_argument("--runs-root", default=str(DEFAULT_RUNS_ROOT))
    p_score.add_argument("--reports-root", default=str(DEFAULT_REPORTS_ROOT))
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        return cmd_run(args) if args.cmd == "run" else cmd_score(args)
    except (OSError, ValueError, KeyError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
