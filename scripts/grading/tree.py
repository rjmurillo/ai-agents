"""The commits and the clone that a grade runs on (issue #8614)."""

from __future__ import annotations

import os
import shutil
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from scripts.recheck.steps import step_environment
from scripts.recheck.tools import Done, OutsideError, RecheckError, call, git, run_process, tail

if TYPE_CHECKING:
    from collections.abc import Generator, Sequence

SETUP_SECONDS = 600
#: Names that give head code a login, or a way to steer the next step of the job.
WITHHELD = ("GH_", "GITHUB_", "ACTIONS_", "VIRTUAL_ENV", "PYTEST_", "UV_PROJECT")
#: Some tests run only in CI.
KEPT = ("CI",)
AUTHOR = ("-c", "user.name=grader", "-c", "user.email=grader@example.invalid")
NODE_PACKAGES = (".", "scripts/ci/anti_slop_ts")


class Pair(NamedTuple):
    """The merge that a grade is for: ``merge`` is ``head`` merged into ``base``."""

    base: str
    head: str
    merge: str


def commit_id(repo: Path, name: str) -> str:
    """
    Returns:
        The full id of a commit.
    """
    return git(repo, "rev-parse", "--verify", "--end-of-options", f"{name}^{{commit}}").strip()


def merge_of(repo: Path, base: str, head: str) -> Pair:
    """Merge the head into the base, so that a head behind the base does not undo the base.

    Returns:
        The commits. No branch and no checkout changes.

    Raises:
        RecheckError: The head conflicts with the base.
        OutsideError: git did not answer.
    """
    base, head = commit_id(repo, base), commit_id(repo, head)
    command = ["git", "-C", str(repo), "merge-tree", "--write-tree", "--name-only", base, head]
    done = run_process(command, env=clean_env())
    if done.code == 1:
        message = f"the head conflicts with the base, so merge the base first: {tail(done.stdout)}"
        raise RecheckError(message)
    if done.code:
        message = f"git merge-tree failed: {tail(done.stderr)}"
        raise OutsideError(message)
    tree = done.stdout.split()[0]
    parents = ("-p", base, "-p", head)
    return Pair(base, head, git(repo, *AUTHOR, "commit-tree", tree, *parents, "-m", "m").strip())


def merge_from_ci(repo: Path, merge: str) -> Pair:
    """GitHub made this merge commit. Its first parent is the base that the checks run on.

    Returns:
        The commits, fetched when they are not here. A checkout of one commit, which is the
        default of a CI job, gets its history too: without it, git shows no parents.

    Raises:
        RecheckError: The commit is not a merge of two commits.
    """
    shallow = git(repo, "rev-parse", "--is-shallow-repository").strip() == "true"
    history = ["--unshallow"] if shallow else []
    git(repo, "fetch", "--no-tags", *history, "origin", merge)
    ids = git(repo, "rev-list", "--parents", "-n", "1", merge).split()
    if len(ids) != len(Pair._fields):
        message = f"{merge} is not the merge commit of a pull request"
        raise RecheckError(message)
    return Pair(base=ids[1], head=ids[2], merge=ids[0])


def clean_env() -> dict[str, str]:
    """For git, which runs no code of the pull request.

    Returns:
        This environment without the variables of a GitHub job and its login.
    """
    return {name: value for name, value in os.environ.items() if not name.startswith(WITHHELD)}


def bare_env(scratch: Path) -> dict[str, str]:
    """For an install or a test run, because both can run code that the pull request names: uv
    and npm read settings from the tree, and a package can add code to each start of Python.

    This is not a sandbox. Code of the same user can still read a file by its full path, and the
    login of the process that starts it. So the login of a CI job that grades must only read
    public data.

    Returns:
        An environment with a new home folder, and with no variable that can hold a login.
    """
    home, temporary = scratch / "home", scratch / "tmp"
    for folder in (home, temporary):
        folder.mkdir(exist_ok=True)
    kept = {name: os.environ[name] for name in KEPT if name in os.environ}
    # Without these two, uv downloads every package again for each install.
    kept["UV_CACHE_DIR"] = call("uv", "cache", "dir").strip()
    kept["UV_PYTHON_INSTALL_DIR"] = call("uv", "python", "dir").strip()
    return step_environment(home) | kept | {"TMPDIR": str(temporary)}


def work_root(repo: Path) -> Path:
    """
    Returns:
        A folder outside the repository and outside the system's temporary folder: some
        tests of this repository act on where they run.
    """
    given = os.environ.get("RUNNER_TEMP")
    main = Path(git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir").strip())
    return Path(given) if given else Path.home() / "worktrees" / main.parent.name


@contextmanager
def own_clone(repo: Path, pair: Pair) -> Generator[Path]:
    """Yield a checkout of the merge that shares only the objects of the repository.

    The code under test can change the git settings and hooks of the tree it runs in. So the
    tree has its own, and nothing it does there reaches the repository of the caller. The
    parent folder is free for other files.

    Yields:
        The folder of the checkout.
    """
    root = work_root(repo)
    root.mkdir(parents=True, exist_ok=True)
    scratch = Path(tempfile.mkdtemp(prefix="grading-", dir=root))
    tree = scratch / "tree"
    try:
        objects = git(repo, "rev-parse", "--path-format=absolute", "--git-path", "objects")
        call("git", "init", "--quiet", str(tree))
        (tree / ".git/objects/info/alternates").write_text(objects, encoding="utf-8")
        # Some tests compare with the main branch.
        git(tree, "update-ref", "refs/remotes/origin/main", pair.base)
        check_out(tree, pair.merge)
        yield tree
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def set_up(tree: Path) -> Path:
    """Install what the lock files of the checked-out commit name, the way CI does it.

    The project itself is not installed, a package without a built wheel stops the install, and
    npm runs no scripts.

    Returns:
        The Python of the new environment.

    Raises:
        OutsideError: An install failed, so nothing can be graded.
    """
    commands = [["uv", "sync", "--frozen", "--no-install-project", "--no-build"]]
    commands[0] += ["--extra", "dev", "--quiet"]
    if shutil.which("npm"):
        commands += [
            ["npm", "ci", "--ignore-scripts", "--silent", "--prefix", folder]
            for folder in NODE_PACKAGES
            if (tree / folder / "package-lock.json").is_file()
        ]
    env = bare_env(tree.parent)
    for command in commands:
        try:
            done = run_process(command, env=env, cwd=tree, timeout=SETUP_SECONDS)
        except OSError as exc:
            done = Done(1, "", str(exc))
        if done.code:
            message = f"{' '.join(command[:3])} failed: {tail(done.stderr)}"
            raise OutsideError(message)
    windows = tree / ".venv/Scripts/python.exe"
    return windows if windows.is_file() else tree / ".venv/bin/python"


def check_out(tree: Path, commit: str) -> None:
    """Put the tree at a commit. The installed packages stay."""
    git(tree, "checkout", "--quiet", "--force", "--detach", commit)
    git(tree, "clean", "-ffdq")


def graded_commit(tree: Path, pair: Pair, restore: Sequence[str], left_out: Sequence[str]) -> str:
    """Build the merge with the grading files of the base, as one commit on the base.

    Returns:
        The commit, so that a test which asks git for the state gets a clean one.
    """
    check_out(tree, pair.merge)
    # First, because a new folder can stand where a restored file belongs.
    if left_out:
        git(tree, "--literal-pathspecs", "rm", "--quiet", "--force", "--", *left_out)
    if restore:
        git(tree, "--literal-pathspecs", "checkout", pair.base, "--", *restore)
    files = git(tree, "write-tree").strip()
    return git(tree, *AUTHOR, "commit-tree", files, "-p", pair.base, "-m", "graded").strip()
