"""Name the exact content of a git working tree, for debug_record.py.

The name is a hash over the mode, blob, and path of every tracked and new file,
so a commit of the same content keeps it and any edit changes it. A temporary
index and object folder hold the work: the repository's own index, objects, and
hooks stay untouched.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Collection

GIT_TIMEOUT = 60

# Path to "mode blob stage", or None when git cannot say.
Snapshot = dict[str, str]


class GitTimeoutError(Exception):
    """Git did not answer in time."""


def git(cwd: Path, *args: str, env: dict[str, str] | None = None) -> bytes | None:
    """Return git's stdout, or None when git is absent or refuses."""
    try:
        done = subprocess.run(
            ["git", "-c", f"core.hooksPath={os.devnull}", *args],
            cwd=cwd,
            capture_output=True,
            check=False,
            timeout=GIT_TIMEOUT,
            env=env,
        )
    except subprocess.TimeoutExpired:
        raise GitTimeoutError(f"git {args[0]} did not finish in {GIT_TIMEOUT} seconds") from None
    except OSError:
        return None
    return done.stdout if done.returncode == 0 else None


def repo_root(cwd: Path) -> Path | None:
    top = git(cwd, "rev-parse", "--show-toplevel")
    return Path(os.fsdecode(top).rstrip("\n")) if top else None


def _git_path(root: Path, name: str) -> Path | None:
    found = git(root, "rev-parse", "--git-path", name)
    return root / os.fsdecode(found).rstrip("\n") if found else None


def snapshot(root: Path) -> Snapshot | None:
    """Return every tracked and new file of the repository at *root*, or None outside git."""
    index, objects = _git_path(root, "index"), _git_path(root, "objects")
    if index is None or objects is None:
        return None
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
        # The copied index keeps git's stat cache, so git hashes only what changed.
        if index.exists():
            shutil.copyfile(index, own_index)
        if git(root, "add", "--all", "--", ".", env=env) is None:
            return None
        listing = git(root, "ls-files", "--stage", "-z", env=env)
    if listing is None:
        return None
    entries = (entry.partition(b"\t") for entry in listing.split(b"\0") if entry)
    return {os.fsdecode(name): meta.decode("ascii") for meta, _, name in entries}


def tree_id(files: Snapshot | None, ignored: Collection[str]) -> str:
    """Return one hash for the snapshot without *ignored*, or "" when there is none."""
    if files is None:
        return ""
    digest = hashlib.sha256()
    for name in sorted(files):
        # Bytecode changes on every run, so it would make each tree look new.
        if name in ignored or "__pycache__" in name.split("/"):
            continue
        digest.update(os.fsencode(f"{files[name]}\t{name}\0"))
    return digest.hexdigest()


def changed(old: Snapshot | None, new: Snapshot | None) -> set[str]:
    """Return the paths that differ between two snapshots."""
    old, new = old or {}, new or {}
    return {name for name in old.keys() | new.keys() if old.get(name) != new.get(name)}
