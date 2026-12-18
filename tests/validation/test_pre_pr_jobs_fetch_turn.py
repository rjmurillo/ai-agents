"""``pre_pr.py --jobs``: each process of the run fetches the base ref in its turn.

``checks_common._refresh_remote_base`` takes no lock on its own. A run with
gate workers sets ``checks_common.fetch_lock`` in the caller and in each
worker (``pre_pr_jobs.fetches_in_turn``), so the fetch uses the lock from
``base_fetch_lock``.

Coverage:

- positive: after ``fetches_in_turn`` the fetch runs while the lock is held.
- negative: with no lock factory set, the fetch takes no lock and makes no lock
  file.
- edge: a failed fetch still reports its error and frees the lock; a ref that
  is not fetched takes no lock.

The ``git`` call is replaced, so no test starts ``git``.
``test_pre_pr_jobs_fetch_turn_pool.py`` covers which processes set the lock
factory. ``test_base_fetch_lock_race.py`` starts real processes that fetch at
one time.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from tests.lib.expectations import expect, expect_equal
from tests.validation import fetch_turn_helpers
from tests.validation.fetch_turn_helpers import is_held as _is_held
from tests.validation.fetch_turn_helpers import refresh_remote_base as _refresh_remote_base

REPO_ROOT = Path(__file__).resolve().parents[2]

# Import the way production imports (issue #2223), as the registry tests do.
_VALIDATION_DIR = REPO_ROOT / "scripts" / "validation"
if str(_VALIDATION_DIR) not in sys.path:
    sys.path.insert(0, str(_VALIDATION_DIR))

import base_fetch_lock
import checks_common
import pre_pr_jobs

pytest.importorskip("fcntl", reason="the lock is an fcntl.flock")


# pytest finds a fixture by its name in the test module. This one is autouse.
cache = fetch_turn_helpers.cache


class TestTheFetchOfAProcessThatFetchesInTurn:
    @staticmethod
    def test_the_fetch_runs_while_the_lock_is_held(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        path = base_fetch_lock.lock_path(tmp_path)
        held_during_fetch: list[bool] = []

        def fake_git(command: list[str], **_kwargs: dict[str, str] | int) -> tuple[int, str, str]:
            expect_equal(command[3:5], ["fetch", "--no-tags"])
            held_during_fetch.append(_is_held(path))
            return 0, "", ""

        pre_pr_jobs.fetches_in_turn(tmp_path)
        # The fetch must still use the current subprocess function after lock setup.
        monkeypatch.setattr(checks_common, "_run_subprocess", fake_git)

        expect_equal(_refresh_remote_base("origin/main", tmp_path), "")
        expect_equal(held_during_fetch, [True])
        expect(not _is_held(path), "not _is_held(path)")

    @staticmethod
    def test_a_failed_fetch_still_reports_its_error_and_frees_the_lock(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        def fake_git(_command: list[str], **_kwargs: dict[str, str] | int) -> tuple[int, str, str]:
            return 128, "", "fatal: unable to access the remote\n"

        pre_pr_jobs.fetches_in_turn(tmp_path)
        monkeypatch.setattr(checks_common, "_run_subprocess", fake_git)

        error = _refresh_remote_base("origin/main", tmp_path)

        expect_equal(error, "fatal: unable to access the remote")
        expect(
            not _is_held(base_fetch_lock.lock_path(tmp_path)),
            "not _is_held(base_fetch_lock.lock_path(tmp_path))",
        )

    @staticmethod
    def test_a_ref_that_is_not_fetched_takes_no_lock(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path, cache: Path
    ) -> None:
        def fake_git(_command: list[str], **_kwargs: dict[str, str] | int) -> tuple[int, str, str]:
            message = "no fetch for a local ref"
            raise AssertionError(message)

        pre_pr_jobs.fetches_in_turn(tmp_path)
        monkeypatch.setattr(checks_common, "_run_subprocess", fake_git)

        expect(
            _refresh_remote_base("main", tmp_path) is None,
            'checks_common._refresh_remote_base("main", tmp_path) is None',
        )
        expect(not cache.exists(), "not cache.exists()")


class TestTheFetchOfAProcessAlone:
    @staticmethod
    def test_with_no_lock_factory_the_fetch_takes_no_lock_and_makes_no_lock_file(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path, cache: Path
    ) -> None:
        path = base_fetch_lock.lock_path(tmp_path)
        held_during_fetch: list[bool] = []

        def fake_git(_command: list[str], **_kwargs: dict[str, str] | int) -> tuple[int, str, str]:
            held_during_fetch.append(path.exists())
            return 0, "", ""

        monkeypatch.setattr(checks_common, "_run_subprocess", fake_git)

        expect_equal(_refresh_remote_base("origin/main", tmp_path), "")
        expect_equal(held_during_fetch, [False])
        expect(not cache.exists(), "not cache.exists()")
