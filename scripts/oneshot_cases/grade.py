"""Grade one source state of a one-shot case with its hidden tests (issue #8331).

The author's fix, the reviewed code, and a solver's workspace all go through
``grade``, so a hidden test is admitted by the same run that later scores it.
"""

from __future__ import annotations

import os
import shutil
import stat
from importlib import import_module
from pathlib import Path
from typing import TYPE_CHECKING

from scripts.oneshot_cases import rules
from scripts.oneshot_cases.plan import is_source
from scripts.oneshot_cases.sandbox import (
    Sandbox,
    borrow_history,
    changed_paths,
    export_tree,
    inside,
    put_files,
    regular_files,
    run_process,
)

if TYPE_CHECKING:
    from collections.abc import Collection, Iterable, Mapping, Sequence

    from scripts.oneshot_cases.plan import Plan
    from scripts.oneshot_cases.rules import Record

# Its reader refuses a report that declares a DTD. Solver code can write the report.
smoke_report = import_module("scripts.validation.assert_smoke_ran")
read_testcases = vars(smoke_report)["_iter_testcases"]

#: A case whose tests need longer costs more to grade than it is worth.
TEST_TIMEOUT_SECONDS = 150
MESSAGE_CHARS = 200
MAX_REPORT_BYTES = 50_000_000
#: Files that steer Python or pytest instead of the change under test.
HARNESS_FILES = frozenset(
    {
        *("conftest.py", "pytest.ini", ".pytest.ini", "pytest.toml", ".pytest.toml"),
        *("pyproject.toml", "tox.ini", "setup.cfg"),
    }
)


def is_report(path: Path) -> bool:
    """Code under test can replace the report with a link, a pipe, or a huge file.

    Returns:
        True when the host can safely read the report.
    """
    try:
        info = path.lstat()
    except OSError:
        return False
    return stat.S_ISREG(info.st_mode) and info.st_size <= MAX_REPORT_BYTES


def read_junit(path: Path) -> dict[str, str]:
    """Skipped tests are left out. A report that cannot be read has no results.

    Returns:
        ``classname::name`` mapped to ``pass`` or a failure message.
    """
    results: dict[str, str] = {}
    if not is_report(path):
        return results
    try:
        testcases = read_testcases(path)
    except (smoke_report.SmokeReportError, UnicodeDecodeError):
        return results
    for case in testcases:
        key = f"{case.get('classname')}::{case.get('name')}"
        failure, error = case.find("failure"), case.find("error")
        if case.find("skipped") is not None:
            continue
        if error is not None:
            results[key] = "error: " + (error.get("message") or "")[:MESSAGE_CHARS]
        elif failure is not None:
            results[key] = (failure.get("message") or "failed")[:MESSAGE_CHARS]
        else:
            results.setdefault(key, rules.PASSED)
    return results


def run_tests(
    venv: Path, tree: Path, out: Path, files: Sequence[str], git_dir: Path
) -> dict[str, str]:
    """A timeout yields no results, never a pass.

    Returns:
        The outcomes of test files run in the sandbox.
    """
    out.mkdir(parents=True)
    options = ["-p", "no:cacheprovider", "-o", "addopts=", "--continue-on-collection-errors"]
    command = [f"{venv}/bin/python", "-m", "pytest", "-q", *options, "--junitxml=/out/junit.xml"]
    sandbox = Sandbox(venv, tree, out, read_only=(git_dir,))
    code, *_ = run_process(
        sandbox.argv([*command, *files]),
        tree,
        {"PATH": os.environ.get("PATH", os.defpath)},
        timeout=TEST_TIMEOUT_SECONDS,
    )
    return read_junit(out / "junit.xml") if code is not None else {}


def is_solution(path: str, before: Collection[str]) -> bool:
    """Python starts pytest from the root of the tree, so a new module or package
    there could stand in for pytest itself. A new file needs an existing
    top-level folder.

    Returns:
        True when a changed file may reach the grading tree.
    """
    top, slash, _ = path.partition("/")
    if top == "tests" or Path(path).name in HARNESS_FILES:
        return False
    return path in before or (bool(slash) and any(p.startswith(f"{top}/") for p in before))


def copy_solution(plan: Plan, workspace: Path, tree: Path) -> None:
    """Move the solver's source into the grading tree.

    The solver owned the workspace, its ``.git`` included. So no git command runs
    there: a planted config would execute outside the sandbox. The edits come
    from a comparison with the exported grading tree, and no symlink is followed.

    This stops a stray file from steering the tests. It does not stop code that
    sets out to cheat, because the code under test shares the test process.
    """
    asked = set(plan.removed)
    before = regular_files(tree)
    after = regular_files(workspace)
    for path in sorted({*before, *after, *asked}):
        if path in asked or is_solution(path, before):
            replace_file(after.get(path), inside(tree, path))
    for main, copies in plan.source.items():
        for path in copies:
            replace_file(after.get(main), inside(tree, path))


def replace_file(source: Path | None, target: Path) -> None:
    """Copy a regular file over the target. No source removes the target."""
    if source is None or target.is_symlink():
        target.unlink(missing_ok=True)
    if source is not None:
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)


def grade(repo: Path, venv: Path, plan: Plan, scratch: Path, state: Path | str) -> dict[str, str]:
    """The state is a solver workspace, ``"gold"``, or ``"reviewed"``.

    Returns:
        The test outcomes for one state.
    """
    case = plan.case
    tree = scratch / "tree"
    shutil.rmtree(scratch, ignore_errors=True)
    export_tree(repo, case.commit, tree)
    git_dir = borrow_history(repo, case.commit, tree)
    put_files(repo, case.fix, plan.overlay, tree)
    if isinstance(state, Path):
        copy_solution(plan, state, tree)
    elif state == "gold":
        changed = changed_paths(repo, case.commit, case.fix, deleted=True)
        put_files(repo, case.fix, [path for path in changed if is_source(path)], tree)
    try:
        return run_tests(venv, tree, scratch / "out", plan.test_files, git_dir)
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def score(
    outcomes: Mapping[str, str], hidden: Mapping[str, str], excused: Iterable[str], regression: int
) -> Record:
    """``hidden`` maps each hidden test to the digest of its failure on the
    reviewed code. A hidden test without an outcome was skipped, or its file did not
    import. It showed no behavior, so ``behavior_fail`` leaves it out.

    ``regression`` is how many visible tests must pass. A visible test that fails
    counts on its own, so a test that is new to the grader cannot make up for it.

    Returns:
        Counts only: no test name, no assertion text (issue #8331 amendment).
    """
    aside = {*hidden, *excused}
    visible = [value == rules.PASSED for key, value in outcomes.items() if key not in aside]
    broken = visible.count(False)
    failed = {k: outcomes[k] for k in hidden if outcomes.get(k, rules.PASSED) != rules.PASSED}
    behavior = {k: text for k, text in failed.items() if not rules.is_interface_failure(text)}
    return {
        "hidden_pass": sum(outcomes.get(key) == rules.PASSED for key in hidden),
        "hidden_total": len(hidden),
        "behavior_fail": len(behavior),
        "same_as_reviewed": sum(
            rules.failure_digest(text) == hidden[key] for key, text in behavior.items()
        ),
        "regression_fail": max(broken, regression - visible.count(True)),
        "regression_total": regression,
    }
