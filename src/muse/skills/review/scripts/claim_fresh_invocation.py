#!/usr/bin/env python3
"""Record the one fresh ``/review`` invocation a brief allows.

The ``/review`` loop bound lets a caller that ends round 5 short of ``PASS``
start one fresh invocation per brief. Before this script, only the caller's
own context knew whether it had used that invocation. A caller that lost its
context (a compaction, a resumed session, an overlapping agent) could start a
second one, and the loop had no bound.

This script stores the claim in git, the same durable carrier the
``Reviewed-By`` marker uses: it needs no ``.agents/`` directory and no PR,
because ``/review`` can run before a PR exists. Each brief has one ref,
``refs/review-fresh/<sha256 of the key>``, that points to a blob holding the
key and the HEAD commit at claim time. ``git update-ref`` creates the ref with
a must-not-exist precondition, so of two callers that claim at the same time,
exactly one gets exit ``0``. Linked worktrees share ``refs/`` outside
``refs/worktree/``, so a second worktree of the same clone sees the claim.

The key names the brief. It defaults to the current branch. On a detached
HEAD, pass ``--key``; the script never guesses. Hashing the key keeps any key
a valid ref name and stops ``fix`` and ``fix/foo`` from colliding.

The record is local to one clone. A fresh clone, or a branch name reused for
a new brief, needs ``reset``, and only a human checkpoint may run it. A forged
or stale record at worst escalates early (fail-safe); it never lets a third
invocation start.

Usage:
    claim_fresh_invocation.py claim [--key KEY] [--repo PATH]
    claim_fresh_invocation.py reset [--key KEY] [--repo PATH]

EXIT CODES (ADR-035):
    0 - claim: this call recorded the fresh invocation; start it.
        reset: the record is gone (removed, or absent).
    1 - claim: the brief already used its fresh invocation; escalate.
    2 - Config error: not a git repository, or no key (detached HEAD
        without ``--key``, or an empty key).
    3 - External error: git is missing or a git command failed. The record
        state is unknown.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from collections.abc import Sequence

REF_PREFIX = "refs/review-fresh/"


class GitError(Exception):
    """A git command failed for a reason other than the checked condition."""


def _git(repo: str, *args: str, stdin: str | None = None) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            ["git", "-C", repo, *args],
            input=stdin,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
    except OSError as exc:
        raise GitError(f"cannot run git: {exc}") from exc


def ref_for_key(key: str) -> str:
    """Return the ref that holds the record for ``key``."""
    return REF_PREFIX + hashlib.sha256(key.encode("utf-8")).hexdigest()


def resolve_key(repo: str, key: str | None) -> str | None:
    """Return the explicit key, else the current branch, else ``None``."""
    if key is not None:
        return key.strip() or None
    result = _git(repo, "symbolic-ref", "--quiet", "--short", "HEAD")
    branch = result.stdout.strip()
    return branch if result.returncode == 0 and branch else None


def _read_record(repo: str, ref: str) -> str | None:
    result = _git(repo, "cat-file", "-p", ref)
    return result.stdout if result.returncode == 0 else None


def _ref_exists(repo: str, ref: str) -> bool:
    result = _git(repo, "rev-parse", "--verify", "--quiet", ref)
    return result.returncode == 0


def claim(repo: str, key: str) -> tuple[int, dict[str, str]]:
    """Create the record for ``key`` if it does not exist."""
    ref = ref_for_key(key)
    head = _git(repo, "rev-parse", "--verify", "--quiet", "HEAD")
    head_sha = head.stdout.strip() if head.returncode == 0 else "none"
    content = f"key: {key}\nhead: {head_sha}\n"
    blob = _git(repo, "hash-object", "-w", "--stdin", stdin=content)
    if blob.returncode != 0:
        raise GitError(f"git hash-object failed: {blob.stderr.strip()}")
    created = _git(
        repo, "update-ref", "-m", "review: fresh invocation", ref, blob.stdout.strip(), ""
    )
    if created.returncode == 0:
        return 0, {"result": "claimed", "key": key, "ref": ref, "head": head_sha}
    record = _read_record(repo, ref)
    if record is not None:
        return 1, {"result": "used", "key": key, "ref": ref, "record": record}
    raise GitError(f"git update-ref failed: {created.stderr.strip()}")


def reset(repo: str, key: str) -> tuple[int, dict[str, str]]:
    """Delete the record for ``key``. A missing record is not an error."""
    ref = ref_for_key(key)
    if not _ref_exists(repo, ref):
        return 0, {"result": "absent", "key": key, "ref": ref}
    deleted = _git(repo, "update-ref", "-d", ref)
    if deleted.returncode != 0:
        raise GitError(f"git update-ref -d failed: {deleted.stderr.strip()}")
    return 0, {"result": "removed", "key": key, "ref": ref}


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=__doc__.split("\n\n", 1)[0],
        epilog=__doc__.split("EXIT CODES", 1)[1].join(["EXIT CODES", ""]),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("action", choices=("claim", "reset"))
    parser.add_argument("--key", help="brief identity (default: the current branch)")
    parser.add_argument("--repo", default=".", help="path inside the git repository")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    try:
        inside = _git(args.repo, "rev-parse", "--git-dir")
        if inside.returncode != 0:
            print(f"error: not a git repository: {args.repo}", file=sys.stderr)
            return 2
        key = resolve_key(args.repo, args.key)
        if key is None:
            print("error: no brief key: detached HEAD or empty --key", file=sys.stderr)
            return 2
        action = claim if args.action == "claim" else reset
        code, payload = action(args.repo, key)
    except GitError as exc:
        print(f"error: {exc}; record state unknown", file=sys.stderr)
        return 3
    print(json.dumps(payload))
    return code


if __name__ == "__main__":
    sys.exit(main())
