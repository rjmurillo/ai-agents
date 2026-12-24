"""Grade one source state of a one-shot case with its hidden tests (issue #8331).

The author's fix, the reviewed code, and a solver's workspace all go through
``grade``, so a hidden test is admitted by the same run that later scores it.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import xml.etree.ElementTree as ET
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

import _oneshot_cases_core as core
from _oneshot_cases_plan import Plan, is_source
from _oneshot_sandbox import (
    Sandbox,
    borrow_history,
    changed_paths,
    export_tree,
    git_text,
    put_file,
)

#: A case whose tests need longer costs more to grade than it is worth.
TEST_TIMEOUT_SECONDS = 150
MESSAGE_CHARS = 200


def read_junit(path: Path) -> dict[str, str]:
    """Map ``classname::name`` to ``pass`` or a failure message. Skipped tests are left out."""
    results: dict[str, str] = {}
    if not path.exists():
        return results
    for case in ET.parse(path).iter("testcase"):
        if case.find("skipped") is not None:
            continue
        key = f"{case.get('classname')}::{case.get('name')}"
        failure, error = case.find("failure"), case.find("error")
        if error is not None:
            results[key] = "error: " + (error.get("message") or "")[:MESSAGE_CHARS]
        elif failure is not None:
            results[key] = (failure.get("message") or "failed")[:MESSAGE_CHARS]
        else:
            results.setdefault(key, core.PASS)
    return results


def run_tests(
    venv: Path, tree: Path, out: Path, files: Sequence[str], git_dir: Path
) -> dict[str, str]:
    """Run test files in the sandbox. A timeout yields no results, never a pass."""
    out.mkdir(parents=True)
    options = ["-p", "no:cacheprovider", "-o", "addopts=", "--continue-on-collection-errors"]
    command = [f"{venv}/bin/python", "-m", "pytest", "-q", *options, "--junitxml=/out/junit.xml"]
    sandbox = Sandbox(venv, tree, out, read_only=(git_dir,))
    try:
        subprocess.run(
            sandbox.argv([*command, *files]),
            capture_output=True,
            check=False,
            stdin=subprocess.DEVNULL,
            env={"PATH": os.environ.get("PATH", os.defpath)},
            timeout=TEST_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired:
        return {}
    return read_junit(out / "junit.xml")


def copy_solution(plan: Plan, workspace: Path, tree: Path) -> None:
    """Move the solver's source into the grading tree. Its edits under ``tests/`` are ignored."""
    listed = git_text(workspace, "diff", "--name-only", "-z", "--no-renames", "HEAD")
    listed += git_text(workspace, "ls-files", "-z", "-o", "--exclude-standard")
    edited = {path for path in listed.split("\0") if path and not path.startswith("tests/")}
    for path in sorted(edited | set(plan.removed)):
        copy_file(workspace / path, tree / path)
    for main, copies in plan.source.items():
        for path in copies:
            copy_file(workspace / main, tree / path)


def copy_file(source: Path, target: Path) -> None:
    """Copy a regular file. A missing file or a symlink removes the target."""
    if source.is_symlink() or not source.is_file():
        target.unlink(missing_ok=True)
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)


def grade(repo: Path, venv: Path, plan: Plan, scratch: Path, state: Path | str) -> dict[str, str]:
    """Test outcomes for one state: a solver workspace, ``"gold"``, or ``"reviewed"``."""
    case = plan.case
    tree = scratch / "tree"
    shutil.rmtree(scratch, ignore_errors=True)
    export_tree(repo, case.commit, tree)
    git_dir = borrow_history(repo, case.commit, tree)
    for path in plan.overlay:
        put_file(repo, case.fix, path, tree)
    if isinstance(state, Path):
        copy_solution(plan, state, tree)
    elif state == "gold":
        for path in changed_paths(repo, case.commit, case.fix, deleted=True):
            if is_source(path):
                put_file(repo, case.fix, path, tree)
    try:
        return run_tests(venv, tree, scratch / "out", plan.test_files, git_dir)
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def score(
    outcomes: Mapping[str, str], hidden: Mapping[str, str], excused: Iterable[str], regression: int
) -> dict[str, Any]:
    """Counts only: no test name, no assertion text (issue #8331 amendment).

    ``hidden`` maps each hidden test to the digest of its failure on the
    reviewed code.
    """
    aside = {*hidden, *excused}
    kept = sum(value == core.PASS for key, value in outcomes.items() if key not in aside)
    failed = {k: outcomes[k] for k in hidden if outcomes.get(k, core.PASS) != core.PASS}
    behavior = {k: text for k, text in failed.items() if not core.is_interface_failure(text)}
    return {
        "hidden_pass": sum(outcomes.get(key) == core.PASS for key in hidden),
        "hidden_total": len(hidden),
        "behavior_fail": len(behavior),
        "same_as_reviewed": sum(
            core.failure_digest(text) == hidden[key] for key, text in behavior.items()
        ),
        "regression_fail": max(0, regression - kept),
        "regression_total": regression,
    }
