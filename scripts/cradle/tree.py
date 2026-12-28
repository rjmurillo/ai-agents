"""What the host does with a worker's files: make them, and read them back.

The worker owned its workspace, so nothing in there is trusted. No git command
runs in it, and no symlink of it is followed.
"""

from __future__ import annotations

import base64
import os
import shutil
import stat
import tempfile
import time
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, NamedTuple

from scripts.cradle.sandbox import CradleError, host_environment
from scripts.oneshot_cases.sandbox import (
    SKIPPED_FOLDERS,
    borrow_history,
    fresh_history,
    git,
    run_process,
)

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from scripts.cradle.record import Record
    from scripts.cradle.scenario import Scenario

GIT_TIMEOUT_SECONDS = 180.0
#: Output ends in files, so a killed run keeps what it wrote and bytes stay bytes. Each
#: ``cat`` holds the shell's own stderr, so the caller waits until both files are whole.
TO_FILES = """\
folder=$1; shift
mkfifo "$folder/out" "$folder/err"
cat <"$folder/out" >"$folder/stdout" &
cat <"$folder/err" >"$folder/stderr" &
exec "$@" <"$folder/brief" >"$folder/out" 2>"$folder/err"
"""
NO_EXTRA: Mapping[str, str] = MappingProxyType({})


class Finished(NamedTuple):
    """How the process ended. No exit code means that the time ran out."""

    code: int | None
    stream: bytes
    stderr: str
    wall_seconds: float


def launch(
    argv: Sequence[str],
    brief: str,
    folder: Path,
    timeout: float,
    extra: Mapping[str, str] = NO_EXTRA,
) -> Finished:
    """Run a host command with its input and its output in files of ``folder``.

    The command writes to pipes. With the files themselves, a worker could open
    its own output again and change what it said before.

    Returns:
        How the command ended.

    Raises:
        CradleError: The command could not start.
    """
    (folder / "brief").write_text(brief, encoding="utf-8")
    command = ["/bin/sh", "-c", TO_FILES, "sh", str(folder), *argv]
    started = time.monotonic()
    code, _, _, detail = run_process(
        command, folder, host_environment() | dict(extra), timeout=timeout
    )
    wall = round(time.monotonic() - started, 1)
    if code is None and not detail.startswith("timed out"):
        raise CradleError(detail)
    stderr = (folder / "stderr").read_text("utf-8", "replace")
    return Finished(code, (folder / "stdout").read_bytes(), stderr, wall)


def export_files(repo: Path, sha: str, tree: Path) -> None:
    """Write every file of a commit, with no git metadata.

    ``git archive`` would leave out ``.gitignore``, which this repository marks
    ``export-ignore``, and a worker copy would then commit its caches.
    """
    tree.mkdir(parents=True)
    index = {"GIT_INDEX_FILE": str(tree.with_name(f"{tree.name}.index"))}
    own_git(repo, "read-tree", sha, extra=index)
    own_git(repo, "checkout-index", "--all", f"--prefix={tree}/", extra=index)


def prepare(repo: Path, scenario: Scenario, workspace: Path) -> None:
    """Write the launch base with a one-commit history that holds no later fix.

    Raises:
        CradleError: The new tree is not the tree of the launch base.
    """
    export_files(repo, scenario.base_sha, workspace)
    fresh_history(workspace)
    want = own_git(repo, "rev-parse", f"{scenario.base_sha}^{{tree}}")
    if own_git(workspace, "rev-parse", "HEAD^{tree}") != want:
        message = f"the exported tree is not the tree of {scenario.base_sha}"
        raise CradleError(message)
    git(workspace, "branch", "-M", "main")
    git(workspace, "update-ref", "refs/remotes/origin/main", "HEAD")
    git(workspace, "config", "user.name", "factory-worker")
    git(workspace, "config", "user.email", "factory-worker@example.invalid")
    git(workspace, "remote", "add", "origin", f"https://github.com/{scenario.repo}.git")


def own_git(tree: Path, *args: str, extra: Mapping[str, str] = NO_EXTRA) -> bytes:
    """Run git with no user or system config, since the worker chose the attributes.

    Returns:
        The stdout, byte for byte.

    Raises:
        CradleError: The command failed.
    """
    env = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", **extra}
    with tempfile.TemporaryDirectory(prefix="cradle-git-") as folder:
        done = launch(["git", "-C", str(tree), *args], "", Path(folder), GIT_TIMEOUT_SECONDS, env)
    if done.code != 0:
        message = f"git {args[0]} exited {done.code}: {done.stderr[-300:]}"
        raise CradleError(message)
    return done.stream


def unlock(tree: Path) -> None:
    """Make every file readable. A worker can take that right away, and hide its work."""
    left = [tree]
    while left:
        folder = left.pop()
        folder.chmod(0o700)
        for path in folder.iterdir():
            mode = path.lstat().st_mode
            if stat.S_ISDIR(mode):
                left.append(path)
            elif stat.S_ISREG(mode) and not mode & stat.S_IRUSR:
                path.chmod(stat.S_IMODE(mode) | 0o600)


def entries(root: Path) -> dict[str, Path]:
    """Find what git would store. No symlink is followed, and no ``.git`` is read.

    Returns:
        Every regular file and every symlink under ``root``.
    """
    found: dict[str, Path] = {}
    left = [root]
    while left:
        for path in left.pop().iterdir():
            mode = path.lstat().st_mode
            if path.name in SKIPPED_FOLDERS:
                continue
            if stat.S_ISDIR(mode):
                left.append(path)
            elif stat.S_ISREG(mode) or stat.S_ISLNK(mode):
                found[path.relative_to(root).as_posix()] = path
    return found


def put_entry(held: Path, tree: Path, path: str) -> None:
    """Copy a file or a symlink to a place in ``tree``, through no symlink of the tree.

    What is in the way goes: a worker can turn a folder into a file, or a symlink
    into a folder.
    """
    spot = tree
    *folders, name = Path(path).parts
    for folder in folders:
        spot /= folder
        if spot.is_symlink() or not spot.is_dir():
            spot.unlink(missing_ok=True)
            spot.mkdir()
    spot /= name
    if spot.is_dir() and not spot.is_symlink():
        shutil.rmtree(spot)
    spot.unlink(missing_ok=True)
    if held.is_symlink():
        spot.symlink_to(held.readlink())
    else:
        shutil.copy(held, spot)


def collect_result(repo: Path, base_sha: str, workspace: Path, scratch: Path) -> Record:
    """Compare the workspace with the launch base in a repository of the host's own.

    The worker owned the workspace, its ``.git`` included, so no git command runs
    there: a planted config would run on the host. Files that the ignore rules
    cover are left out.

    Returns:
        The ``result`` part of a record.
    """
    tree = scratch / "result"
    tree.mkdir()
    borrow_history(repo, base_sha, tree)
    unlock(workspace)
    for path, held in entries(workspace).items():
        put_entry(held, tree, path)
    own_git(tree, "add", "-A")
    changes = ("diff", "--cached", "--no-renames", "--no-ext-diff", "--no-textconv")
    raw = own_git(tree, *changes, "--binary", "HEAD")
    names = own_git(tree, *changes, "--name-only", "-z", "HEAD")
    try:
        diff, encoding = raw.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        diff, encoding = base64.b64encode(raw).decode("ascii"), "base64"
    return {
        "tree_sha": own_git(tree, "write-tree").decode("ascii").strip(),
        "diff": diff,
        "diff_encoding": encoding,
        "changed_paths": [name for name in names.decode("utf-8", "replace").split("\0") if name],
    }
