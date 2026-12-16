#!/usr/bin/env python3
"""Record the one fresh ``/review`` invocation a brief allows.

The ``/review`` loop bound lets a caller that ends round 5 short of ``PASS``
start one fresh invocation per brief. Before this script, only the caller's
own context knew whether it had used that invocation. A caller that lost its
context (a compaction, a resumed session, an overlapping agent) could start a
second one, and the loop had no bound.

The claim is a file, ``review-fresh/<sha256 of the key>``, in the git common
directory: the ``.git`` directory of the main worktree, which every linked
worktree of the clone shares. It needs no PR, because ``/review`` can run
before a PR exists, and no ``.agents/`` directory. The script opens the file
with exclusive create, so of two callers that claim at the same time, exactly
one gets exit ``0``. It starts no child process: it finds the common directory
by reading ``.git``, its ``gitdir:`` line, and ``commondir``, the layout that
git documents in gitrepository-layout(5). Like git, it skips a ``.git``
directory whose ``HEAD`` is missing or holds neither ``ref: refs/`` nor an
object id, or that lacks both ``commondir`` and the pair ``objects`` and
``refs``. It honors ``GIT_DIR``, ``GIT_COMMON_DIR`` and
``GIT_CEILING_DIRECTORIES``.

The key names the brief. It defaults to the current branch, read from
``HEAD``. On a detached HEAD, or in a reftable repository whose ``HEAD`` file
is a stub, there is no default key: pass ``--key`` only when the brief named a
key at its start. Hashing the key keeps any key a valid file name.

The record is local to one clone. A fresh clone, or a deleted common
directory, has no record, so a claim there exits ``0`` again: that limit fails
open. A brief that moves to another branch gets a new default key, which
also fails open; such a brief names a ``--key`` at its start. A branch name
reused for a new brief inherits the old record and
escalates early: that limit fails closed, and only ``reset`` clears it. Only a
human checkpoint may run ``reset``.

Usage:
    claim_fresh_invocation.py claim [--key KEY] [--repo PATH]
    claim_fresh_invocation.py reset [--key KEY] [--repo PATH]

EXIT CODES (ADR-035):
    0 - claim: this call recorded the fresh invocation; start it.
        reset: the record is gone (removed, or absent).
    1 - claim: the brief already used its fresh invocation; escalate.
    2 - Config error: not inside a git repository, or no key (detached
        HEAD or reftable without ``--key``, or an empty key).
    3 - External error: the record or the git metadata could not be read or
        written (an OS error or bytes that are not UTF-8). Its state is unknown.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Sequence

EXIT_OK = 0
EXIT_USED = 1
EXIT_CONFIG = 2
EXIT_EXTERNAL = 3
RECORD_DIR = "review-fresh"
_BRANCH_PREFIX = "ref: refs/heads/"
_REFTABLE_STUB = ".invalid"
_GITDIR_PREFIX = "gitdir:"
_REF_PREFIX = "ref: refs/"
_OBJECT_ID = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")


def _ceilings() -> set[Path]:
    raw = os.environ.get("GIT_CEILING_DIRECTORIES", "")
    return {Path(entry).resolve() for entry in raw.split(os.pathsep) if entry}


def _valid_head(head: Path) -> bool:
    content = head.read_text(encoding="utf-8").strip() if head.is_file() else ""
    return content.startswith(_REF_PREFIX) or _OBJECT_ID.fullmatch(content) is not None


def is_git_dir(path: Path) -> bool:
    """Apply git's own test for a git directory.

    Returns:
        True when ``path`` holds a ``HEAD`` that is a ``ref: refs/`` line or
        an object id, and ``commondir`` or both ``objects`` and ``refs``.
    """
    shared = (path / "objects").is_dir() and (path / "refs").is_dir()
    return ((path / "commondir").is_file() or shared) and _valid_head(path / "HEAD")


def find_git_dir(start: Path) -> Path | None:
    """Find the git directory for ``start`` the way git discovers it.

    Returns:
        The git directory of the worktree that holds ``start``, or ``None``
        when ``start`` is not inside a git worktree.
    """
    explicit = os.environ.get("GIT_DIR")
    if explicit:
        named = Path(explicit).resolve()
        return named if is_git_dir(named) else None
    ceilings = _ceilings()
    current = start.resolve()
    while True:
        dot_git = current / ".git"
        if dot_git.is_dir() and is_git_dir(dot_git):
            return dot_git
        if dot_git.is_file():
            content = dot_git.read_text(encoding="utf-8").strip()
            if not content.startswith(_GITDIR_PREFIX):
                return None
            target = (current / content.removeprefix(_GITDIR_PREFIX).strip()).resolve()
            return target if is_git_dir(target) else None
        parent = current.parent
        if parent == current or parent in ceilings:
            return None
        current = parent


def common_dir(git_dir: Path) -> Path:
    """Return the common directory that all worktrees of the clone share.

    Returns:
        ``GIT_COMMON_DIR`` when set, else the directory that ``commondir``
        names, else ``git_dir`` itself.
    """
    explicit = os.environ.get("GIT_COMMON_DIR")
    if explicit:
        return Path(explicit).resolve()
    pointer = git_dir / "commondir"
    if pointer.is_file():
        return (git_dir / pointer.read_text(encoding="utf-8").strip()).resolve()
    return git_dir


def branch_key(git_dir: Path) -> str | None:
    """Read the current branch from ``HEAD``.

    Returns:
        The branch name, or ``None`` on a detached HEAD or a reftable stub.
    """
    head = git_dir / "HEAD"
    if not head.is_file():
        return None
    content = head.read_text(encoding="utf-8").strip()
    if not content.startswith(_BRANCH_PREFIX):
        return None
    name = content.removeprefix(_BRANCH_PREFIX)
    return None if name == _REFTABLE_STUB else name


def record_path(common: Path, key: str) -> Path:
    """Return the record file for ``key``.

    Returns:
        ``<common>/review-fresh/<sha256 of key>``.
    """
    return common / RECORD_DIR / hashlib.sha256(key.encode("utf-8")).hexdigest()


def claim(common: Path, key: str) -> tuple[int, dict[str, str]]:
    """Create the record for ``key`` unless it exists.

    Returns:
        ``EXIT_OK`` with the new record, or ``EXIT_USED`` with the old one.
    """
    path = record_path(common, key)
    path.parent.mkdir(exist_ok=True)
    stamp = datetime.now(UTC).isoformat(timespec="seconds")
    content = f"key: {key}\nat: {stamp}\n"
    try:
        with path.open("x", encoding="utf-8") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
    except FileExistsError:
        record = path.read_text(encoding="utf-8")
        return EXIT_USED, {"result": "used", "key": key, "path": str(path), "record": record}
    return EXIT_OK, {"result": "claimed", "key": key, "path": str(path), "at": stamp}


def reset(common: Path, key: str) -> tuple[int, dict[str, str]]:
    """Delete the record for ``key``. A missing record is not an error.

    Returns:
        ``EXIT_OK`` with ``removed`` or ``absent``.
    """
    path = record_path(common, key)
    try:
        path.unlink()
    except FileNotFoundError:
        return EXIT_OK, {"result": "absent", "key": key, "path": str(path)}
    return EXIT_OK, {"result": "removed", "key": key, "path": str(path)}


def _build_parser() -> argparse.ArgumentParser:
    doc = __doc__ or ""
    summary, _, rest = doc.partition("\n\n")
    _, marker, codes = rest.partition("EXIT CODES")
    parser = argparse.ArgumentParser(
        description=summary,
        epilog=marker + codes,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("action", choices=("claim", "reset"))
    parser.add_argument("--key", help="brief identity (default: the current branch)")
    parser.add_argument("--repo", default=".", help="path inside the git repository")
    return parser


def _run(args: argparse.Namespace) -> int:
    git_dir = find_git_dir(Path(args.repo))
    if git_dir is None:
        sys.stderr.write(f"error: not inside a git repository: {args.repo}\n")
        return EXIT_CONFIG
    key = args.key.strip() if args.key is not None else branch_key(git_dir)
    if not key:
        sys.stderr.write("error: no brief key: detached HEAD, reftable, or empty --key\n")
        return EXIT_CONFIG
    action = claim if args.action == "claim" else reset
    code, payload = action(common_dir(git_dir), key)
    sys.stdout.write(json.dumps(payload) + "\n")
    return code


def main(argv: Sequence[str] | None = None) -> int:
    """Run the CLI.

    Returns:
        The exit code from the module docstring.
    """
    args = _build_parser().parse_args(argv)
    try:
        return _run(args)
    except (OSError, ValueError) as exc:
        sys.stderr.write(f"error: {exc}; record state unknown\n")
        return EXIT_EXTERNAL


if __name__ == "__main__":
    sys.exit(main())
