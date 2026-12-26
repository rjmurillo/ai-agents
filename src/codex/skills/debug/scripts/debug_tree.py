"""Name the exact content of a git working tree, for debug_record.py.

A snapshot holds each file that differs from one fixed base commit, tracked or
new, with its mode and blob id. A commit of the same content keeps the snapshot
and any edit changes it. A temporary index and object folder hold the work: the
repository's own index, objects, and hooks stay untouched.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

GIT_TIMEOUT = 60

# Path to "mode blob". A deleted file has the null mode and blob.
Snapshot = dict[str, str]


class GitError(Exception):
    """Git failed where an answer is needed, or did not answer in time."""


def _run(
    cwd: Path, *args: str, env: dict[str, str] | None = None
) -> subprocess.CompletedProcess[bytes]:
    try:
        return subprocess.run(
            ["git", "-c", f"core.hooksPath={os.devnull}", *args],
            cwd=cwd,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            check=False,
            timeout=GIT_TIMEOUT,
            env=env,
        )
    except subprocess.TimeoutExpired:
        raise GitError(f"git {args[0]} did not finish in {GIT_TIMEOUT} seconds") from None


def git(cwd: Path, *args: str) -> bytes | None:
    """Return git's stdout, or None when git is absent or refuses."""
    try:
        done = _run(cwd, *args)
    except OSError:
        return None
    return done.stdout if done.returncode == 0 else None


def _must(root: Path, *args: str, env: dict[str, str] | None = None) -> bytes:
    done = _run(root, *args, env=env)
    if done.returncode != 0:
        reason = done.stderr.decode("utf-8", errors="replace").strip()
        raise GitError(f"git {args[0]} failed, so the code cannot be compared: {reason}")
    return done.stdout


def repo_root(cwd: Path) -> Path | None:
    top = git(cwd, "rev-parse", "--show-toplevel")
    return Path(os.fsdecode(top).rstrip("\n")) if top else None


def base_commit(root: Path) -> str:
    """Return the commit that later snapshots compare with, or the empty tree without one."""
    head = git(root, "rev-parse", "--verify", "--quiet", "HEAD^{commit}")
    return os.fsdecode(head or _must(root, "hash-object", "-t", "tree", "--stdin")).strip()


def _git_path(root: Path, name: str) -> Path:
    return root / os.fsdecode(_must(root, "rev-parse", "--git-path", name)).rstrip("\n")


def snapshot(root: Path, base: str) -> Snapshot:
    """Return every tracked or new file of the repository at *root* that differs from *base*."""
    index, objects = _git_path(root, "index"), _git_path(root, "objects")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as scratch:
        own_index, own_objects = Path(scratch, "index"), Path(scratch, "objects")
        own_objects.mkdir()
        known = [str(objects)]
        if inherited := os.environ.get("GIT_ALTERNATE_OBJECT_DIRECTORIES"):
            known.append(inherited)
        env = {
            **os.environ,
            "GIT_INDEX_FILE": str(own_index),
            "GIT_OBJECT_DIRECTORY": str(own_objects),
            "GIT_ALTERNATE_OBJECT_DIRECTORIES": os.pathsep.join(known),
        }
        # The copied index keeps git's stat cache, so git hashes only what changed. Its own
        # time must survive: git re-reads a file that is as new as the index.
        if index.exists():
            shutil.copy2(index, own_index)
        _must(root, "add", "--all", "--", ".", env=env)
        raw = _must(root, "diff-index", "--cached", "--raw", "--no-renames", "-z", base, env=env)
    fields = raw.split(b"\0")
    files = {}
    # Each entry is ":old-mode new-mode old-blob new-blob status", then the path.
    for meta, name in zip(fields[::2], fields[1::2], strict=False):
        path = os.fsdecode(name)
        # Bytecode changes on every run, so it would make each tree look new.
        if "__pycache__" not in path.split("/"):
            _, mode, _, blob, _ = meta.decode("ascii").split(" ")
            files[path] = f"{mode} {blob}"
    return files


def changed(old: Snapshot, new: Snapshot) -> set[str]:
    """Return the paths that differ between two snapshots of one base."""
    return {name for name in old.keys() | new.keys() if old.get(name) != new.get(name)}
