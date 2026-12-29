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
STEERING = (("tool", "pytest"), ("tool", "coverage"), ("project", "entry-points"))
SETTINGS = "pyproject.toml"
#: Text for agents and people. In a fixture folder it is data of a test.
GUIDANCE = frozenset({"AGENTS.md", "CLAUDE.md", "README.md"})
TEST_NAME = re.compile(r"^\s*(?:async\s+)?def (test_\w+)", re.MULTILINE)


class Change(NamedTuple):
    """One path that the pull request changes. ``mode`` and ``blob`` are the new ones."""

    status: str
    path: str
    mode: str
    blob: str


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
    rows = []
    for facts, path in zip(parts[::2], parts[1::2], strict=False):
        _, mode, _, blob, status = facts.split()
        rows.append(Change(status[0], path, mode, blob))
    return rows


def digest(repo: Path, pair: Pair, change: Change) -> str:
    """Name an edit by its own lines, so that a ruling lasts until the edit changes.

    A new base moves the lines but does not change them.

    Returns:
        The digest that a dispute quotes.
    """
    # Each flag stops a git setting of one machine from changing the lines.
    flags = ["-U0", "--no-color", "--no-renames", "--no-ext-diff", "--no-textconv"]
    flags += ["--diff-algorithm=myers", "--no-indent-heuristic", "--inter-hunk-context=0"]
    paths = (pair.base, pair.merge, "--", change.path)
    text = git(repo, "--literal-pathspecs", "diff", *flags, *paths)
    hunks = re.split(r"^@@.*$", text, flags=re.MULTILINE)[1:]
    # A byte that is not text reads as the same character as any other such byte.
    edit = change.blob if not hunks or "\ufffd" in text else "".join(hunks)
    return hashlib.sha256(f"{change.path}\0{change.mode}\0{edit}".encode()).hexdigest()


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
        name = current.name
        if current.suffix == ".py":
            name = current.parent.name if name == "__init__.py" else current.stem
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
    if path.endswith((".ts", ".js", ".mjs")):
        plan.reasons[path].append("this grader does not run its tests")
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
        plan.reasons[path].append("no test file names it")
    else:
        for user in users:
            plan.run[user].add(path)


def plan_added(path: str, base: Collection[str], plan: Plan) -> None:
    """Keep out a new file that steers the restored tests or stands in their place."""
    folder = "" if "/" not in path else f"{path.rpartition('/')[0]}/"
    if steers(path) and any(is_test(name) and name.startswith(folder) for name in base):
        plan.left_out.append(path)
        plan.reasons[path].append("it is new and steers existing tests")
    elif displaces(path, plan.restore):
        plan.left_out.append(path)
    elif path.endswith(".py") and "/" not in path:
        # The run starts in the root, so this name can stand in for pytest itself.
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
    base = git(repo, "ls-tree", "-r", "-z", "--name-only", pair.base).rstrip("\0").split("\0")
    for change in edits:
        if change.status == "A":
            plan_added(change.path, base, plan)
    for path in plan.restore:
        plan_restored(repo, pair, path, plan)
    return plan
