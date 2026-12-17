"""One ``git fetch`` of the base ref at a time per clone.

Several pre-PR gates refresh the base ref before they diff against it
(``checks_common._refresh_remote_base``). One after another that is safe: the
first fetch moves ``refs/remotes/origin/<branch>`` and the next ones find
nothing to do. At the same time it is not: when the remote moved, every fetch
tries to move the same ref, one wins, and git ends the others with
``cannot lock ref``. A probe with 8 fetches at once in a scratch repository on
2026-12-15 (git 2.55.0) lost 140 of 160 fetches that way and 0 of 160 under a
lock. ``pre_pr.py --jobs`` runs those gates in worker processes, and a lost
fetch is a failed gate, so each process of such a run fetches under this lock
(``pre_pr_jobs.fetches_in_turn``). A run in one process takes no lock.

The lock is an ``fcntl.flock`` on a file in the user's cache directory, next
to the heavy-stage slots of ``host_headroom``. The kernel releases it when the
holder ends, so a killed gate leaves no stale lock. The linked worktrees of one
clone share its remote-tracking refs, so they share one lock.

The lock is an aid, never a condition. A fetch waits for it at most
``WAIT_SECONDS``: every worktree of the clone shares it, and a holder that
stopped must not hold every push of the clone. After that wait, or when the
lock file cannot be opened or locked, the fetch runs without the lock, as it
did before this module, and one ``NOTE:`` line on standard error says so.
Where there is no ``flock`` (Windows, which has no worker pool either) the
fetch runs without it and prints nothing.
"""

from __future__ import annotations

import contextlib
import hashlib
import os
import sys
import time
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Generator, Mapping

try:
    import fcntl as _fcntl
except ImportError:  # Windows has no flock.
    fcntl = None
else:
    fcntl = _fcntl

#: The longest a fetch waits for the lock, counted from its own start. One
#: holder's fetch ends within the 15 s timeout of
#: ``checks_common._refresh_remote_base`` plus the 5 s stop grace of
#: ``subprocess_runner``. A wait this long means that a holder stopped, or that
#: several slow fetches were ahead in the queue. In both cases the fetch then
#: runs without the lock.
WAIT_SECONDS = 30.0
_POLL_SECONDS = 0.05


def _ref_store(repo_root: Path) -> Path:
    """The git directory that holds ``refs/remotes`` for ``repo_root``.

    In a linked worktree ``.git`` is a file that names the worktree's own git
    directory, and ``commondir`` there names the clone's. Read from the files:
    a ``git`` call here would cost every fetch a process.

    Returns:
        The shared Git directory, or the checkout directory for a standalone repository.
    """
    dot_git = repo_root / ".git"
    try:
        pointer = dot_git.read_text(encoding="utf-8").strip()
    except OSError:
        return dot_git.resolve()
    if not pointer.startswith("gitdir:"):
        return dot_git.resolve()
    git_dir = (repo_root / pointer.removeprefix("gitdir:").strip()).resolve()
    try:
        common = (git_dir / "commondir").read_text(encoding="utf-8").strip()
    except OSError:
        return git_dir
    return (git_dir / common).resolve()


def lock_path(repo_root: Path, environ: dict[str, str] | None = None) -> Path:
    """The lock file for ``repo_root``: one per clone, under the user's cache.

    Returns:
        A cache path derived from the shared ref store.
    """
    source: Mapping[str, str] = os.environ
    if environ is not None:
        source = environ
    if cache := source.get("XDG_CACHE_HOME"):
        base = Path(cache)
    else:
        base = Path(source.get("HOME") or str(Path.home())) / ".cache"
    clone = hashlib.sha256(str(_ref_store(repo_root)).encode("utf-8")).hexdigest()[:16]
    return base / "ai-agents" / "base-fetch-locks" / f"{clone}.lock"


def _without_the_lock(reason: str) -> None:
    print(f"NOTE: base-ref fetch runs without the clone's fetch lock ({reason}).", file=sys.stderr)


def take_lock(descriptor: int) -> str:
    """Take the lock on ``descriptor``; return why not, or "" when it is held.

    Returns:
        An empty string on success or the reason the lock was unavailable.
    """
    if fcntl is None:
        return "flock unavailable"
    deadline = time.monotonic() + WAIT_SECONDS
    while True:
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            if time.monotonic() >= deadline:
                return f"another fetch held it for {WAIT_SECONDS:g}s"
            time.sleep(_POLL_SECONDS)
        except OSError as error:
            return f"flock: {error}"
        else:
            return ""


@contextlib.contextmanager
def one_fetch_at_a_time(repo_root: Path) -> Generator[bool, None, None]:
    """Hold the clone's fetch lock for the block; yield whether it is held.

    Yields:
        True while the caller owns the lock, False for an unlocked fetch.
    """
    if fcntl is None:
        yield False
        return
    path = lock_path(repo_root)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        # O_NOFOLLOW: the lock is never a link to a file somewhere else.
        flags = os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0)
        descriptor = os.open(path, flags, 0o600)
    except OSError as error:
        _without_the_lock(f"lock file: {error}")
        yield False
        return
    try:
        refused = take_lock(descriptor)
        if refused:
            _without_the_lock(refused)
        yield not refused
    finally:
        # Closing the descriptor releases the lock.
        os.close(descriptor)
