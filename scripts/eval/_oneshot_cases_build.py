"""Turn admitted review findings into frozen one-shot cases (issue #8331).

Spends no model call. Every candidate leaves with a status: ``ready`` or the
name of the screen that dropped it, so the discard report is complete.
"""

from __future__ import annotations

import ast
import subprocess
from collections import Counter
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import _oneshot_cases_core as core
from _oneshot_cases_grade import grade
from _oneshot_cases_plan import Candidate, Plan, make_plan, read_at, solution_leak, what_is_shown
from _oneshot_sandbox import SandboxError, blob_id

READY = "ready"
#: Statuses a busy machine can cause. ``build --retry`` runs them again.
RETRY = ("fix-does-not-pass", "reviewed-does-not-run", "unstable-grader", "build-error")


def base_row(case: Candidate) -> dict[str, Any]:
    return {
        "id": f"PR{case.pr}-{case.fix[:8]}",
        "pr": case.pr,
        "split": core.split_of(case.pr),
        "commit": case.commit,
        "merge_base": case.merge_base,
        "fix": case.fix,
        "findings": list(case.findings),
        "defect_class": core.primary_class(case.classes) if case.classes else None,
    }


def has_fair_test(shown: core.Shown, hidden_sources: Mapping[str, str]) -> bool:
    """True when some hidden test passes the static rules, so the controls are worth running."""
    for path, source in hidden_sources.items():
        for group, name in core.functions(ast.parse(source)):
            test = core.TestId(path, group, name)
            if name.startswith("test") and not core.unfair_reason(test, source, "", shown):
                return True
    return False


def judge_controls(
    shown: core.Shown,
    hidden_sources: Mapping[str, str],
    gold: Mapping[str, str],
    reviewed: Mapping[str, str],
) -> tuple[str, core.Selection]:
    """Status and hidden tests from one run of each control."""
    if core.PASS not in gold.values():
        return "fix-does-not-pass", core.Selection()
    if not reviewed:
        return "reviewed-does-not-run", core.Selection()
    chosen = core.select_hidden(gold, reviewed, hidden_sources, shown)
    fair = len(chosen.hidden) >= core.MIN_HIDDEN_TESTS
    return (READY if fair else "too-few-fair-tests"), chosen


def settle(
    chosen: core.Selection, gold: Mapping[str, str], reviewed: Mapping[str, str]
) -> core.Selection:
    """Keep the tests that a second run of each control sorts the same way."""
    steady = {key for key, outcome in gold.items() if outcome == core.PASS}
    fails = {key for key, outcome in reviewed.items() if outcome != core.PASS}
    hidden = [key for key in chosen.hidden if key in steady and key in fails]
    regression = [key for key in chosen.regression if key in steady]
    dropped = Counter(chosen.dropped)
    dropped["unstable"] = len(chosen.hidden) - len(hidden)
    return core.Selection(hidden=hidden, regression=regression, dropped=+dropped)


def run_controls(
    repo: Path, venv: Path, plan: Plan, scratch: Path, turn: int
) -> tuple[dict[str, str], dict[str, str]]:
    """Grade the author's fix and the reviewed code side by side."""
    with ThreadPoolExecutor(2) as pool:
        gold = pool.submit(grade, repo, venv, plan, scratch / f"gold{turn}", "gold")
        reviewed = pool.submit(grade, repo, venv, plan, scratch / f"reviewed{turn}", "reviewed")
        return gold.result(), reviewed.result()


def build_case(repo: Path, venv: Path, case: Candidate, scratch: Path) -> dict[str, Any]:
    """Run the controls for one candidate and return its corpus row."""
    row = base_row(case)
    try:
        plan = make_plan(repo, case)
        if plan is None:
            return {**row, "status": "no-source-or-test-change"}
        shown = what_is_shown(repo, plan)
        leak = solution_leak(repo, plan, shown)
        if leak is not None:
            return {**row, "status": leak}
        sources = read_at(repo, case.fix, plan.hidden_files)
        if not has_fair_test(shown, sources):
            return {**row, "status": "too-few-fair-tests"}
        gold, reviewed = run_controls(repo, venv, plan, scratch, 1)
        status, chosen = judge_controls(shown, sources, gold, reviewed)
        if status == READY:
            chosen = settle(chosen, *run_controls(repo, venv, plan, scratch, 2))
            if len(chosen.hidden) < core.MIN_HIDDEN_TESTS:
                status = "unstable-grader"
        row["dropped_tests"] = dict(sorted(chosen.dropped.items()))
        if status != READY:
            return {**row, "status": status}
        failures = {key: core.failure_digest(reviewed[key]) for key in chosen.hidden}
        blobs = {path: blob_id(repo, case.fix, path) or "" for path in plan.overlay}
        counted = {*chosen.hidden, *chosen.regression}
        return {
            **row,
            "status": READY,
            "grader": core.grader_digest(blobs, failures, chosen.regression),
            "hidden": failures,
            "regression": len(chosen.regression),
            "excused": sorted((set(gold) | set(reviewed)) - counted),
            "source_files": len(plan.source),
        }
    except (SandboxError, SyntaxError, subprocess.SubprocessError, OSError) as exc:
        return {**row, "status": "build-error", "error": f"{type(exc).__name__}: {exc}"[:200]}
