"""Run a model cold on a one-shot case and grade what it wrote (issue #8331)."""

from __future__ import annotations

import os
import shutil
import time
from collections import Counter
from importlib import import_module
from typing import TYPE_CHECKING, NamedTuple

from scripts.oneshot_cases import rules
from scripts.oneshot_cases.build import base_row
from scripts.oneshot_cases.grade import grade, score
from scripts.oneshot_cases.plan import make_plan, render_prompt
from scripts.oneshot_cases.sandbox import (
    Sandbox,
    SandboxError,
    export_tree,
    fresh_history,
    put_files,
    run_process,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping
    from pathlib import Path

    from scripts.oneshot_cases.plan import Candidate, Plan
    from scripts.oneshot_cases.rules import Record
    from scripts.oneshot_cases.sandbox import Gateway

    #: Exit code or None, stdout, stderr, and why no exit code exists.
    Finished = tuple[int | None, str, str, str]

claude_argv = import_module("_control_ablation_claude").claude_argv
runtime_output = import_module("_runtime_output")

SOLVER_TOOLS = "Bash,Read,Edit,Write,Glob,Grep"
EFFORT = "high"
#: These override the shared argv. The default mode refuses writes under ``.claude/``, where
#: much of the source lives, and project settings would load the repository's hooks and
#: ``CLAUDE.md`` into a run that must be cold. The sandbox is the containment.
SOLVER_FLAGS = (
    *("--permission-mode", "bypassPermissions"),
    *("--setting-sources", ""),
    *("--effort", EFFORT),
)
SOLVE_TIMEOUT_SECONDS = 3600
INPUT_KEYS = ("inputTokens", "cacheCreationInputTokens", "cacheReadInputTokens")
ERROR_CHARS = 200
LAST_VERDICTS = frozenset({rules.ONE_SHOT, rules.NO_RESULT})

RETRY = """

An earlier attempt at this change is already in the working tree. Of the held-out tests, \
{passed} of {total} pass. Of the other tests, {regressed} that should pass do not. \
Find what the change still gets wrong and fix it.
"""


class Solver(NamedTuple):
    """Where and with what model a case runs."""

    repo: Path
    venv: Path
    gateway: Gateway
    model: str
    launch: Callable[..., Finished] = run_process


def prepare_workspace(repo: Path, plan: Plan, workspace: Path) -> None:
    """Write the reviewed tree with the change's source taken back to the merge base."""
    export_tree(repo, plan.case.commit, workspace)
    put_files(repo, plan.case.merge_base, plan.removed, workspace)
    fresh_history(workspace)


def stream_problem(results: list[Record], model: str) -> str | None:
    """
    Returns:
        Why a finished stream voids its run, or None.
    """
    last = results[-1]
    served = last.get("modelUsage") or {}
    if last.get("is_error"):
        return str(last.get("result"))[:ERROR_CHARS]
    if any(event.get("permission_denials") for event in results):
        return "the harness denied a tool call"
    return None if model in served else f"served by {sorted(served)}, not {model}"


def read_telemetry(stdout: str, model: str) -> Record:
    """
    Returns:
        Tokens, cost, and turns from the stream, with an ``error`` that voids the run.
    """
    try:
        events = runtime_output.parse_events(stdout)
    except runtime_output.RuntimeOutputError as exc:
        return {"error": f"unreadable stream: {exc}"[:ERROR_CHARS]}
    results = [event for event in events if event.get("type") == "result"]
    if not results:
        return {"error": "the stream has no result event"}
    # A session can report twice, and only cost and modelUsage are cumulative. A crash
    # report has neither, so they come from the last report that has them.
    last = next((event for event in reversed(results) if event.get("modelUsage")), results[-1])
    spent: Counter[str] = Counter()
    for usage in (last.get("modelUsage") or {}).values():
        spent.update({key: n for key, n in usage.items() if isinstance(n, int)})
    versions = [event["claude_code_version"] for event in events if "claude_code_version" in event]
    problem = stream_problem(results, model)
    return {
        "cli_version": versions[0] if versions else None,
        "turns": sum(int(event.get("num_turns") or 0) for event in results),
        "cost_usd": last.get("total_cost_usd"),
        "output_tokens": spent["outputTokens"],
        "input_tokens": sum(spent[key] for key in INPUT_KEYS),
        **({"error": problem} if problem else {}),
    }


def launch_solver(solver: Solver, workspace: Path, home: Path, prompt: str) -> Record:
    """The session has no memory, no network, and no instructions beyond the prompt.

    Returns:
        The telemetry of one cold session.
    """
    shutil.rmtree(home, ignore_errors=True)
    home.mkdir(parents=True)
    argv = claude_argv(solver.model, prompt, allowed_tools=SOLVER_TOOLS, extra_args=SOLVER_FLAGS)
    sandbox = Sandbox(solver.venv, workspace, home)
    keep = ("PATH", "ANTHROPIC_AUTH_TOKEN")
    started = time.monotonic()
    code, stdout, _, detail = solver.launch(
        sandbox.argv(argv, solver.gateway),
        home,
        {name: os.environ[name] for name in keep if name in os.environ},
        timeout=SOLVE_TIMEOUT_SECONDS,
    )
    wall = {"wall_seconds": round(time.monotonic() - started, 1)}
    if code is None:
        return {**wall, "timed_out": detail.startswith("timed out"), "error": detail}
    return {**read_telemetry(stdout, solver.model), **wall}


def count_passes(outcomes: Mapping[str, str], row: Record) -> Record:
    return score(outcomes, row["hidden"], row["regression"])


def agreed(
    first: Mapping[str, str], again: Mapping[str, str], hidden: Mapping[str, str]
) -> dict[str, str]:
    """A pass in either run stands, and a failure needs both. When the runs disagree
    on the failure line, the line that differs from the reviewed one stands.

    Returns:
        The outcomes that two gradings of one workspace support.
    """

    def line(key: str) -> str:
        told = [run[key] for run in (first, again)]
        return next((t for t in told if rules.failure_digest(t) != hidden.get(key)), told[0])

    failed = {key: line(key) for key in first.keys() & again.keys()}
    passed = {k: v for run in (first, again) for k, v in run.items() if v == rules.PASSED}
    return failed | passed


def unproved(first: Mapping[str, str], again: Mapping[str, str], row: Record) -> bool:
    """
    Returns:
        True when a test of the grader failed in one grading, gave no result in the
        other, and no other test of the grader failed in both.
    """
    visible = set(row["regression"])

    def failed(run: Mapping[str, str]) -> set[str]:
        broken = {key for key, text in run.items() if text != rules.PASSED}
        return {k for k in broken if k in row["hidden"] or rules.visible_id(k) in visible}

    one, other = failed(first), failed(again)
    return bool((one | other) & (first.keys() ^ again.keys())) and not one & other


def outcomes_of(
    solver: Solver, plan: Plan, row: Record, workspace: Path, scratch: Path
) -> dict[str, str]:
    """A miss is graded twice, so a slow machine cannot fail a model.

    Returns:
        The outcomes for a workspace, or none when the two gradings settle nothing: a
        miss that only one shows, or no proved miss next to a failure without a rerun.
    """

    def solved(outcomes: Mapping[str, str]) -> bool:
        counts = count_passes(outcomes, row)
        return counts["hidden_pass"] == counts["hidden_total"] and not counts["regression_fail"]

    first = grade(solver.repo, solver.venv, plan, scratch, workspace)
    if solved(first):
        return first
    again = grade(solver.repo, solver.venv, plan, scratch, workspace)
    merged = agreed(first, again, row["hidden"])
    if unproved(first, again, row):
        return {}
    return merged if (first and again) or solved(merged) else {}


def grade_workspace(
    solver: Solver, plan: Plan, row: Record, workspace: Path, scratch: Path
) -> Record:
    """
    Returns:
        The pass counts for a workspace, or an ``error``.
    """
    started = time.monotonic()
    try:
        outcomes = outcomes_of(solver, plan, row, workspace, scratch)
    except (OSError, SandboxError) as exc:  # a file where the tree needs a directory
        return {"error": f"the workspace cannot be graded: {type(exc).__name__}"}
    seconds = {"grade_seconds": round(time.monotonic() - started, 1)}
    if not outcomes:
        return {**seconds, "error": "the grader produced no results"}
    return {**count_passes(outcomes, row), **seconds}


def run_case(
    solver: Solver, case: Candidate, row: Record, scratch: Path, attempts: int
) -> list[Record]:
    """
    Returns:
        One row per attempt. A later attempt runs only after a graded failure.

    Raises:
        SandboxError: The repository no longer holds the case.
    """
    plan = make_plan(solver.repo, case)
    if plan is None:
        detail = f"{row['id']}: the case has no plan"
        raise SandboxError(detail)
    prompt = render_prompt(solver.repo, plan)
    head = {"id": base_row(case)["id"], "model": solver.model, "effort": EFFORT}
    shutil.rmtree(scratch, ignore_errors=True)
    workspace = scratch / "work"
    rows: list[Record] = []
    try:
        prepare_workspace(solver.repo, plan, workspace)
        while len(rows) < attempts and not (rows and rows[-1]["verdict"] in LAST_VERDICTS):
            text = prompt + feedback(rows[-1]) if rows else prompt
            result = launch_solver(solver, workspace, scratch / "home", text)
            if not result.get("error"):
                result |= grade_workspace(solver, plan, row, workspace, scratch / "grade")
            seen = {"attempt": len(rows) + 1, "grader": row["grader"], **result}
            rows.append({**head, **seen, "verdict": rules.verdict(result)})
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    return rows


def feedback(last: Record) -> str:
    """
    Returns:
        The text a second attempt gets: pass counts and nothing else.
    """
    return RETRY.format(
        passed=last["hidden_pass"], total=last["hidden_total"], regressed=last["regression_fail"]
    )
