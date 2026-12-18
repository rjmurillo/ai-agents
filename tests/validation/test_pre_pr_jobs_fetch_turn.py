"""``pre_pr.py --jobs``: each process of the run fetches the base ref in its turn.

``checks_common._refresh_remote_base`` takes no lock on its own. A run with
gate workers sets ``checks_common.fetch_lock`` in the caller and in each
worker (``pre_pr_jobs.fetches_in_turn``), so the fetch uses the lock from
``base_fetch_lock``.

Coverage:

- positive: after ``fetches_in_turn`` the fetch runs while the lock is held; a
  worker sets the lock factory when it adopts the caller's state; the caller holds
  the lock factory while the pool is open, and its first fetch, which the pool
  starts when it computes the worker state, holds the lock.
- negative: with no lock factory set, the fetch takes no lock and makes no lock
  file; a run in one process sets no lock factory.
- edge: a failed fetch still reports its error and frees the lock; a ref that
  is not fetched takes no lock; the caller's lock factory is put back when the pool
  closes, also when the block raises, and before the gates run when no pool
  opens for a run that asked for workers.

The ``git`` call is replaced, so no test starts ``git``.
``test_base_fetch_lock_race.py`` does: real processes that fetch at one time.
"""

from __future__ import annotations

import argparse
import contextlib
import os
import sys
from pathlib import Path

import pytest

from tests.lib.expectations import expect, expect_equal

REPO_ROOT = Path(__file__).resolve().parents[2]

# Import the way production imports (issue #2223), as the registry tests do.
_VALIDATION_DIR = REPO_ROOT / "scripts" / "validation"
if str(_VALIDATION_DIR) not in sys.path:
    sys.path.insert(0, str(_VALIDATION_DIR))
from typing import TYPE_CHECKING

import base_fetch_lock
import checks_ci_parity
import checks_common
import pre_pr_jobs
import pre_pr_sequence

if TYPE_CHECKING:
    from collections.abc import Callable, Generator
    from functools import partial

    from scripts.validation.evidence import GateResult
    from scripts.validation.pre_pr_pool import WorkerState
    from scripts.validation.pre_pr_pool_worker import Registry

fcntl = pytest.importorskip("fcntl", reason="the lock is an fcntl.flock")


@pytest.fixture(autouse=True)
def cache(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """Keep lock files out of the user's cache directory; start with no lock factory.

    Returns:
        The temporary cache directory for this test.
    """
    directory = tmp_path / "cache"
    monkeypatch.setenv("XDG_CACHE_HOME", str(directory))
    monkeypatch.setattr(checks_common, "fetch_lock", None)
    # Under CI the function returns before the fetch.
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    return directory


def _is_held(path: Path) -> bool:
    """True when another open file holds the lock on ``path``.

    Returns:
        True if a nonblocking acquisition failed because the lock was held.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return True
    finally:
        os.close(descriptor)
    return False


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

        expect_equal(checks_common._refresh_remote_base("origin/main", tmp_path), "")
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

        error = checks_common._refresh_remote_base("origin/main", tmp_path)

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
            checks_common._refresh_remote_base("main", tmp_path) is None,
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

        expect_equal(checks_common._refresh_remote_base("origin/main", tmp_path), "")
        expect_equal(held_during_fetch, [False])
        expect(not cache.exists(), "not cache.exists()")


class _Pool:
    """Stands in for ``GatePool``: starts nothing."""

    @staticmethod
    def submit(
        index: int, _inline: Callable[[], GateResult], _name: str = ""
    ) -> Callable[[], tuple[str, int]]:
        return lambda: ("pooled", index)


class TestWhichProcessesFetchInTurn:
    @pytest.fixture
    @staticmethod
    def pool(monkeypatch: pytest.MonkeyPatch) -> None:
        """A pool that opens for more than one job and runs no gate."""

        @contextlib.contextmanager
        def fake_open(
            _registry: Registry,
            _root: Path,
            _args: argparse.Namespace,
            jobs: int,
            _state: partial[WorkerState] | None = None,
        ) -> Generator[_Pool | None, None, None]:
            yield _Pool() if jobs > 1 else None

        monkeypatch.setattr(pre_pr_jobs, "open_gate_pool", fake_open)
        monkeypatch.setattr(pre_pr_jobs, "REWRITES_THE_TREE", frozenset())
        monkeypatch.delenv(pre_pr_sequence.FAST_STAGE_RAN_ENV, raising=False)
        monkeypatch.setattr(os, "process_cpu_count", lambda: 8)
        monkeypatch.setenv("SKIP_AUTOFIX", "1")

    @staticmethod
    def test_a_worker_sets_the_lock_factory_when_it_adopts_the_state(tmp_path: Path) -> None:
        pre_pr_jobs.adopt_base_ref_state(tmp_path, {}, frozenset(), frozenset())

        if checks_common.fetch_lock is None:
            pytest.fail("Expected a value for checks_common.fetch_lock, got None")

    @staticmethod
    @pytest.mark.usefixtures("pool")
    def test_the_caller_holds_the_lock_factory_while_the_pool_is_open() -> None:
        args = argparse.Namespace(quick=False, jobs=8)

        with pre_pr_jobs.started_gates(REPO_ROOT, args):
            inside = checks_common.fetch_lock

        if inside is None:
            pytest.fail("Expected a value for inside, got None")
        expect(checks_common.fetch_lock is None, "checks_common.fetch_lock is None")

    @staticmethod
    @pytest.mark.usefixtures("pool")
    def test_a_run_in_one_process_sets_no_lock_factory() -> None:
        args = argparse.Namespace(quick=False, jobs=1)

        with pre_pr_jobs.started_gates(REPO_ROOT, args):
            inside = checks_common.fetch_lock

        expect(inside is None, "inside is None")

    @staticmethod
    @pytest.mark.usefixtures("pool")
    def test_the_lock_factory_is_put_back_when_the_block_raises() -> None:
        args = argparse.Namespace(quick=False, jobs=8)

        message = "stop"
        with pytest.raises(RuntimeError, match="stop"), pre_pr_jobs.started_gates(REPO_ROOT, args):
            raise RuntimeError(message)

        expect(checks_common.fetch_lock is None, "checks_common.fetch_lock is None")

    @staticmethod
    @pytest.mark.usefixtures("pool")
    def test_the_first_fetch_of_the_caller_holds_the_lock(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        path = base_fetch_lock.lock_path(tmp_path)
        held_during_fetch: list[bool] = []

        def fake_git(_command: list[str], **_kwargs: dict[str, str] | int) -> tuple[int, str, str]:
            held_during_fetch.append(_is_held(path))
            return 0, "", ""

        def refresh(root: Path, _who: str) -> None:
            checks_common._refresh_remote_base("origin/main", root)

        @contextlib.contextmanager
        def opens_as_the_pool_does(
            _registry: Registry,
            _root: Path,
            _args: argparse.Namespace,
            _jobs: int,
            state: Callable[[], WorkerState],
        ) -> Generator[_Pool, None, None]:
            # ``pre_pr_pool.open_gate_pool`` computes the worker state before a worker starts.
            state()
            yield _Pool()

        monkeypatch.setattr(pre_pr_jobs, "open_gate_pool", opens_as_the_pool_does)
        monkeypatch.setattr(checks_common, "resolve_branch_base_ref", lambda _root: "origin/main")
        monkeypatch.setattr(checks_ci_parity, "_require_base_ref", refresh)
        monkeypatch.setattr(checks_common, "_run_subprocess", fake_git)

        with pre_pr_jobs.started_gates(tmp_path, argparse.Namespace(quick=False, jobs=8)):
            pass

        expect_equal(held_during_fetch, [True])
        expect(not _is_held(path), "not _is_held(path)")

    @staticmethod
    @pytest.mark.usefixtures("pool")
    def test_the_lock_factory_is_put_back_before_the_gates_run_when_no_pool_opens(
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        @contextlib.contextmanager
        def no_pool(
            _registry: Registry,
            _root: Path,
            _args: argparse.Namespace,
            _jobs: int,
            _state: Callable[[], WorkerState],
        ) -> Generator[None, None, None]:
            yield None

        monkeypatch.setattr(pre_pr_jobs, "open_gate_pool", no_pool)

        with pre_pr_jobs.started_gates(
            REPO_ROOT, argparse.Namespace(quick=False, jobs=8)
        ) as started:
            inside = checks_common.fetch_lock

        expect_equal(started, {})
        expect(inside is None, "inside is None")
