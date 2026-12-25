"""Turn admitted review findings into frozen one-shot cases (issue #8331).

Spends no model call. Every candidate leaves with a status: ``ready`` or the
name of the screen that dropped it, so the discard report is complete.
"""

from __future__ import annotations

import ast
import shutil
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from typing import TYPE_CHECKING

from scripts.oneshot_cases import rules
from scripts.oneshot_cases.grade import grade
from scripts.oneshot_cases.plan import (
    is_source,
    make_plan,
    read_at,
    solution_leak,
    source_lines,
    what_is_shown,
)
from scripts.oneshot_cases.sandbox import (
    SandboxError,
    blob_id,
    changed_paths,
    export_tree,
    put_files,
)

if TYPE_CHECKING:
    from collections.abc import Collection, Mapping
    from pathlib import Path

    from scripts.oneshot_cases.plan import Candidate, Plan
    from scripts.oneshot_cases.rules import Record, Selection, Shown

    Outcomes = Mapping[str, str]

READY = "ready"
TOO_FEW = "too-few-fair-tests"
#: Statuses a busy machine can cause. ``build --retry`` runs them again.
RETRY = frozenset({"fix-does-not-pass", "reviewed-does-not-run", "unstable-grader", "build-error"})
ERROR_CHARS = 200
#: A larger change does not fit one session at a sane cost.
MAX_SOURCE_LINES = 1000
NOTHING = rules.Selection([], [], {})


def base_row(case: Candidate) -> Record:
    """
    Returns:
        The part of a corpus row that no control run can change.
    """
    return {
        "id": f"PR{case.pr}-{case.fix[:8]}",
        "pr": case.pr,
        "split": rules.split_of(case.pr),
        "commit": case.commit,
        "merge_base": case.merge_base,
        "fix": case.fix,
        "findings": list(case.findings),
        "defect_class": rules.primary_class(case.classes) if case.classes else None,
    }


def has_fair_test(shown: Shown, hidden_sources: Mapping[str, str]) -> bool:
    """Without one, the controls are not worth running.

    Returns:
        True when some hidden test passes the static rules.
    """
    tests = (
        (rules.NodeId(path, group, name), source)
        for path, source in hidden_sources.items()
        for group, name in rules.functions(ast.parse(source))
        if name.startswith("test")
    )
    return any(rules.unfair_reason(test, source, "", shown) is None for test, source in tests)


def judge_controls(
    shown: Shown, hidden_sources: Mapping[str, str], gold: Outcomes, reviewed: Outcomes
) -> tuple[str, Selection]:
    """
    Returns:
        The status and the hidden tests from one run of each control.
    """
    if rules.PASSED not in gold.values():
        return "fix-does-not-pass", NOTHING
    if not reviewed:
        return "reviewed-does-not-run", NOTHING
    chosen = rules.select_hidden(gold, reviewed, hidden_sources, shown)
    fair = len(chosen.hidden) >= rules.MIN_HIDDEN_TESTS
    return (READY if fair else TOO_FEW), chosen


def settle(chosen: Selection, before: Outcomes, gold: Outcomes, reviewed: Outcomes) -> Selection:
    """``before`` holds the first run of the reviewed code. A failure line that
    moves between two runs of the same code cannot identify a defect.

    Returns:
        The tests that a second run of each control sorts the same way.
    """
    steady = {key for key, outcome in gold.items() if outcome == rules.PASSED}
    fails = {
        key
        for key in before.keys() & reviewed.keys()
        if reviewed[key] != rules.PASSED
        and rules.failure_digest(before[key]) == rules.failure_digest(reviewed[key])
    }
    hidden = [key for key in chosen.hidden if key in steady and key in fails]
    regression = [key for key in chosen.regression if key in steady]
    dropped = Counter(chosen.dropped)
    dropped["unstable"] = len(chosen.hidden) - len(hidden)
    return rules.Selection(hidden=hidden, regression=regression, dropped=+dropped)


def keep_own(chosen: Selection, own: Collection[str]) -> Selection:
    """
    Returns:
        The selection without the hidden tests that came with an earlier fix.
    """
    hidden = [key for key in chosen.hidden if key in own]
    dropped = Counter(chosen.dropped)
    dropped["earlier-fix"] = len(chosen.hidden) - len(hidden)
    return rules.Selection(hidden=hidden, regression=chosen.regression, dropped=+dropped)


def hand_over(repo: Path, plan: Plan, workspace: Path) -> Path:
    """
    Returns:
        A workspace that holds the author's fix, as if a solver had written it.
    """
    case = plan.case
    export_tree(repo, case.commit, workspace)
    changed = changed_paths(repo, case.commit, case.fix, deleted=True)
    put_files(repo, case.fix, [path for path in changed if is_source(path)], workspace)
    return workspace


def run_controls(
    repo: Path, venv: Path, plan: Plan, scratch: Path, turn: int
) -> tuple[dict[str, str], dict[str, str]]:
    """The first run puts the fix in place directly. The second one hands it over
    like a solver's work, so a test that no solver could pass drops out.

    Returns:
        The outcomes on the author's fix and on the reviewed code.
    """
    workspace = scratch / "fix"
    try:
        state = "gold" if turn == 1 else hand_over(repo, plan, workspace)
        name = "gold1" if turn == 1 else "handed2"
        with ThreadPoolExecutor(2) as pool:
            gold = pool.submit(grade, repo, venv, plan, scratch / name, state)
            reviewed = pool.submit(grade, repo, venv, plan, scratch / f"reviewed{turn}", "reviewed")
            return gold.result(), reviewed.result()
    finally:
        shutil.rmtree(workspace, ignore_errors=True)


def freeze(repo: Path, venv: Path, plan: Plan, scratch: Path, shown: Shown) -> Record:
    """
    Returns:
        The status and the frozen grader, after two runs of each control.
    """
    sources = read_at(repo, plan.case.fix, plan.hidden_files)
    if not has_fair_test(shown, sources):
        return {"status": TOO_FEW}
    gold, reviewed = run_controls(repo, venv, plan, scratch, 1)
    status, chosen = judge_controls(shown, sources, gold, reviewed)
    if status == READY:
        chosen = settle(chosen, reviewed, *run_controls(repo, venv, plan, scratch, 2))
        earlier = read_at(repo, f"{plan.case.fix}^", plan.hidden_files)
        own = rules.changed_tests(chosen.hidden, sources, earlier)
        if len(chosen.hidden) < rules.MIN_HIDDEN_TESTS:
            status = "unstable-grader"
        elif len(own) < rules.MIN_HIDDEN_TESTS:
            status = "tests-of-an-earlier-fix"
        else:
            chosen = keep_own(chosen, own)
    dropped = {"dropped_tests": dict(sorted(chosen.dropped.items()))}
    if status != READY:
        return {**dropped, "status": status}
    failures = {key: rules.failure_digest(reviewed[key]) for key in chosen.hidden}
    blobs = {path: blob_id(repo, plan.case.fix, path) or "" for path in plan.overlay}
    counted = {*chosen.hidden, *chosen.regression}
    return {
        **dropped,
        "status": READY,
        "grader": rules.grader_digest(blobs, failures, chosen.regression),
        "hidden": failures,
        "regression": len(chosen.regression),
        "excused": sorted((set(gold) | set(reviewed)) - counted),
        "source_files": len(plan.source),
    }


def screen(repo: Path, venv: Path, case: Candidate, scratch: Path) -> Record:
    """
    Returns:
        The status of a candidate, cheapest screen first.
    """
    plan = make_plan(repo, case)
    if plan is None:
        return {"status": "no-source-or-test-change"}
    size = {"source_lines": source_lines(repo, plan)}
    if size["source_lines"] > MAX_SOURCE_LINES:
        return {**size, "status": "change-too-large"}
    shown = what_is_shown(repo, plan)
    leak = solution_leak(repo, plan, shown)
    found = {"status": leak} if leak else freeze(repo, venv, plan, scratch, shown)
    return {**size, **found}


def build_case(repo: Path, venv: Path, case: Candidate, scratch: Path) -> Record:
    """
    Returns:
        The corpus row of one candidate. A failure becomes a named status.
    """
    try:
        found = screen(repo, venv, case, scratch)
    except (SandboxError, SyntaxError, OSError) as exc:
        reason = f"{type(exc).__name__}: {exc}"[:ERROR_CHARS]
        found = {"status": "build-error", "error": reason}
    return {**base_row(case), **found}
