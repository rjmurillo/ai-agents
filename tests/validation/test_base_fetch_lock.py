"""One ``git fetch`` of the base ref at a time per checkout.

``pre_pr.py --jobs`` runs several gates at once, and seven of them refresh the
base ref first (``checks_common._refresh_remote_base``). Two fetches that both
move ``refs/remotes/origin/<branch>`` collide, and git fails the loser with
``cannot lock ref``, which fails that gate. ``base_fetch_lock`` makes the
fetches take turns. ``test_pre_pr_jobs_fetch_turn.py`` checks that the fetch
of such a run takes the lock.

Coverage:

- positive: the lock is held for the whole block and free after it.
- negative: with no ``flock``, with a lock file that cannot be opened or is a
  link, with a ``flock`` that fails, and behind a holder that does not let go
  before the deadline, the block still runs, without a lock, the descriptor is
  closed, and a note on standard error says why.
- edge: the lock file is under ``XDG_CACHE_HOME`` when that is set and under
  ``~/.cache`` when it is not; two clones have two lock files, and the linked
  worktrees of one clone share one; the lock is free again when the block
  raises; a holder that lets go before the deadline hands the lock over.

No test here starts ``git``. ``test_base_fetch_lock_race.py`` does: real
processes that fetch at the same time.
"""

from __future__ import annotations

import os
import sys
import threading
import time
from operator import is_
from pathlib import Path

import pytest

from tests.lib.expectations import expect, expect_equal

REPO_ROOT = Path(__file__).resolve().parents[2]

# Import the way production imports (issue #2223), as the registry tests do.
_VALIDATION_DIR = REPO_ROOT / "scripts" / "validation"
if str(_VALIDATION_DIR) not in sys.path:
    sys.path.insert(0, str(_VALIDATION_DIR))
import base_fetch_lock

fcntl = pytest.importorskip("fcntl", reason="the lock is an fcntl.flock")


@pytest.fixture
def cache(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """Keep the lock files of a test out of the user's cache directory.

    Returns:
        The temporary cache directory for this test.
    """
    directory = tmp_path / "cache"
    monkeypatch.setenv("XDG_CACHE_HOME", str(directory))
    return directory


def _is_held(path: Path) -> bool:
    """True when another open file holds the lock on ``path``.

    Returns:
        True if a nonblocking acquisition failed because the lock was held.
    """
    descriptor = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return True
    finally:
        os.close(descriptor)
    return False


def _linked_worktree(clone: Path, name: str) -> Path:
    """Make the files git leaves for a linked worktree of ``clone``; return its root.

    Returns:
        The path containing the worktree pointer.
    """
    git_dir = clone / ".git" / "worktrees" / name
    git_dir.mkdir(parents=True)
    (git_dir / "commondir").write_text("../..\n", encoding="utf-8")
    worktree = clone.parent / f"worktree-{name}"
    worktree.mkdir()
    (worktree / ".git").write_text(f"gitdir: {git_dir}\n", encoding="utf-8")
    return worktree


class TestLockPath:
    @staticmethod
    def test_the_worktrees_of_one_clone_share_one_lock_file(tmp_path: Path) -> None:
        # They share ``refs/remotes``, so their fetches move the same ref.
        environ = {"XDG_CACHE_HOME": str(tmp_path / "cache")}
        clone = tmp_path / "clone"
        (clone / ".git").mkdir(parents=True)
        first, second = _linked_worktree(clone, "one"), _linked_worktree(clone, "two")

        paths = {base_fetch_lock.lock_path(root, environ) for root in (clone, first, second)}

        expect_equal(len(paths), 1)

    @staticmethod
    def test_a_worktree_with_no_commondir_file_has_its_own_lock_file(tmp_path: Path) -> None:
        environ = {"XDG_CACHE_HOME": str(tmp_path / "cache")}
        clone = tmp_path / "clone"
        (clone / ".git").mkdir(parents=True)
        worktree = _linked_worktree(clone, "one")
        (clone / ".git" / "worktrees" / "one" / "commondir").unlink()

        expect(
            base_fetch_lock.lock_path(worktree, environ)
            != base_fetch_lock.lock_path(clone, environ),
            "The worktree without commondir must use a separate lock",
        )

    @staticmethod
    def test_it_is_under_the_xdg_cache_directory_when_that_is_set(tmp_path: Path) -> None:
        path = base_fetch_lock.lock_path(
            tmp_path, {"XDG_CACHE_HOME": "/x/cache", "HOME": "/home/u"}
        )

        expect_equal(path.parent, Path("/x/cache/ai-agents/base-fetch-locks"))
        expect_equal(path.suffix, ".lock")

    @staticmethod
    def test_it_is_under_the_home_cache_directory_otherwise(tmp_path: Path) -> None:
        path = base_fetch_lock.lock_path(tmp_path, {"HOME": "/home/u"})

        expect_equal(path.parent, Path("/home/u/.cache/ai-agents/base-fetch-locks"))

    @staticmethod
    def test_two_clones_have_two_lock_files(tmp_path: Path) -> None:
        environ = {"XDG_CACHE_HOME": str(tmp_path)}
        first, second = tmp_path / "one", tmp_path / "two"

        expect(
            base_fetch_lock.lock_path(first, environ) != base_fetch_lock.lock_path(second, environ),
            "Separate clones must have separate locks",
        )
        expect_equal(
            base_fetch_lock.lock_path(first, environ),
            base_fetch_lock.lock_path(tmp_path / "two" / ".." / "one", environ),
        )


@pytest.mark.usefixtures("cache")
class TestOneFetchAtATime:
    @staticmethod
    def test_the_lock_is_held_in_the_block_and_free_after_it(tmp_path: Path) -> None:
        path = base_fetch_lock.lock_path(tmp_path)

        with base_fetch_lock.one_fetch_at_a_time(tmp_path) as held:
            expect(is_(held, True), "held is True")
            expect(_is_held(path), "_is_held(path)")

        expect(not _is_held(path), "not _is_held(path)")

    @staticmethod
    def test_the_lock_is_free_after_a_block_that_raises(tmp_path: Path) -> None:
        message = "fetch raised"
        with (
            pytest.raises(RuntimeError, match="fetch raised"),
            base_fetch_lock.one_fetch_at_a_time(tmp_path),
        ):
            raise RuntimeError(message)

        expect(
            not _is_held(base_fetch_lock.lock_path(tmp_path)),
            "not _is_held(base_fetch_lock.lock_path(tmp_path))",
        )

    @staticmethod
    def test_without_flock_the_block_runs_with_no_lock(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path, cache: Path
    ) -> None:
        monkeypatch.setattr(base_fetch_lock, "fcntl", None)
        expect_equal(base_fetch_lock.take_lock(-1), "flock unavailable")

        with base_fetch_lock.one_fetch_at_a_time(tmp_path) as held:
            expect(is_(held, False), "held is False")

        expect(not cache.exists(), "not cache.exists()")

    @staticmethod
    def test_a_lock_file_that_cannot_be_opened_leaves_the_block_with_no_lock(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        # The cache directory is a file, so no directory can be made under it.
        blocker = tmp_path / "not-a-directory"
        blocker.write_text("", encoding="utf-8")
        monkeypatch.setenv("XDG_CACHE_HOME", str(blocker))

        with base_fetch_lock.one_fetch_at_a_time(tmp_path) as held:
            expect(is_(held, False), "held is False")

        expect(
            "without the clone's fetch lock (lock file: " in capsys.readouterr().err,
            '"without the clone\'s fetch lock (lock file: " in capsys.readouterr().err',
        )

    @staticmethod
    def test_a_lock_file_that_is_a_link_is_not_followed(
        tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        path = base_fetch_lock.lock_path(tmp_path)
        elsewhere = tmp_path / "elsewhere"
        elsewhere.write_text("kept", encoding="utf-8")
        path.parent.mkdir(parents=True)
        try:
            path.symlink_to(elsewhere)
        except OSError as error:
            pytest.skip(f"this platform cannot make a link: {error}")

        with base_fetch_lock.one_fetch_at_a_time(tmp_path) as held:
            expect(is_(held, False), "held is False")

        expect(
            "(lock file: " in capsys.readouterr().err, '"(lock file: " in capsys.readouterr().err'
        )
        expect_equal(elsewhere.read_text(encoding="utf-8"), "kept")

    @staticmethod
    def test_a_holder_that_keeps_the_lock_past_the_deadline_is_not_waited_for(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        monkeypatch.setattr(base_fetch_lock, "WAIT_SECONDS", 0.2)
        with base_fetch_lock.one_fetch_at_a_time(tmp_path) as holder:
            expect(is_(holder, True), "holder is True")
            start = time.monotonic()

            with base_fetch_lock.one_fetch_at_a_time(tmp_path) as held:
                waited = time.monotonic() - start
                expect(is_(held, False), "held is False")

            # The second block did not take the lock from the holder on its way out.
            expect(
                _is_held(base_fetch_lock.lock_path(tmp_path)),
                "_is_held(base_fetch_lock.lock_path(tmp_path))",
            )

        max_wait = 5
        expect(
            base_fetch_lock.WAIT_SECONDS <= waited < max_wait, f"Unexpected lock wait of {waited}s"
        )
        expect(
            "(another fetch held it for 0.2s)" in capsys.readouterr().err,
            '"(another fetch held it for 0.2s)" in capsys.readouterr().err',
        )

    @staticmethod
    def test_a_holder_that_lets_go_before_the_deadline_hands_the_lock_over(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        monkeypatch.setattr(base_fetch_lock, "WAIT_SECONDS", 30.0)
        path = base_fetch_lock.lock_path(tmp_path)
        path.parent.mkdir(parents=True)
        holder = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
        fcntl.flock(holder, fcntl.LOCK_EX)
        release = threading.Timer(0.2, os.close, args=(holder,))
        release.start()
        try:
            with base_fetch_lock.one_fetch_at_a_time(tmp_path) as held:
                expect(is_(held, True), "held is True")
        finally:
            release.join()

        expect_equal(capsys.readouterr().err, "")

    @staticmethod
    def test_a_flock_that_fails_leaves_the_block_with_no_lock_and_no_open_file(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        opened: list[int] = []

        class _NoLocks:
            LOCK_EX = fcntl.LOCK_EX
            LOCK_NB = fcntl.LOCK_NB

            @staticmethod
            def flock(descriptor: int, _operation: int) -> None:
                opened.append(descriptor)
                message = "locks are not supported on this file system"
                raise OSError(message)

        monkeypatch.setattr(base_fetch_lock, "fcntl", _NoLocks)

        with base_fetch_lock.one_fetch_at_a_time(tmp_path) as held:
            expect(is_(held, False), "held is False")

        (descriptor,) = opened
        with pytest.raises(OSError, match="Bad file descriptor"):
            os.fstat(descriptor)
        expect(
            "(flock: locks are not supported on this file system)" in capsys.readouterr().err,
            '"(flock: locks are not supported on this file system)" in capsys.readouterr().err',
        )
