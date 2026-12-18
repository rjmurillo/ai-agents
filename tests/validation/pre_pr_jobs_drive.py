"""Helpers shared by the ``test_pre_pr_jobs*.py`` files that drive the sequence.

``drive`` joins ``started_gates`` and ``reading_started`` to the real sequence
loop the way ``pre_pr.main`` does, with a pool that only records. The two
fixtures put that pool in place of the real one. A test file binds each
fixture to its own name, so pytest finds it there.

This module puts ``scripts/validation`` on the import path and imports
``pre_pr_jobs`` and ``pre_pr_sequence`` by their bare names, the way production
imports them (issue #2223). A test file takes the two modules from here, so
the test and the driver patch the same module objects.
"""

from __future__ import annotations

import argparse
import contextlib
import os
import sys
from collections.abc import Callable, Generator
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from scripts.validation.evidence import GateResult
from scripts.validation.pre_pr_state import ValidationState

REPO_ROOT = Path(__file__).resolve().parents[2]

# Import the way production imports (issue #2223), as the registry tests do.
_VALIDATION_DIR = REPO_ROOT / "scripts" / "validation"
if str(_VALIDATION_DIR) not in sys.path:
    sys.path.insert(0, str(_VALIDATION_DIR))

import pre_pr_jobs
import pre_pr_sequence

__all__ = [
    "REPO_ROOT",
    "RecordingPool",
    "drive",
    "no_rewriters",
    "passes",
    "pre_pr_jobs",
    "pre_pr_sequence",
    "recording_pool",
]

if TYPE_CHECKING:
    from functools import partial

    from scripts.validation.pre_pr_pool import WorkerState
    from scripts.validation.pre_pr_pool_worker import Registry


class RecordingPool:
    """Stands in for ``GatePool``: records what the sequence starts."""

    def __init__(self) -> None:
        self.submissions: list[tuple[int, str]] = []
        self.opened: list[int] = []
        self.worker_states: list[partial[WorkerState]] = []

    @property
    def started(self) -> list[int]:
        return [index for index, _name in self.submissions]

    @property
    def names(self) -> list[str]:
        return [name for _index, name in self.submissions]

    def submit(
        self, index: int, _inline: Callable[[], GateResult], name: str = ""
    ) -> Callable[[], tuple[str, int]]:
        self.submissions.append((index, name))
        return lambda: ("pooled", index)


@pytest.fixture
def recording_pool(monkeypatch: pytest.MonkeyPatch) -> RecordingPool:
    pool = RecordingPool()

    @contextlib.contextmanager
    def fake_open(
        _registry: Registry,
        _root: Path,
        _args: argparse.Namespace,
        jobs: int,
        _state: partial[WorkerState] | None = None,
    ) -> Generator[RecordingPool | None, None, None]:
        pool.opened.append(jobs)
        if _state is not None:
            pool.worker_states.append(_state)
        yield pool if jobs > 1 else None

    monkeypatch.setattr(pre_pr_jobs, "open_gate_pool", fake_open)
    monkeypatch.delenv(pre_pr_sequence.FAST_STAGE_RAN_ENV, raising=False)
    # The worker count is held to the CPUs; a small runner must not change a test.
    monkeypatch.setattr(os, "process_cpu_count", lambda: 8)
    return pool


@pytest.fixture
def no_rewriters(monkeypatch: pytest.MonkeyPatch) -> None:
    """Outside the hook a gate that rewrites the tree runs, which keeps a run serial."""
    monkeypatch.setattr(pre_pr_jobs, "REWRITES_THE_TREE", frozenset())


_Seen = list[tuple[str, Callable[[], GateResult | tuple[str, int]], bool]]


def drive(**flags: int | bool) -> _Seen:
    """Run the real sequence, joined to the pool as ``pre_pr.main`` joins it.

    The runner records each callback the loop hands it.

    Returns:
        Every callback and skip flag in the order the loop reported them.
    """
    seen: _Seen = []

    def fake_run_validation(
        name: str,
        _state: ValidationState,
        callback: Callable[[], GateResult | tuple[str, int]],
        *,
        skip: bool = False,
    ) -> bool:
        seen.append((name, callback, bool(skip)))
        return True

    args = argparse.Namespace(**{"quick": False, **flags})
    with pre_pr_jobs.started_gates(REPO_ROOT, args) as started:
        runner = pre_pr_jobs.reading_started(fake_run_validation, started)
        pre_pr_sequence.run_all_validations(REPO_ROOT, args, ValidationState(), runner)
    return seen


def passes(_repo_root: Path, _args: argparse.Namespace) -> bool:
    return True
