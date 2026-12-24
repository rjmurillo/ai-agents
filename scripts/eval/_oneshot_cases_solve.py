"""Run a model cold on a one-shot case and grade what it wrote (issue #8331)."""

from __future__ import annotations

import os
import shutil
import subprocess
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import _oneshot_cases_core as core
from _control_ablation_claude import claude_argv
from _oneshot_cases_build import base_row
from _oneshot_cases_grade import grade, score
from _oneshot_cases_plan import Candidate, Plan, make_plan, render_prompt
from _oneshot_sandbox import Gateway, Sandbox, SandboxError, export_tree, fresh_history, put_file
from _runtime_output import RuntimeOutputError, parse_events

SOLVER_TOOLS = "Bash,Read,Edit,Write,Glob,Grep"
#: These override the shared argv. The default mode refuses writes under ``.claude/``, where
#: much of the source lives, and project settings would load the repository's hooks and
#: ``CLAUDE.md`` into a run that must be cold. The sandbox is the containment.
EFFORT = "high"
SOLVER_FLAGS = (
    *("--permission-mode", "bypassPermissions"),
    *("--setting-sources", ""),
    *("--effort", EFFORT),
)
SOLVE_TIMEOUT_SECONDS = 1800
INPUT_KEYS = ("inputTokens", "cacheCreationInputTokens", "cacheReadInputTokens")

RETRY = """

An earlier attempt at this change is already in the working tree. Of the held-out tests, \
{passed} of {total} pass. Of the other tests, {regressed} that should pass do not. \
Find what the change still gets wrong and fix it.
"""

Launch = Callable[..., subprocess.CompletedProcess[str]]


@dataclass(frozen=True)
class Solver:
    """Where and with what model a case runs."""

    repo: Path
    venv: Path
    gateway: Gateway
    model: str
    launch: Launch = subprocess.run


def prepare_workspace(repo: Path, plan: Plan, workspace: Path) -> None:
    """The reviewed tree with the change's source taken back to the merge base."""
    export_tree(repo, plan.case.commit, workspace)
    for path in plan.removed:
        put_file(repo, plan.case.merge_base, path, workspace)
    fresh_history(workspace)


def read_telemetry(stdout: str, model: str) -> dict[str, Any]:
    """Tokens, cost, and turns from the stream, or an ``error`` that voids the run."""
    try:
        events = parse_events(stdout)
    except RuntimeOutputError as exc:
        return {"error": f"unreadable stream: {exc}"[:200]}
    results = [event for event in events if event.get("type") == "result"]
    if not results:
        return {"error": "the stream has no result event"}
    last = results[-1]  # a session can report twice; only modelUsage is cumulative
    served = last.get("modelUsage")
    served = served if isinstance(served, Mapping) else {}
    spent = [usage for usage in served.values() if isinstance(usage, Mapping)]
    out: dict[str, Any] = {
        "cli_version": next(filter(None, (e.get("claude_code_version") for e in events)), None),
        "turns": sum(int(e.get("num_turns") or 0) for e in results),
        "cost_usd": last.get("total_cost_usd"),
        "output_tokens": sum(int(u.get("outputTokens") or 0) for u in spent),
        "input_tokens": sum(int(u.get(key) or 0) for u in spent for key in INPUT_KEYS),
    }
    if last.get("is_error"):
        out["error"] = str(last.get("result"))[:200]
    elif any(e.get("permission_denials") for e in results):
        out["error"] = "the harness denied a tool call"
    elif model not in served:
        out["error"] = f"served by {sorted(served)}, not {model}"
    return out


def launch_solver(solver: Solver, workspace: Path, home: Path, prompt: str) -> dict[str, Any]:
    """One cold session: no memory, no network, no instructions beyond the prompt."""
    shutil.rmtree(home, ignore_errors=True)
    home.mkdir(parents=True)
    argv = claude_argv(solver.model, prompt, allowed_tools=SOLVER_TOOLS, extra_args=SOLVER_FLAGS)
    sandbox = Sandbox(solver.venv, workspace, home)
    keep = ("PATH", "ANTHROPIC_AUTH_TOKEN")
    started = time.monotonic()
    try:
        done = solver.launch(
            sandbox.argv(argv, solver.gateway),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            stdin=subprocess.DEVNULL,
            check=False,
            env={name: os.environ[name] for name in keep if name in os.environ},
            timeout=SOLVE_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired:
        return {"timed_out": True, "wall_seconds": round(time.monotonic() - started, 1)}
    wall = round(time.monotonic() - started, 1)
    return {**read_telemetry(done.stdout, solver.model), "wall_seconds": wall}


def grade_workspace(
    solver: Solver, plan: Plan, row: Mapping[str, Any], workspace: Path, scratch: Path
) -> dict[str, Any]:
    """Grade the workspace. A miss is graded twice, so a slow machine cannot fail a model."""
    started = time.monotonic()
    try:
        outcomes = grade(solver.repo, solver.venv, plan, scratch, workspace)
        if any(outcomes.get(key) != core.PASS for key in row["hidden"]):
            again = grade(solver.repo, solver.venv, plan, scratch, workspace)
            outcomes = again | {key: v for key, v in outcomes.items() if v == core.PASS}
    except OSError as exc:  # for example, a file where the tree needs a directory
        return {"error": f"the workspace cannot be graded: {type(exc).__name__}"}
    seconds = round(time.monotonic() - started, 1)
    if not outcomes:
        return {"error": "the grader produced no results", "grade_seconds": seconds}
    scored = score(outcomes, row["hidden"], row["excused"], row["regression"])
    return {**scored, "grade_seconds": seconds}


def run_case(
    solver: Solver, case: Candidate, row: Mapping[str, Any], scratch: Path, attempts: int
) -> list[dict[str, Any]]:
    """One row per attempt. A later attempt runs only after a graded failure."""
    plan = make_plan(solver.repo, case)
    if plan is None:
        raise SandboxError(f"{row['id']}: the case has no plan")
    prompt = render_prompt(solver.repo, plan)
    shutil.rmtree(scratch, ignore_errors=True)
    workspace = scratch / "work"
    rows: list[dict[str, Any]] = []
    try:
        prepare_workspace(solver.repo, plan, workspace)
        for attempt in range(1, attempts + 1):
            text = prompt if attempt == 1 else prompt + feedback(rows[-1])
            result = launch_solver(solver, workspace, scratch / "home", text)
            if not result.get("error") and not result.get("timed_out"):
                result |= grade_workspace(solver, plan, row, workspace, scratch / "grade")
            head = {"id": base_row(case)["id"], "model": solver.model, "effort": EFFORT}
            rows.append(
                {
                    **head,
                    "attempt": attempt,
                    "grader": row["grader"],
                    **result,
                    "verdict": core.verdict(result),
                }
            )
            if rows[-1]["verdict"] in (core.ONE_SHOT, core.NO_RESULT):
                break
        return rows
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def feedback(last: Mapping[str, Any]) -> str:
    return RETRY.format(
        passed=last["hidden_pass"], total=last["hidden_total"], regressed=last["regression_fail"]
    )
