"""``pre_pr.py --jobs``: which processes fetch the base ref in turn.

``pre_pr_jobs.started_gates`` sets ``checks_common.fetch_lock`` in the caller
while the pool is open, and a worker sets it when it adopts the caller's state.
The pool is replaced by one that starts nothing, so no test starts a worker.

Coverage:

- positive: a worker sets the lock factory when it adopts the caller's state;
  the caller holds the lock factory while the pool is open, and its first
  fetch, which the pool starts when it computes the worker state, holds the
  lock.
- negative: a run in one process sets no lock factory.
- edge: the caller's lock factory is put back when the pool closes, also when
  the block raises, and before the gates run when no pool opens for a run that
  asked for workers.

Other files: ``test_pre_pr_jobs_fetch_turn.py`` (the fetch itself, with and
without a lock factory) and ``test_base_fetch_lock_race.py`` (real processes
that fetch at one time).
"""

from __future__ import annotations

import argparse
import contextlib
import os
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

pytest.importorskip("fcntl", reason="the lock is an fcntl.flock")


# pytest finds a fixture by its name in the test module. This one is autouse.
cache = fetch_turn_helpers.cache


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
            _refresh_remote_base("origin/main", root)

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
