"""Grade a run record with the tests that shipped with the real fix.

The worker never saw these tests. Its diff is applied to a clean launch base,
without its changes to test files and test settings, and the tests run in a
sandbox with no network. The grader reads the record and its scenario only, so any
record in the format can be graded, on any host with the repository's history.
"""

from __future__ import annotations

import base64
import os
import tempfile
from pathlib import Path, PurePosixPath
from types import MappingProxyType
from typing import TYPE_CHECKING, NamedTuple

from scripts.cradle.record import REPO_ROOT, Record
from scripts.cradle.sandbox import CradleError
from scripts.cradle.tree import entries, export_files, own_git, put_entry
from scripts.oneshot_cases import rules
from scripts.oneshot_cases.grade import is_solution, run_tests
from scripts.oneshot_cases.sandbox import borrow_history

if TYPE_CHECKING:
    from collections.abc import Collection, Mapping, Sequence

    from scripts.cradle.scenario import Part, Scenario

MISSING = "no result"
NO_ISSUES: Mapping[int, bool] = MappingProxyType({})


class Grade(NamedTuple):
    """The verdict on one record. ``accepted`` is None when the run does not count."""

    accepted: bool | None
    reason: str
    outcomes: Mapping[str, str]
    #: For each real issue of the scenario, whether all its tests passed.
    issues: Mapping[int, bool] = NO_ISSUES


def displaces(path: str, kept: Collection[str]) -> bool:
    """
    Returns:
        Whether a file at ``path`` takes the place of a test file or a test setting:
        one that is a folder of the path, or one in a folder that the path replaces.
    """
    above = {folder.as_posix() for folder in PurePosixPath(path).parents}
    return not above.isdisjoint(kept) or any(name.startswith(f"{path}/") for name in kept)


def _graded_tree(
    repo: Path, scenario: Scenario, changed: Path | None, scratch: Path
) -> tuple[Path, Path]:
    """Build the launch base, the solution's source files, and the tests of the fix.

    Returns:
        The tree to test, and the object store that its git borrows.
    """
    tree = scratch / "graded"
    export_files(repo, scenario.base_sha, tree)
    # Before the worker's files come in, so none of them can act as a git hook.
    objects = borrow_history(repo, scenario.base_sha, tree)
    if changed is not None:
        before, after = entries(tree), entries(changed)
        for path in before.keys() - after.keys():
            if is_solution(path, before):
                before[path].unlink()
        kept = {path for path in before if not is_solution(path, before)}
        for path, held in after.items():
            if is_solution(path, before) and not displaces(path, kept):
                put_entry(held, tree, path)
    shipped = [(part.fix_sha, path) for part in scenario.parts for path in part.test_files]
    for number, (fix, path) in enumerate(shipped):
        held = scratch / f"test-{number}"
        held.write_bytes(own_git(repo, "cat-file", "blob", f"{fix}:{path}"))
        put_entry(held, tree, path)
    return tree, objects


def run_accept_tests(
    scenario: Scenario, changed: Path | None, venv: Path, scratch: Path, repo: Path = REPO_ROOT
) -> dict[str, str]:
    """Run the tests of the fix on a solution, or on the launch base for None.

    Returns:
        Every test in the files and its outcome.
    """
    tree, objects = _graded_tree(repo, scenario, changed, scratch)
    return run_tests(venv, tree, scratch / "out", scenario.test_files, objects)


def _apply(repo: Path, record: Record, scenario: Scenario, scratch: Path) -> Path:
    """Rebuild the worker's final files from the diff in the record.

    Returns:
        The tree with the diff applied.

    Raises:
        CradleError: The diff does not give the tree that the record names.
    """
    result = record["result"]
    tree = scratch / "solution"
    export_files(repo, scenario.base_sha, tree)
    borrow_history(repo, scenario.base_sha, tree)
    raw = (
        base64.b64decode(result["diff"])
        if result["diff_encoding"] == "base64"
        else result["diff"].encode()
    )
    if raw:
        patch = scratch / "record.patch"
        patch.write_bytes(raw)
        # The borrowed index holds no file times yet, and apply takes that for a change.
        own_git(tree, "update-index", "--refresh")
        own_git(tree, "apply", "--index", "--whitespace=nowarn", str(patch))
    if own_git(tree, "write-tree").decode().strip() != result["tree_sha"]:
        message = f"{record['run_id']}: the diff does not give the tree in the record"
        raise CradleError(message)
    return tree


def grade_record(record: Record, scenario: Scenario, venv: Path, repo: Path = REPO_ROOT) -> Grade:
    """Grade one record. An infrastructure error is never a wrong answer.

    Returns:
        The verdict, and the outcome of each test that must pass.

    Raises:
        CradleError: The record belongs to another scenario or launch base.
    """
    if (record["scenario_id"], record["subject"]["base_sha"]) != (scenario.id, scenario.base_sha):
        message = f"{record['run_id']} is not a run of {scenario.id} at its launch base"
        raise CradleError(message)
    if record["status"] == "infrastructure_error" or record["result"]["diff"] is None:
        return Grade(None, f"the run does not count: {record['status_detail']}", {})
    with tempfile.TemporaryDirectory(prefix="cradle-grade-") as folder:
        scratch = Path(folder)
        solution = _apply(repo, record, scenario, scratch)
        found = run_accept_tests(scenario, solution, venv, scratch, repo)
        # The launch base is the control: it shows whether the diff or the host is at fault.
        control = scratch / "control"
        control.mkdir()
        if not found and not run_accept_tests(scenario, None, venv, control, repo):
            return Grade(None, "the tests give no results on this host", {})
    outcomes = {name: found.get(name, MISSING) for name in scenario.tests}
    failed = {name for name, outcome in outcomes.items() if outcome != rules.PASSED}
    reason = f"{len(failed)} of {len(outcomes)} tests failed" if failed else "all tests passed"
    issues = {part.issue: failed.isdisjoint(part.tests) for part in scenario.parts}
    return Grade(not failed, reason, outcomes, issues)


def _with_fixes(repo: Path, scenario: Scenario, parts: Sequence[Part], tree: Path) -> Path:
    """Build the launch base with the real fixes of some parts, without their test files.

    A queue has one base and several fixes, so no commit holds this tree. A fix can also
    change a file that is younger than the base, such as a copy for a new host. That part
    has nothing to change here, so it is left out.

    Returns:
        The tree.
    """
    export_files(repo, scenario.base_sha, tree)
    borrow_history(repo, scenario.base_sha, tree)
    # The borrowed index holds no file times yet, and apply takes that for a change.
    own_git(tree, "update-index", "--refresh")
    for part in parts:
        span = (f"{part.fix_sha}^", part.fix_sha)
        listing = ("diff", "-z", "--name-only", "--no-renames", "--diff-filter=MD", *span)
        old = [name for name in os.fsdecode(own_git(repo, *listing)).split("\0") if name]
        younger = [name for name in old if not os.path.lexists(tree / name)]
        skip = [f":(exclude,literal){path}" for path in (*part.test_files, *younger)]
        patch = tree.with_name(f"{tree.name}-{part.issue}.patch")
        change = own_git(repo, "diff", "--binary", "--full-index", *span, "--", ".", *skip)
        if not change:
            continue
        patch.write_bytes(change)
        own_git(tree, "apply", "--3way", "--whitespace=nowarn", str(patch))
    return tree


def scenario_tests(scenario: Scenario, venv: Path, repo: Path = REPO_ROOT) -> dict[str, str]:
    """Find the tests that pass with the real fix and do not pass at the launch base.

    A test of a queue must pass with the fix of its own issue alone, and with all fixes
    together. So no grade of one issue depends on the work for another one. A test that the
    scenario lists for another issue than the one that turns it green is left out.

    Returns:
        What each one did at the launch base. A scenario may list only these.

    Raises:
        CradleError: The tests did not run with the fix, so the host is at fault or the files.
    """
    with tempfile.TemporaryDirectory(prefix="cradle-check-") as folder:
        scratch = Path(folder)

        def outcomes(name: str, chosen: Scenario, fixes: Sequence[Part]) -> dict[str, str]:
            place = scratch / name
            place.mkdir()
            tree = _with_fixes(repo, scenario, fixes, scratch / f"fix-{name}") if fixes else None
            return run_accept_tests(chosen, tree, venv, place, repo)

        base = outcomes("base", scenario, ())
        fixed = outcomes("all", scenario, scenario.parts)
        if not fixed:
            message = f"the tests of {scenario.id} give no results with the fix on this host"
            raise CradleError(message)
        if len(scenario.parts) > 1:
            alone: dict[str, str] = {}
            for part in scenario.parts:
                foreign = set(scenario.tests) - set(part.tests)
                own = outcomes(str(part.issue), scenario._replace(parts=(part,)), (part,))
                alone |= {name: own[name] for name in own if name not in foreign}
            fixed = {
                name: alone.get(name, "no result") for name in fixed if fixed[name] == rules.PASSED
            }
    return {
        name: "failed at the launch base" if name in base else "no result at the launch base"
        for name, outcome in sorted(fixed.items())
        if outcome == rules.PASSED and base.get(name) != rules.PASSED
    }
