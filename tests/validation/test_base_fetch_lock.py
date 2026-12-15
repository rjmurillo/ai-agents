"""One ``git fetch`` of the base ref at a time per checkout.

``pre_pr.py --jobs`` runs several gates at once, and seven of them refresh the
base ref first (``checks_common._refresh_remote_base``). Two fetches that both
move ``refs/remotes/origin/<branch>`` collide, and git fails the loser with
``cannot lock ref``, which fails that gate. ``base_fetch_lock`` makes the
fetches take turns.

Coverage:

- positive: the lock is held for the whole block and free after it; the
  fetch in ``_refresh_remote_base`` runs while the lock is held.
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
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]

# Import the way production imports (issue #2223), as the registry tests do.
_VALIDATION_DIR = REPO_ROOT / "scripts" / "validation"
if str(_VALIDATION_DIR) not in sys.path:
    sys.path.insert(0, str(_VALIDATION_DIR))
import base_fetch_lock
import checks_common

fcntl = pytest.importorskip("fcntl", reason="the lock is an fcntl.flock")


@pytest.fixture
def cache(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """Keep the lock files of a test out of the user's cache directory."""
    directory = tmp_path / "cache"
    monkeypatch.setenv("XDG_CACHE_HOME", str(directory))
    return directory


def _is_held(path: Path) -> bool:
    """True when another open file holds the lock on ``path``."""
    descriptor = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return True
    finally:
        os.close(descriptor)
    return False


def _linked_worktree(clone: Path, name: str) -> Path:
    """Make the files git leaves for a linked worktree of ``clone``; return its root."""
    git_dir = clone / ".git" / "worktrees" / name
    git_dir.mkdir(parents=True)
    (git_dir / "commondir").write_text("../..\n", encoding="utf-8")
    worktree = clone.parent / f"worktree-{name}"
    worktree.mkdir()
    (worktree / ".git").write_text(f"gitdir: {git_dir}\n", encoding="utf-8")
    return worktree


class TestLockPath:
    def test_the_worktrees_of_one_clone_share_one_lock_file(self, tmp_path: Path) -> None:
        # They share ``refs/remotes``, so their fetches move the same ref.
        environ = {"XDG_CACHE_HOME": str(tmp_path / "cache")}
        clone = tmp_path / "clone"
        (clone / ".git").mkdir(parents=True)
        first, second = _linked_worktree(clone, "one"), _linked_worktree(clone, "two")

        paths = {base_fetch_lock.lock_path(root, environ) for root in (clone, first, second)}

        assert len(paths) == 1

    def test_a_worktree_with_no_commondir_file_has_its_own_lock_file(self, tmp_path: Path) -> None:
        environ = {"XDG_CACHE_HOME": str(tmp_path / "cache")}
        clone = tmp_path / "clone"
        (clone / ".git").mkdir(parents=True)
        worktree = _linked_worktree(clone, "one")
        (clone / ".git" / "worktrees" / "one" / "commondir").unlink()

        assert base_fetch_lock.lock_path(worktree, environ) != base_fetch_lock.lock_path(
            clone, environ
        )

    def test_it_is_under_the_xdg_cache_directory_when_that_is_set(self, tmp_path: Path) -> None:
        path = base_fetch_lock.lock_path(
            tmp_path, {"XDG_CACHE_HOME": "/x/cache", "HOME": "/home/u"}
        )

        assert path.parent == Path("/x/cache/ai-agents/base-fetch-locks")
        assert path.suffix == ".lock"

    def test_it_is_under_the_home_cache_directory_otherwise(self, tmp_path: Path) -> None:
        path = base_fetch_lock.lock_path(tmp_path, {"HOME": "/home/u"})

        assert path.parent == Path("/home/u/.cache/ai-agents/base-fetch-locks")

    def test_two_clones_have_two_lock_files(self, tmp_path: Path) -> None:
        environ = {"XDG_CACHE_HOME": str(tmp_path)}
        first, second = tmp_path / "one", tmp_path / "two"

        assert base_fetch_lock.lock_path(first, environ) != base_fetch_lock.lock_path(
            second, environ
        )
        assert base_fetch_lock.lock_path(first, environ) == base_fetch_lock.lock_path(
            tmp_path / "two" / ".." / "one", environ
        )


@pytest.mark.usefixtures("cache")
class TestOneFetchAtATime:
    def test_the_lock_is_held_in_the_block_and_free_after_it(self, tmp_path: Path) -> None:
        path = base_fetch_lock.lock_path(tmp_path)

        with base_fetch_lock.one_fetch_at_a_time(tmp_path) as held:
            assert held is True
            assert _is_held(path)

        assert not _is_held(path)

    def test_the_lock_is_free_after_a_block_that_raises(self, tmp_path: Path) -> None:
        with (
            pytest.raises(RuntimeError, match="fetch raised"),
            base_fetch_lock.one_fetch_at_a_time(tmp_path),
        ):
            raise RuntimeError("fetch raised")

        assert not _is_held(base_fetch_lock.lock_path(tmp_path))

    def test_without_flock_the_block_runs_with_no_lock(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, cache: Path
    ) -> None:
        monkeypatch.setattr(base_fetch_lock, "fcntl", None)

        with base_fetch_lock.one_fetch_at_a_time(tmp_path) as held:
            assert held is False

        assert not cache.exists()

    def test_a_lock_file_that_cannot_be_opened_leaves_the_block_with_no_lock(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        # The cache directory is a file, so no directory can be made under it.
        blocker = tmp_path / "not-a-directory"
        blocker.write_text("", encoding="utf-8")
        monkeypatch.setenv("XDG_CACHE_HOME", str(blocker))

        with base_fetch_lock.one_fetch_at_a_time(tmp_path) as held:
            assert held is False

        assert "without the clone's fetch lock (lock file: " in capsys.readouterr().err

    def test_a_lock_file_that_is_a_link_is_not_followed(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        path = base_fetch_lock.lock_path(tmp_path)
        elsewhere = tmp_path / "elsewhere"
        elsewhere.write_text("kept", encoding="utf-8")
        path.parent.mkdir(parents=True)
        path.symlink_to(elsewhere)

        with base_fetch_lock.one_fetch_at_a_time(tmp_path) as held:
            assert held is False

        assert "(lock file: " in capsys.readouterr().err
        assert elsewhere.read_text(encoding="utf-8") == "kept"

    def test_a_holder_that_keeps_the_lock_past_the_deadline_is_not_waited_for(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        monkeypatch.setattr(base_fetch_lock, "WAIT_SECONDS", 0.2)
        with base_fetch_lock.one_fetch_at_a_time(tmp_path) as holder:
            assert holder is True
            start = time.monotonic()

            with base_fetch_lock.one_fetch_at_a_time(tmp_path) as held:
                waited = time.monotonic() - start
                assert held is False

            # The second block did not take the lock from the holder on its way out.
            assert _is_held(base_fetch_lock.lock_path(tmp_path))

        assert 0.2 <= waited < 5
        assert "(another fetch held it for 0.2s)" in capsys.readouterr().err

    def test_a_holder_that_lets_go_before_the_deadline_hands_the_lock_over(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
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
                assert held is True
        finally:
            release.join()

        assert capsys.readouterr().err == ""

    def test_a_flock_that_fails_leaves_the_block_with_no_lock_and_no_open_file(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        opened: list[int] = []

        class _NoLocks:
            LOCK_EX = fcntl.LOCK_EX
            LOCK_NB = fcntl.LOCK_NB

            @staticmethod
            def flock(descriptor: int, _operation: int) -> None:
                opened.append(descriptor)
                raise OSError("locks are not supported on this file system")

        monkeypatch.setattr(base_fetch_lock, "fcntl", _NoLocks)

        with base_fetch_lock.one_fetch_at_a_time(tmp_path) as held:
            assert held is False

        (descriptor,) = opened
        with pytest.raises(OSError, match="Bad file descriptor"):
            os.fstat(descriptor)
        assert "(flock: locks are not supported on this file system)" in capsys.readouterr().err


@pytest.mark.usefixtures("cache")
class TestRefreshRemoteBase:
    """``_refresh_remote_base`` with the ``git`` call replaced."""

    @pytest.fixture(autouse=True)
    def _outside_ci(self, monkeypatch: pytest.MonkeyPatch) -> None:
        # Under CI the function returns before the fetch.
        monkeypatch.delenv("CI", raising=False)
        monkeypatch.delenv("GITHUB_ACTIONS", raising=False)

    def test_the_fetch_runs_while_the_lock_is_held(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        path = base_fetch_lock.lock_path(tmp_path)
        held_during_fetch: list[bool] = []

        def fake_git(command: list[str], **_kwargs: object) -> tuple[int, str, str]:
            assert command[3:5] == ["fetch", "--no-tags"]
            held_during_fetch.append(_is_held(path))
            return 0, "", ""

        monkeypatch.setattr(checks_common, "_run_subprocess", fake_git)

        assert checks_common._refresh_remote_base("origin/main", tmp_path) == ""
        assert held_during_fetch == [True]
        assert not _is_held(path)

    def test_a_failed_fetch_still_reports_its_error_and_frees_the_lock(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        def fake_git(_command: list[str], **_kwargs: object) -> tuple[int, str, str]:
            return 128, "", "fatal: unable to access the remote\n"

        monkeypatch.setattr(checks_common, "_run_subprocess", fake_git)

        error = checks_common._refresh_remote_base("origin/main", tmp_path)

        assert error == "fatal: unable to access the remote"
        assert not _is_held(base_fetch_lock.lock_path(tmp_path))

    def test_a_ref_that_is_not_fetched_takes_no_lock(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, cache: Path
    ) -> None:
        def fake_git(_command: list[str], **_kwargs: object) -> tuple[int, str, str]:
            raise AssertionError("no fetch for a local ref")

        monkeypatch.setattr(checks_common, "_run_subprocess", fake_git)

        assert checks_common._refresh_remote_base("main", tmp_path) is None
        assert not cache.exists()
