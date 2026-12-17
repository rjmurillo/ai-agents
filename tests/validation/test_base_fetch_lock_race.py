"""Real processes that fetch one moved ref at the same time all succeed.

``test_base_fetch_lock.py`` checks the lock with the ``git`` call replaced.
This file does not replace it: eight processes run the fetch of
``checks_common._refresh_remote_base`` against one repository whose remote
moved. Each one first calls ``pre_pr_jobs.fetches_in_turn``, as the caller and
the workers of ``pre_pr.py --jobs`` do. Without it git ends most of them with
``cannot lock ref``.

Coverage:

- positive: eight fetches at once, and none fails.
- negative: the same test fails when the processes do not call
  ``fetches_in_turn`` (checked by hand on 2026-12-15, not a test: it would pass
  only when a race is lost, and a race gives no fixed result).
- edge: a fetcher that is never told to start ends on its own deadline, and
  every fetcher is killed when the test ends.

The fetch is from a repository in ``tmp_path``, so the test reaches no network.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from tests.lib.expectations import expect, expect_equal

REPO_ROOT = Path(__file__).resolve().parents[2]
_VALIDATION_DIR = REPO_ROOT / "scripts" / "validation"

pytest.importorskip("fcntl", reason="the lock is an fcntl.flock")

# One process: wait for the start file, then fetch the way a gate does.
_FETCH_WHEN_TOLD = """
import sys, time
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import checks_common
import pre_pr_jobs
checkout, start = Path(sys.argv[2]), Path(sys.argv[3])
pre_pr_jobs.fetches_in_turn(checkout)
deadline = time.monotonic() + 60
while not start.exists():
    if time.monotonic() > deadline:
        sys.exit("never told to start")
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
    @staticmethod
    def test_eight_processes_fetch_a_moved_ref_and_none_fails(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        cache = tmp_path / "cache"
        monkeypatch.setenv("XDG_CACHE_HOME", str(cache))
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
        try:
            start.write_text("", encoding="utf-8")
            failures = [
                stderr.strip()
                for fetcher in fetchers
                for _stdout, stderr in [fetcher.communicate(timeout=60)]
                if fetcher.returncode != 0
            ]
        finally:
            for fetcher in fetchers:
                fetcher.kill()
                fetcher.wait(timeout=10)

        expect_equal(failures, [])
        expect(cache.exists(), "cache.exists()")
