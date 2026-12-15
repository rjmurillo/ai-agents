#!/usr/bin/env python3
"""One ``git fetch`` of the base ref at a time per checkout.

Several pre-PR gates refresh the base ref before they diff against it
(``checks_common._refresh_remote_base``). One after another that is safe: the
first fetch moves ``refs/remotes/origin/<branch>`` and the next ones find
nothing to do. At the same time it is not: when the remote moved, every fetch
tries to move the same ref, one wins, and git ends the others with
``cannot lock ref``. A probe with 8 fetches at once in a scratch repository on
2026-12-15 (git 2.55.0) lost 140 of 160 fetches that way and 0 of 160 under a
lock. ``pre_pr.py --jobs`` runs those gates in worker processes, and a lost
fetch is a failed gate, so the fetch takes this lock.

The lock is an ``fcntl.flock`` on a file in the user's cache directory, next
to the heavy-stage slots of ``host_headroom``. The kernel releases it when the
holder ends, so a killed gate leaves no stale lock. Where there is no
``flock`` (Windows, which has no worker pool either) or the lock file cannot
be opened, the fetch runs without a lock, as it did before.
"""

from __future__ import annotations

import contextlib
import hashlib
import os
from collections.abc import Iterator
from pathlib import Path

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows has no flock.
    fcntl = None  # type: ignore[assignment]


def lock_path(repo_root: Path, environ: dict[str, str] | None = None) -> Path:
    """The lock file for ``repo_root``: one per checkout, under the user's cache."""
    source = os.environ if environ is None else environ
    if cache := source.get("XDG_CACHE_HOME"):
        base = Path(cache)
    else:
        base = Path(source.get("HOME") or str(Path.home())) / ".cache"
    checkout = hashlib.sha256(str(repo_root.resolve()).encode("utf-8")).hexdigest()[:16]
    return base / "ai-agents" / "base-fetch-locks" / f"{checkout}.lock"


@contextlib.contextmanager
def one_fetch_at_a_time(repo_root: Path) -> Iterator[bool]:
    """Hold the checkout's fetch lock for the block; yield whether it is held."""
    if fcntl is None:
        yield False
        return
    path = lock_path(repo_root)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        descriptor = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
    except OSError:
        yield False
        return
    try:
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX)
        except OSError:
            yield False
        else:
            yield True
    finally:
        # Closing the descriptor releases the lock.
        os.close(descriptor)
