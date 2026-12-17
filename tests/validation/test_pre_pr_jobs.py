"""``pre_pr.py --jobs`` from the flag to the pool: what starts, and what stays serial.

This file covers the decisions in ``pre_pr_jobs``: the worker count and which
gates start. ``_drive`` joins ``started_gates`` and ``reading_started`` to the
real sequence loop the way ``pre_pr.main`` does, with a pool that only records.

Coverage:

- positive: every gate the loop runs was started, and the loop reads each one
  in table order; in each of the four modes (``--quick`` or not, in the
  pre-push hook or not) the started set is the set the loop runs.
- negative: ``--jobs`` without ``SKIP_AUTOFIX=1`` stays serial and says so; so
  does a run in which a gate that rewrites the tree will run.
- edge: no ``jobs`` attribute and ``--jobs 1`` open no pool and print no note; a
  deferred or quick-skipped gate is never started; the worker count is held to
  the CPUs; a gate name on two rows is never started, and both rows still run;
  each gate that rewrites the tree is a real gate that the hook defers.

Other files: ``test_pre_pr_pool.py`` (the worker processes),
``test_pre_pr_jobs_base_ref.py`` (the state a worker adopts),
``test_pre_pr_jobs_equivalence.py`` (serial against pooled through the real
runner), ``test_pre_pr_jobs_flag.py`` (the CLI flag and the lefthook job).
"""

from __future__ import annotations

import argparse
import contextlib
import os
import sys
from collections.abc import Callable, Generator
from pathlib import Path

import pytest

from scripts.validation.evidence import GateResult
from scripts.validation.pre_pr_state import ValidationState
from tests.lib.expectations import expect, expect_equal

REPO_ROOT = Path(__file__).resolve().parents[2]

# Import the way production imports (issue #2223), as the registry tests do.
_VALIDATION_DIR = REPO_ROOT / "scripts" / "validation"
if str(_VALIDATION_DIR) not in sys.path:
    sys.path.insert(0, str(_VALIDATION_DIR))
from typing import TYPE_CHECKING

import pre_pr_jobs
import pre_pr_sequence

if TYPE_CHECKING:
    from functools import partial

    from scripts.validation.pre_pr_pool import WorkerState
    from scripts.validation.pre_pr_pool_worker import Registry


class _RecordingPool:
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
def recording_pool(monkeypatch: pytest.MonkeyPatch) -> _RecordingPool:
    pool = _RecordingPool()

    @contextlib.contextmanager
    def fake_open(
        _registry: Registry,
        _root: Path,
        _args: argparse.Namespace,
        jobs: int,
        _state: partial[WorkerState] | None = None,
    ) -> Generator[_RecordingPool | None, None, None]:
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


def _drive(**flags: int | bool) -> _Seen:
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


def _passes(_repo_root: Path, _args: argparse.Namespace) -> bool:
    return True


@pytest.mark.usefixtures("no_rewriters")
class TestSequenceStartsGatesInThePool:
    @staticmethod
    def test_every_gate_is_started_and_read_in_table_order(
        recording_pool: _RecordingPool, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("SKIP_AUTOFIX", "1")

        seen = _drive(jobs=8)

        names = [gate.name for gate in pre_pr_sequence.gates()]
        expect_equal(recording_pool.started, list(range(len(names))))
        expect_equal(recording_pool.names, names)
        expect_equal([name for name, _cb, _skip in seen], names)
        expect_equal(
            [cb() for _name, cb, _skip in seen], [("pooled", i) for i in range(len(names))]
        )

    @staticmethod
    def test_a_name_on_two_rows_is_never_started_and_both_rows_still_run(
        recording_pool: _RecordingPool, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        gate = pre_pr_sequence.Gate
        table = (gate("Twice", _passes), gate("Once", _passes), gate("Twice", _passes))
        monkeypatch.setattr(pre_pr_sequence, "_SEQUENCE", table)
        monkeypatch.setenv("SKIP_AUTOFIX", "1")

        seen = _drive(jobs=8)

        expect_equal(recording_pool.names, ["Once"])
        expect_equal([name for name, _cb, _skip in seen], ["Twice", "Once", "Twice"])
        # Each ``Twice`` row runs the callback the loop gave it, in this process.
        expect_equal([cb() for _name, cb, _skip in seen], [True, ("pooled", 1), True])

    @staticmethod
    @pytest.mark.parametrize("quick", [False, True])
    @pytest.mark.parametrize("in_the_hook", [False, True])
    def test_the_started_set_is_the_set_the_loop_runs(
        recording_pool: _RecordingPool,
        monkeypatch: pytest.MonkeyPatch,
        *,
        quick: bool,
        in_the_hook: bool,
    ) -> None:
        monkeypatch.setenv("SKIP_AUTOFIX", "1")
        if in_the_hook:
            monkeypatch.setenv(pre_pr_sequence.FAST_STAGE_RAN_ENV, "1")

        seen = _drive(jobs=8, quick=quick)

        # The loop decides what runs; the started rows must be the same ones.
        run_by_the_loop = [name for name, _cb, skip in seen if not skip]
        expect(run_by_the_loop, "run_by_the_loop")
        expect_equal(recording_pool.names, run_by_the_loop)
        deferred = {g.name for g in pre_pr_sequence.gates() if g.already_run_by or g.ci_owned_by}
        expect(deferred, "deferred")
        # The hook defers these gates; outside the hook they run.
        expect(
            deferred.isdisjoint(recording_pool.names) is in_the_hook,
            "deferred.isdisjoint(recording_pool.names) is in_the_hook",
        )

    @staticmethod
    def test_a_quick_skipped_gate_is_never_started_and_is_still_recorded(
        recording_pool: _RecordingPool, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("SKIP_AUTOFIX", "1")

        seen = _drive(jobs=8, quick=True)

        quick = {i for i, gate in enumerate(pre_pr_sequence.gates()) if gate.skip_when_quick}
        expect(quick, "quick")
        expect(
            set(recording_pool.started).isdisjoint(quick),
            "set(recording_pool.started).isdisjoint(quick)",
        )
        expect_equal(
            {name for name, _cb, skip in seen if skip},
            {pre_pr_sequence.gates()[i].name for i in quick},
        )

    @staticmethod
    def test_the_pool_gets_the_base_ref_state_for_this_checkout(
        recording_pool: _RecordingPool, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("SKIP_AUTOFIX", "1")

        _drive(jobs=8)

        (worker_state,) = recording_pool.worker_states
        expect(
            worker_state.func is pre_pr_jobs.base_ref_worker_state,
            "worker_state.func is pre_pr_jobs.base_ref_worker_state",
        )
        expect_equal(worker_state.args, (REPO_ROOT,))


class TestWorkerCount:
    @staticmethod
    def test_no_jobs_attribute_runs_every_gate_in_this_process(
        recording_pool: _RecordingPool,
    ) -> None:
        _drive()

        expect_equal(recording_pool.opened, [1])
        expect_equal(recording_pool.started, [])

    @staticmethod
    @pytest.mark.parametrize("autofix", [None, "0", ""])
    def test_jobs_without_skip_autofix_stays_serial_and_says_so(
        recording_pool: _RecordingPool,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
        autofix: str | None,
    ) -> None:
        if autofix is None:
            monkeypatch.delenv("SKIP_AUTOFIX", raising=False)
        else:
            monkeypatch.setenv("SKIP_AUTOFIX", autofix)

        _drive(jobs=8)

        expect_equal(recording_pool.opened, [1])
        expect_equal(recording_pool.started, [])
        expect(
            "--jobs needs SKIP_AUTOFIX=1" in capsys.readouterr().err,
            '"--jobs needs SKIP_AUTOFIX=1" in capsys.readouterr().err',
        )

    @staticmethod
    def test_one_job_prints_no_note(
        recording_pool: _RecordingPool,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        monkeypatch.delenv("SKIP_AUTOFIX", raising=False)

        _drive(jobs=1)

        expect_equal(capsys.readouterr().err, "")
        expect_equal(recording_pool.opened, [1])

    @staticmethod
    @pytest.mark.usefixtures("no_rewriters")
    @pytest.mark.parametrize(("cpus", "workers"), [(64, 8), (8, 8), (2, 2), (1, 1), (None, 1)])
    def test_the_worker_count_is_held_to_the_cpus(
        recording_pool: _RecordingPool,
        monkeypatch: pytest.MonkeyPatch,
        cpus: int | None,
        workers: int,
    ) -> None:
        monkeypatch.setenv("SKIP_AUTOFIX", "1")
        monkeypatch.setattr(os, "process_cpu_count", lambda: cpus)

        _drive(jobs=8)

        expect_equal(recording_pool.opened, [workers])


class TestGatesThatRewriteTheTree:
    @staticmethod
    def test_each_one_is_a_gate_that_the_hook_defers() -> None:
        by_name = {gate.name: gate for gate in pre_pr_sequence.gates()}

        expect(pre_pr_jobs.REWRITES_THE_TREE, "pre_pr_jobs.REWRITES_THE_TREE")
        for name in pre_pr_jobs.REWRITES_THE_TREE:
            # A renamed gate would leave this set naming nothing.
            expect(name in by_name, "name in by_name")
            expect(
                by_name[name].already_run_by or by_name[name].ci_owned_by,
                "by_name[name].already_run_by or by_name[name].ci_owned_by",
            )

    @staticmethod
    @pytest.mark.parametrize(("in_the_hook", "workers"), [(False, 1), (True, 8)])
    def test_a_run_in_which_one_will_run_stays_serial_and_says_so(
        recording_pool: _RecordingPool,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
        *,
        in_the_hook: bool,
        workers: int,
    ) -> None:
        monkeypatch.setenv("SKIP_AUTOFIX", "1")
        if in_the_hook:
            # The hook defers the gate to CI, so the hook keeps its workers.
            monkeypatch.setenv(pre_pr_sequence.FAST_STAGE_RAN_ENV, "1")

        _drive(jobs=8)

        expect_equal(recording_pool.opened, [workers])
        expect(
            bool(recording_pool.started) is in_the_hook,
            "bool(recording_pool.started) is in_the_hook",
        )
        note = "Generated Artifact Staleness rewrites files while it runs"
        expect(
            (note in capsys.readouterr().err) is not in_the_hook,
            "(note in capsys.readouterr().err) is not in_the_hook",
        )

    @staticmethod
    def test_one_on_two_rows_still_keeps_the_run_serial(
        recording_pool: _RecordingPool, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # A name on two rows is never started, and both rows still run here.
        gate = pre_pr_sequence.Gate
        (rewriter,) = pre_pr_jobs.REWRITES_THE_TREE
        table = (gate(rewriter, _passes), gate("Other", _passes), gate(rewriter, _passes))
        monkeypatch.setattr(pre_pr_sequence, "_SEQUENCE", table)
        monkeypatch.setenv("SKIP_AUTOFIX", "1")

        _drive(jobs=8)

        expect_equal(recording_pool.opened, [1])
