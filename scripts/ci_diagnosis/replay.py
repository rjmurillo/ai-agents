"""Find the commit that cleared a test failure by replaying the failed tests (issue #8336).

A green run on a later commit does not prove that the commit fixed anything: a flake
clears by luck when an unrelated change lands. So the failed tests run again at the
failed commit and along the branch, and only a commit with a failing parent counts.
"""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import TYPE_CHECKING, Any

from scripts.ci_diagnosis import grade
from scripts.oneshot_cases.grade import run_tests
from scripts.oneshot_cases.rules import PASSED
from scripts.oneshot_cases.sandbox import borrow_history, export_tree, git

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

#: More failed tests than this seldom share one cause.
MAX_TESTS = 6
#: A larger fix does more than one thing, so its files do not locate the fault.
MAX_FIX_FILES = 8

FAILS, PASSES, MIXED = "fails", "passes", "mixed"


def summarize(outcomes: dict[str, str], tests: Sequence[str]) -> str:
    """Say whether all, none, or some of the tests failed. A test with no result is mixed."""
    if len(outcomes) < len(tests):
        return MIXED
    states = {text == PASSED for text in outcomes.values()}
    if len(states) != 1:
        return MIXED
    return PASSES if states.pop() else FAILS


def merged(repo: Path, base: str, head: str) -> str:
    """Return a commit with the tree a pull request run checked out.

    The runner tests the branch merged into ``main``, not the branch alone. That merge
    commit is not kept, so it is built again from its two parents.

    Raises:
        SandboxError: The two commits conflict, or git does not have one of them.
    """
    tree = git(repo, "merge-tree", "--write-tree", base, head).split()[0]
    identity = ("-c", "user.name=ci-diagnosis", "-c", "user.email=ci-diagnosis@localhost")
    made = git(repo, *identity, "commit-tree", tree, "-p", base, "-p", head, "-m", "tested merge")
    return made.strip()


def replay(repo: Path, venv: Path, commit: str, tests: Sequence[str], scratch: Path) -> str:
    """Run the tests at a commit in the sandbox, with no network and no real history."""
    with tempfile.TemporaryDirectory(dir=scratch, ignore_cleanup_errors=True) as name:
        tree = Path(name) / "tree"
        export_tree(repo, commit, tree)
        objects = borrow_history(repo, commit, tree)
        return summarize(run_tests(venv, tree, Path(name) / "out", tests, objects), tests)


def clearing_commit(chain: Sequence[str], state: Callable[[str], str]) -> str | None:
    """Search the chain for the commit that cleared the failure.

    Args:
        chain: The failed commit, then each later commit up to a green one.
        state: Runs the failed tests at a commit.

    Returns:
        The first commit where all tests pass and whose parent fails all of them, or
        None when the failed commit does not fail, the last one does not pass, or some
        commit between them gives a mixed result.
    """
    if len(chain) < 2 or state(chain[0]) != FAILS or state(chain[-1]) != PASSES:
        return None
    low, high = 0, len(chain) - 1
    while high - low > 1:
        middle = (low + high) // 2
        found = state(chain[middle])
        if found == MIXED:
            return None
        low, high = (middle, high) if found == FAILS else (low, middle)
    return chain[high]


def first_parents(repo: Path, old: str, new: str) -> list[str]:
    """Return the first-parent chain from ``old`` to ``new``, or nothing without one."""
    listed = git(repo, "rev-list", "--first-parent", "--parents", f"{old}..{new}").splitlines()
    chain = [line.split() for line in reversed(listed)]
    if not chain or chain[0][1:2] != [old]:
        return []
    return [old, *(commit[0] for commit in chain)]


def fix_files(repo: Path, commit: str) -> list[str]:
    """Return the files of a fix, or nothing for a merge or a large commit."""
    if len(git(repo, "rev-list", "--parents", "-1", commit).split()) != 2:
        return []
    listed = git(repo, "diff-tree", "-r", "--no-commit-id", "--name-only", "--no-renames", commit)
    files = listed.splitlines()
    return files if len(files) <= MAX_FIX_FILES else []


def settle_defect(
    repo: Path, chain: Sequence[str], state: Callable[[str], str], tests: Sequence[str]
) -> dict[str, Any] | str:
    """Return the class, the targets, and the proof of a defect, or why there is none."""
    commit = clearing_commit(chain, state)
    if commit is None:
        return "no-clearing-commit"
    files = fix_files(repo, commit)
    if not files:
        return "fix-is-a-merge-or-large"
    return {
        "class": grade.DEFECT,
        "targets": files,
        "proof": {"kind": "fix-commit", "commit": commit, "tests": list(tests)},
    }
