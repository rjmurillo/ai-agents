"""One ``git fetch`` of the base ref at a time per checkout.

``pre_pr.py --jobs`` runs several gates at once, and seven of them refresh the
base ref first (``checks_common._refresh_remote_base``). Two fetches that both
move ``refs/remotes/origin/<branch>`` collide, and git fails the loser with
``cannot lock ref``, which fails that gate. ``base_fetch_lock`` makes the
fetches take turns.

Coverage:

- positive: the lock is held for the whole block and free after it; the
  fetch in ``_refresh_remote_base`` runs while the lock is held; two real
  processes that fetch into one repository at the same time both succeed.
- negative: with no ``flock``, with a lock file that cannot be opened, and
  with a ``flock`` that fails, the block still runs, without a lock, and the
  descriptor is closed.
- edge: the lock file is under ``XDG_CACHE_HOME`` when that is set and under
  ``~/.cache`` when it is not; two checkouts have two lock files; the lock is
  free again when the block raises.

Only ``TestRealFetches`` starts ``git``. It fetches from a repository in
``tmp_path``, so no test reaches a network.
"""

from __future__ import annotations

import os
import subprocess
import sys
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


class TestLockPath:
    def test_it_is_under_the_xdg_cache_directory_when_that_is_set(self, tmp_path: Path) -> None:
        path = base_fetch_lock.lock_path(
            tmp_path, {"XDG_CACHE_HOME": "/x/cache", "HOME": "/home/u"}
        )

        assert path.parent == Path("/x/cache/ai-agents/base-fetch-locks")
        assert path.suffix == ".lock"

    def test_it_is_under_the_home_cache_directory_otherwise(self, tmp_path: Path) -> None:
        path = base_fetch_lock.lock_path(tmp_path, {"HOME": "/home/u"})

        assert path.parent == Path("/home/u/.cache/ai-agents/base-fetch-locks")

    def test_two_checkouts_have_two_lock_files(self, tmp_path: Path) -> None:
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
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        # The cache directory is a file, so no directory can be made under it.
        blocker = tmp_path / "not-a-directory"
        blocker.write_text("", encoding="utf-8")
        monkeypatch.setenv("XDG_CACHE_HOME", str(blocker))

        with base_fetch_lock.one_fetch_at_a_time(tmp_path) as held:
            assert held is False

    def test_a_flock_that_fails_leaves_the_block_with_no_lock_and_no_open_file(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        opened: list[int] = []

        class _NoLocks:
            LOCK_EX = fcntl.LOCK_EX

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


# One process: wait for the start file, then fetch the way a gate does.
_FETCH_WHEN_TOLD = """
import sys, time
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import checks_common
checkout, start = Path(sys.argv[2]), Path(sys.argv[3])
while not start.exists():
    time.sleep(0.01)
error = checks_common._refresh_remote_base("origin/main", checkout)
sys.exit(0 if error == "" else f"fetch failed: {error}")
"""


def _git(*arguments: str, cwd: Path) -> None:
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *arguments],
        cwd=cwd,
        check=True,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
    )


class TestRealFetches:
    def test_eight_processes_fetch_a_moved_ref_and_none_fails(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, cache: Path
    ) -> None:
        remote, checkout, start = tmp_path / "remote", tmp_path / "checkout", tmp_path / "start"
        remote.mkdir()
        _git("init", "--quiet", "--initial-branch=main", cwd=remote)
        _git("commit", "--quiet", "--allow-empty", "-m", "first", cwd=remote)
        _git("clone", "--quiet", str(remote), str(checkout), cwd=tmp_path)
        # The remote moves, so every fetch has a ref to update.
        _git("commit", "--quiet", "--allow-empty", "-m", "second", cwd=remote)
        monkeypatch.delenv("CI", raising=False)
        monkeypatch.delenv("GITHUB_ACTIONS", raising=False)

        command = [sys.executable, "-c", _FETCH_WHEN_TOLD, str(_VALIDATION_DIR)]
        fetchers = [
            subprocess.Popen(
                [*command, str(checkout), str(start)],
                cwd=REPO_ROOT,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                encoding="utf-8",
                errors="replace",
            )
            for _ in range(8)
        ]
        start.write_text("", encoding="utf-8")
        failures = [
            stderr.strip()
            for fetcher in fetchers
            for _stdout, stderr in [fetcher.communicate(timeout=90)]
            if fetcher.returncode != 0
        ]

        assert failures == []
        assert cache.exists()
