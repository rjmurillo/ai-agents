"""Name the exact content of a git working tree, for the debug record.

A snapshot holds each file that differs from one fixed base commit, tracked or
new, with its mode and blob id. A commit of the same content keeps the snapshot
and any edit changes it. A temporary index and object folder hold the work: the
repository's own index, objects, and hooks stay untouched.
"""

from __future__ import annotations

import json
import os
import shutil
from operator import itemgetter
from pathlib import Path
from tempfile import TemporaryDirectory

from debug_process import RefusedError, run_tool

GIT_SECONDS = 60.0
MODE_AND_BLOB = itemgetter(1, 3)

# Path to "mode blob". A deleted file has the null mode and blob.
Snapshot = dict[str, str]


def _git(root: Path, *args: str, env: dict[str, str] | None = None) -> bytes:
    # A repository that refuses mixed line ends must not refuse a snapshot that nobody keeps.
    settings = ("-c", f"core.hooksPath={os.devnull}", "-c", "core.safecrlf=false")
    command = ["git", *settings, *args]
    done = run_tool(command, GIT_SECONDS, root, env)
    if done.code == 0:
        return done.out
    reason = done.err.decode("utf-8", errors="replace").strip()
    if done.code is None:
        reason = f"no answer in {GIT_SECONDS:.0f} seconds"
    message = f"git {args[0]} failed, so the code cannot be compared: {reason}"
    raise RefusedError(message)


def _ask(root: Path, *args: str) -> str:
    # An empty answer means no: git is absent, or it refused.
    try:
        return os.fsdecode(_git(root, *args)).rstrip("\n")
    except (RefusedError, OSError):
        return ""


def repo_root(folder: Path) -> Path | None:
    """Find the repository that holds a folder.

    Returns:
        Its top folder, or None outside git.
    """
    top = _ask(folder, "rev-parse", "--show-toplevel")
    return Path(top) if top else None


def refusal(folder: Path) -> str:
    """Say why git finds no repository.

    Returns:
        Git's own reason, such as a folder that another user owns.
    """
    try:
        _git(folder, "rev-parse", "--show-toplevel")
    except (RefusedError, OSError) as error:
        return str(error).removeprefix("debug_record: ")
    return ""


def has_commit(root: Path, sha: str) -> bool:
    """Look a commit up.

    Returns:
        Whether git knows it.
    """
    return bool(_ask(root, "rev-parse", "--verify", "--quiet", f"{sha}^{{commit}}"))


def base_commit(root: Path) -> str:
    """Pick the commit that later snapshots compare with.

    Returns:
        HEAD, or the empty tree when there is no commit yet.
    """
    head = _ask(root, "rev-parse", "--verify", "--quiet", "HEAD^{commit}")
    return head or os.fsdecode(_git(root, "hash-object", "-t", "tree", "--stdin")).strip()


def _git_path(root: Path, name: str) -> Path:
    return root / os.fsdecode(_git(root, "rev-parse", "--git-path", name)).rstrip("\n")


def _differences(root: Path, base: str) -> bytes:
    index, objects = _git_path(root, "index"), _git_path(root, "objects")
    with TemporaryDirectory(ignore_cleanup_errors=True) as scratch:
        own_index, own_objects = Path(scratch, "index"), Path(scratch, "objects")
        own_objects.mkdir()
        # Git splits this list at each colon, except inside quotes.
        known = [
            json.dumps(str(objects), ensure_ascii=False),
            os.environ.get("GIT_ALTERNATE_OBJECT_DIRECTORIES", ""),
        ]
        env = {
            **os.environ,
            "GIT_INDEX_FILE": str(own_index),
            "GIT_OBJECT_DIRECTORY": str(own_objects),
            "GIT_ALTERNATE_OBJECT_DIRECTORIES": os.pathsep.join(filter(None, known)),
        }
        # The copied index keeps git's stat cache, so git hashes only what changed. Its own
        # time must survive: git re-reads a file that is as new as the index.
        if index.exists():
            shutil.copy2(index, own_index)
        # Without --sparse, git refuses a new file outside a sparse checkout.
        _git(root, "add", "--all", "--sparse", "--", ".", env=env)
        command = ("diff-index", "--cached", "--raw", "--no-renames", "-z", base, "--")
        return _git(root, *command, env=env)


def snapshot(root: Path, base: str) -> Snapshot:
    """Read the repository as it is now.

    Returns:
        Every tracked or new file that differs from the base commit.
    """
    fields = _differences(root, base).split(b"\0")
    files = {}
    # Each entry is ":old-mode new-mode old-blob new-blob status", then the path.
    for meta, name in zip(fields[::2], fields[1::2], strict=False):
        path = os.fsdecode(name)
        # Bytecode changes on every run, so it would make each tree look new.
        if "__pycache__" not in path.split("/"):
            files[path] = " ".join(MODE_AND_BLOB(meta.decode("ascii").split(" ")))
    return files


def changed(old: Snapshot, new: Snapshot) -> set[str]:
    """Compare two snapshots of one base.

    Returns:
        The paths that differ.
    """
    return {name for name in old.keys() | new.keys() if old.get(name) != new.get(name)}
