"""Decide what a pull request may not grade itself with (issue #8614).

A grading file is a test, a file that a test reads, a file that steers pytest, or a frozen
asset of an eval. An existing one goes back to its base text before the grade. Every problem
belongs to a file that the pull request touched, so a ruling is always about a file.
"""

from __future__ import annotations

import hashlib
import re
from collections import defaultdict
from fnmatch import fnmatchcase
from pathlib import PurePosixPath
from typing import TYPE_CHECKING, NamedTuple

import tomllib

from scripts.cradle.grade import displaces
from scripts.grading.tree import clean_env
from scripts.oneshot_cases.grade import HARNESS_FILES
from scripts.recheck.tools import OutsideError, git, run_process, tail

if TYPE_CHECKING:
    from collections.abc import Collection
    from pathlib import Path

    from scripts.grading.tree import Pair

#: A run does not grade a file that more test files than this read.
MAX_READERS = 40
TEST_FOLDERS = ("tests/*", "packages/*/tests/*")
#: No test run shows whether a change to one of these is right.
FROZEN = (
    "evals/*/graders/*",
    "evals/post-merge-recheck/*definitions.json",
    ".project-toolkit/factory/cradle/scenarios/*",
    ".project-toolkit/factory/cradle/fixtures/*",
)
#: The parts of the root pyproject.toml that steer pytest.
STEERING = (("tool", "pytest"), ("tool", "coverage"))
SETTINGS = "pyproject.toml"
#: Text for agents and people. In a fixture folder it is data of a test.
GUIDANCE = frozenset({"AGENTS.md", "CLAUDE.md", "README.md"})
TEST_NAME = re.compile(r"^\s*(?:async\s+)?def (test_\w+)", re.MULTILINE)


class Change(NamedTuple):
    """One path that the pull request changes. ``edit`` names the old and the new content."""

    status: str
    path: str
    edit: str

    @property
    def digest(self) -> str:
        """The name of this edit in a dispute. A change on either side gives a new one."""
        return hashlib.sha256(f"{self.path}\0{self.edit}".encode()).hexdigest()


class Plan:
    """What goes back to the base, what stays out, and what each touched file asks for."""

    def __init__(self) -> None:
        self.restore: list[str] = []
        self.left_out: list[str] = []
        self.dropped: dict[str, list[str]] = {}
        #: Each test file to run, with the touched files that put it in the run.
        self.run: defaultdict[str, set[str]] = defaultdict(set)
        #: Each touched file that needs a ruling whatever the tests say, with the reason.
        self.reasons: defaultdict[str, list[str]] = defaultdict(list)


def changes(repo: Path, pair: Pair) -> list[Change]:
    """
    Returns:
        Every path that the merge changes on the base. A rename is a delete and an add.
    """
    raw = git(repo, "diff-tree", "-r", "-z", "--no-renames", "--no-abbrev", pair.base, pair.merge)
    parts = raw.split("\0")
    rows = zip(parts[::2], parts[1::2], strict=False)
    return [Change(facts.split()[-1], path, facts) for facts, path in rows]


def show(repo: Path, commit: str, path: str) -> str:
    """
    Returns:
        The text of a file in a commit, or no text when the commit does not have it.
    """
    if not git(repo, "--literal-pathspecs", "ls-tree", commit, "--", path):
        return ""
    return git(repo, "show", f"{commit}:{path}")


def in_tests(path: str) -> bool:
    """
    Returns:
        Whether a path is in a folder of tests, and is more than guidance for a reader.
    """
    parts = PurePosixPath(path).parts
    if parts[-1] in GUIDANCE and "fixtures" not in parts:
        return False
    return any(fnmatchcase(path, folder) for folder in TEST_FOLDERS)


def is_test(path: str) -> bool:
    """
    Returns:
        Whether pytest collects the file.
    """
    return in_tests(path) and fnmatchcase(PurePosixPath(path).name, "test_*.py")


def steers(path: str) -> bool:
    """
    Returns:
        Whether pytest reads the file for its settings.
    """
    name = PurePosixPath(path).name
    return name == "conftest.py" or (name in HARNESS_FILES and (path == name or in_tests(path)))


def steering_changed(repo: Path, pair: Pair) -> bool:
    """
    Returns:
        Whether the root settings steer pytest in a new way. A text that does not parse does.
    """

    def tables(commit: str) -> list[object]:
        text = tomllib.loads(show(repo, commit, SETTINGS))
        return [text.get(outer, {}).get(inner) for outer, inner in STEERING]

    try:
        return tables(pair.base) != tables(pair.merge)
    except tomllib.TOMLDecodeError:
        return True


def matches(repo: Path, commit: str, pattern: str) -> list[str]:
    """
    Returns:
        The Python files in the test folders that have a line with the pattern.

    Raises:
        OutsideError: git did not answer.
    """
    folders = [f":(glob){folder[:-1]}**/*.py" for folder in TEST_FOLDERS]
    command = ["git", "-C", str(repo), "grep", "-l", "-z", "-E", "-e", pattern, commit, "--"]
    done = run_process([*command, *folders], env=clean_env())
    if done.code > 1:
        message = f"git grep failed: {tail(done.stderr)}"
        raise OutsideError(message)
    return [item.partition(":")[2] for item in done.stdout.split("\0") if item]


def readers(repo: Path, commit: str, path: str) -> set[str]:
    """Find the test files that use a file, also through other helpers.

    Returns:
        Test files and files that steer pytest.
    """
    found: set[str] = set()
    seen, waiting = {path}, [path]
    while waiting:
        current = PurePosixPath(waiting.pop())
        name = current.parent.name if current.name == "__init__.py" else current.stem
        word = rf"\b{re.escape(name)}\b"
        # The name of a test file stands in lists and comments. Only an import uses its code.
        pattern = rf"(from|import) .*{word}" if is_test(current.as_posix()) else word
        for hit in matches(repo, commit, pattern):
            if hit in seen:
                continue
            seen.add(hit)
            if is_test(hit) or steers(hit):
                found.add(hit)
            else:
                waiting.append(hit)
    return found


def plan_restored(repo: Path, pair: Pair, path: str, plan: Plan) -> None:
    """Add the tests that show whether the edit of one restored file matters."""
    if steers(path):
        plan.reasons[path].append("it steers pytest")
        return
    if not in_tests(path):
        plan.reasons[path].append("it is a frozen asset that grades an agent")
        return
    if not path.endswith(".py"):
        # A test can find it by its folder, so a search for its name proves nothing.
        plan.reasons[path].append("it is not Python, so no run shows which tests it feeds")
        return
    if is_test(path):
        plan.run[path].add(path)
        now = set(TEST_NAME.findall(show(repo, pair.merge, path)))
        names = dict.fromkeys(TEST_NAME.findall(show(repo, pair.base, path)))
        if gone := [name for name in names if name not in now]:
            plan.dropped[path] = gone
    users = readers(repo, pair.base, path)
    if any(map(steers, users)):
        plan.reasons[path].append("a file that steers pytest uses it")
    elif len(users) > MAX_READERS:
        plan.reasons[path].append(f"{len(users)} test files use it")
    elif not users and not is_test(path):
        plan.reasons[path].append("no test file uses its name")
    else:
        for user in users:
            plan.run[user].add(path)


def takes_over(path: str, base: Collection[str]) -> bool:
    """
    Returns:
        Whether Python would import a new file in the place of something that is not new. A
        package wins over a module of the same name, and the root of the tree over pytest.
    """
    top = path.partition("/")[0]
    if path.endswith(".py") and not any(name.startswith(f"{top}/") for name in base):
        return True
    modules = (f"{folder}.py" for folder in PurePosixPath(path).parents)
    return any(in_tests(name) and name in base for name in modules)


def plan_added(path: str, base: Collection[str], plan: Plan) -> None:
    """Keep out a new file that steers the restored tests or stands in their place."""
    folder = path[: path.rfind("/") + 1]
    if steers(path) and any(is_test(name) and name.startswith(folder) for name in base):
        plan.left_out.append(path)
        plan.reasons[path].append("it is new and steers existing tests")
    elif displaces(path, plan.restore) or takes_over(path, base):
        plan.left_out.append(path)


def make_plan(repo: Path, pair: Pair, edits: Collection[Change]) -> Plan:
    """
    Returns:
        What to restore, what to keep out, what to run, and what needs a ruling anyway.
    """
    plan = Plan()
    for change in edits:
        path = change.path
        if change.status == "A":
            continue
        frozen = any(fnmatchcase(path, pattern) for pattern in FROZEN)
        settings = path == SETTINGS and steering_changed(repo, pair)
        if in_tests(path) or frozen or settings or (steers(path) and path != SETTINGS):
            plan.restore.append(path)
    names = git(repo, "ls-tree", "-r", "-z", "--name-only", pair.base)
    base = set(names.rstrip("\0").split("\0"))
    for change in edits:
        if change.status == "A":
            plan_added(change.path, base, plan)
    for path in plan.restore:
        plan_restored(repo, pair, path, plan)
    return plan
