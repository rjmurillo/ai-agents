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

from scripts.grading.tree import clean_env
from scripts.oneshot_cases.grade import HARNESS_FILES
from scripts.recheck.tools import OutsideError, git, run_process, tail

if TYPE_CHECKING:
    from collections.abc import Collection
    from pathlib import Path

    from scripts.grading.tree import Pair
    from scripts.recheck.rows import Json

#: A run does not grade a file that more test files than this read.
MAX_READERS = 40
TEST_FOLDERS = ("tests/*", "packages/*/tests/*")
#: The tests that the settings of the root are for.
ROOT_TESTS = "tests/"
#: Folders that hold the parts of one eval, at any depth.
COLLECTIONS = frozenset({"cases", "corpus", "fixtures", "graders", "scenarios"})
#: No test run shows whether a change to one of these is right.
FROZEN = (
    *(f"evals/*/{name}/*" for name in sorted(COLLECTIONS)),
    "evals/*baseline*.json",
    ".project-toolkit/factory/cradle/fixtures/*",
    ".project-toolkit/factory/cradle/scenarios/*",
)
#: Guides for a reader, logs of the runs, and code that has tests of its own. All else that
#: exists under ``evals/`` is frozen, so a new kind of input needs no entry here.
NOT_FROZEN = (
    "*.py",
    "*/README.md",
    "*/REPORT.md",
    "*/report.md",
    "evals/*ledger.jsonl",
)
#: Where evals write. A new file there is a new result. An old one can be the input of a test.
RESULTS = (
    "evals/_archive/*",
    "evals/reports/*",
    "evals/*/reports/*",
    "evals/*/results/*",
    "evals/*/runs/*",
)
#: The parts of a pyproject.toml that steer pytest.
STEERING = ("pytest", "coverage")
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


def is_in(path: str, patterns: Collection[str]) -> bool:
    """
    Returns:
        Whether one of the patterns fits the path.
    """
    return any(fnmatchcase(path, pattern) for pattern in patterns)


def is_frozen(path: str) -> bool:
    """
    Returns:
        Whether a change to the file can change how an eval grades an agent.
    """
    an_input = path.startswith("evals/") and not is_in(path, NOT_FROZEN)
    return an_input or is_in(path, FROZEN)


def in_tests(path: str) -> bool:
    """
    Returns:
        Whether a path is in a folder of tests, and is more than guidance for a reader.
    """
    parts = PurePosixPath(path).parts
    if parts[-1] in GUIDANCE and "fixtures" not in parts:
        return False
    return is_in(path, TEST_FOLDERS)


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
    in_package = PurePosixPath(path).full_match("packages/*/*")
    settings = path == name or in_tests(path) or in_package
    return name == "conftest.py" or (name in HARNESS_FILES and settings)


def steering_changed(repo: Path, pair: Pair, path: str) -> bool:
    """
    Returns:
        Whether project settings steer pytest in a new way. A text that does not parse does.
    """

    def tables(commit: str) -> list[Json]:
        tools = tomllib.loads(show(repo, commit, path)).get("tool") or {}
        return [tools.get(name) for name in STEERING]

    try:
        return tables(pair.base) != tables(pair.merge)
    except (tomllib.TOMLDecodeError, AttributeError):
        return True


def matches(repo: Path, commit: str, pattern: str) -> list[str]:
    """
    Returns:
        The Python files in the tests that have a line with the pattern.

    Raises:
        OutsideError: git did not answer.
    """
    command = ["git", "-C", str(repo), "grep", "-l", "-z", "-E", "-e", pattern, commit, "--"]
    done = run_process([*command, f":(glob){ROOT_TESTS}**/*.py"], env=clean_env())
    if done.code > 1:
        message = f"git grep failed: {tail(done.stderr)}"
        raise OutsideError(message)
    return [item.partition(":")[2] for item in done.stdout.split("\0") if item]


def module_name(path: str) -> str:
    """
    Returns:
        The name by which an import finds a Python file. A package has the name of its folder.
    """
    file = PurePosixPath(path)
    return file.parent.name if file.name == "__init__.py" else file.stem


def readers(repo: Path, commit: str, path: str) -> set[str]:
    """Find the test files that use a file, also through other helpers.

    Returns:
        Test files and files that steer pytest.
    """
    found: set[str] = set()
    seen, waiting = {path}, [path]
    while waiting:
        current = waiting.pop()
        word = rf"\b{re.escape(module_name(current))}\b"
        # The name of a test file stands in lists and comments. Only an import uses its code.
        # In an import of many lines, the name stands in a line of names.
        listed = rf"^\s+([A-Za-z0-9_ ]+,)* *{word}( as \w+)?\s*([,#)].*)?$"
        pattern = rf"(from|import) .*{word}|{listed}" if is_test(current) else word
        for hit in matches(repo, commit, pattern):
            if hit in seen:
                continue
            seen.add(hit)
            if is_test(hit) or steers(hit):
                found.add(hit)
            else:
                waiting.append(hit)
    return found


def why_no_run(path: str) -> str:
    """
    Returns:
        Why no run can show whether the edit of a restored file matters, or nothing.
    """
    if steers(path):
        return "it steers pytest"
    if not in_tests(path):
        return "it is a frozen asset that grades an agent"
    if not path.endswith(".py"):
        # A test can find it by its folder, so a search for its name proves nothing.
        return "it is not Python, so no run shows which tests it feeds"
    if not path.startswith(ROOT_TESTS):
        return "its package has its own pytest settings, so no run grades it"
    return ""


def plan_restored(repo: Path, pair: Pair, path: str, plan: Plan) -> None:
    """Add the tests that show whether the edit of one restored file matters."""
    if reason := why_no_run(path):
        plan.reasons[path].append(reason)
        return
    if is_test(path):
        plan.run[path].add(path)
        now = set(TEST_NAME.findall(show(repo, pair.merge, path)))
        names = dict.fromkeys(TEST_NAME.findall(show(repo, pair.base, path)))
        if gone := [name for name in names if name not in now]:
            plan.dropped[path] = gone
    users = readers(repo, pair.base, path)
    reason = ""
    if any(map(steers, users)):
        reason = "a file that steers pytest uses it"
    elif len(users) > MAX_READERS:
        reason = f"{len(users)} test files use it"
    elif not users and not is_test(path):
        reason = "no test file uses its name"
    if reason:
        plan.reasons[path].append(reason)
        return
    for user in users:
        plan.run[user] |= {path}


def collection(path: str) -> str:
    """
    Returns:
        The folder that holds the parts of the eval of a file, or else its own folder.
    """
    parts = PurePosixPath(path).parts[:-1]
    ends = [end for end, name in enumerate(parts, 1) if name in COLLECTIONS]
    return "".join(f"{part}/" for part in parts[: min(ends, default=len(parts))])


def plan_added(path: str, base: Collection[str], tops: Collection[str], plan: Plan) -> None:
    """Keep out a new file that the base tests cannot need, whatever Python would do with it.

    A new entry in the root can stand in for pytest, and one in a test folder for a helper. The
    code can need the new root entry, so the run without it does not show what the merge does. A
    new frozen asset in the folder of old ones changes an eval that exists. So does a whole new
    case in a shared folder such as ``cases/``, because a run reads all of that folder. A new
    result does not, and neither does a new skill or agent case in a folder of its own.
    """
    folder = path[: path.rfind("/") + 1]
    evals = collection(path)
    adds = is_in(path, RESULTS) and not is_in(path, FROZEN)
    joins = is_frozen(path) and not adds and any(name.startswith(evals) for name in base)
    steering = steers(path) and any(is_test(name) and name.startswith(folder) for name in base)
    if steering:
        plan.reasons[path].append("it is new and steers existing tests")
    if joins:
        plan.reasons[path].append("it is new and changes an eval that exists")
    in_root = path.partition("/")[0] not in tops
    if in_root:
        plan.reasons[path].append("it is new in the root, so the run is without it")
    if steering or joins or in_root or is_in(path, TEST_FOLDERS):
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
        frozen = is_frozen(path)
        steering = steers(path)
        if steering and path.endswith(SETTINGS):
            steering = steering_changed(repo, pair, path)
        if in_tests(path) or frozen or steering:
            plan.restore.append(path)
    names = git(repo, "ls-tree", "-r", "-z", "--name-only", pair.base)
    base = names.rstrip("\0").split("\0")
    tops = {name.partition("/")[0] for name in base}
    for change in edits:
        if change.status == "A":
            plan_added(change.path, base, tops, plan)
    for path in plan.restore:
        plan_restored(repo, pair, path, plan)
    return plan
