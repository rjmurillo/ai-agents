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
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from scripts.validation.pre_pr_state import ValidationState

REPO_ROOT = Path(__file__).resolve().parents[2]

# Import the way production imports (issue #2223), as the registry tests do.
_VALIDATION_DIR = REPO_ROOT / "scripts" / "validation"
if str(_VALIDATION_DIR) not in sys.path:
    sys.path.insert(0, str(_VALIDATION_DIR))
import pre_pr_jobs
import pre_pr_sequence


class _RecordingPool:
    """Stands in for ``GatePool``: records what the sequence starts."""

    def __init__(self) -> None:
        self.started: list[int] = []
        self.names: list[str] = []
        self.opened: list[int] = []
        self.worker_states: list[Any] = []

    def submit(
        self, index: int, _inline: Callable[[], object], name: str = ""
    ) -> Callable[[], object]:
        self.started.append(index)
        self.names.append(name)
        return lambda: ("pooled", index)


@pytest.fixture
def recording_pool(monkeypatch: pytest.MonkeyPatch) -> _RecordingPool:
    pool = _RecordingPool()

    @contextlib.contextmanager
    def fake_open(
        _registry: object, _root: Path, _args: object, jobs: int, _state: object = None
    ) -> Iterator[_RecordingPool | None]:
        pool.opened.append(jobs)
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
    monkeypatch.setattr(pre_pr_jobs, "_REWRITES_THE_TREE", frozenset())


_Seen = list[tuple[str, Callable[[], object], bool]]


def _drive(**flags: object) -> _Seen:
    """Run the real sequence, joined to the pool as ``pre_pr.main`` joins it.

    The runner records each callback the loop hands it.
    """
    seen: _Seen = []

    def fake_run_validation(
        name: str, _state: object, callback: Callable[[], object], skip: bool = False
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
    def test_every_gate_is_started_and_read_in_table_order(
        self, recording_pool: _RecordingPool, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("SKIP_AUTOFIX", "1")

        seen = _drive(jobs=8)

        names = [gate.name for gate in pre_pr_sequence._SEQUENCE]
        assert recording_pool.started == list(range(len(names)))
        assert recording_pool.names == names
        assert [name for name, _cb, _skip in seen] == names
        assert [cb() for _name, cb, _skip in seen] == [("pooled", i) for i in range(len(names))]

    def test_gate_names_are_unique_because_a_result_is_read_by_name(self) -> None:
        names = [gate.name for gate in pre_pr_sequence._SEQUENCE]

        assert len(set(names)) == len(names)

    def test_a_name_on_two_rows_is_never_started_and_both_rows_still_run(
        self, recording_pool: _RecordingPool, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        gate = pre_pr_sequence._Gate
        table = (gate("Twice", _passes), gate("Once", _passes), gate("Twice", _passes))
        monkeypatch.setattr(pre_pr_sequence, "_SEQUENCE", table)
        monkeypatch.setenv("SKIP_AUTOFIX", "1")

        seen = _drive(jobs=8)

        assert recording_pool.names == ["Once"]
        assert [name for name, _cb, _skip in seen] == ["Twice", "Once", "Twice"]
        # Each ``Twice`` row runs the callback the loop gave it, in this process.
        assert [cb() for _name, cb, _skip in seen] == [True, ("pooled", 1), True]

    @pytest.mark.parametrize("quick", [False, True])
    @pytest.mark.parametrize("in_the_hook", [False, True])
    def test_the_started_set_is_the_set_the_loop_runs(
        self,
        recording_pool: _RecordingPool,
        monkeypatch: pytest.MonkeyPatch,
        quick: bool,
        in_the_hook: bool,
    ) -> None:
        monkeypatch.setenv("SKIP_AUTOFIX", "1")
        if in_the_hook:
            monkeypatch.setenv(pre_pr_sequence.FAST_STAGE_RAN_ENV, "1")

        seen = _drive(jobs=8, quick=quick)

        # The loop decides what runs; ``_to_start`` must reach the same answer.
        run_by_the_loop = [name for name, _cb, skip in seen if not skip]
        assert run_by_the_loop
        assert recording_pool.names == run_by_the_loop

    def test_a_deferred_gate_is_never_started(
        self, recording_pool: _RecordingPool, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("SKIP_AUTOFIX", "1")
        monkeypatch.setenv(pre_pr_sequence.FAST_STAGE_RAN_ENV, "1")

        seen = _drive(jobs=8)

        deferred = {
            index
            for index, gate in enumerate(pre_pr_sequence._SEQUENCE)
            if gate.already_run_by or gate.ci_owned_by
        }
        assert deferred
        assert set(recording_pool.started) == set(range(len(pre_pr_sequence._SEQUENCE))) - deferred
        assert len(seen) == len(pre_pr_sequence._SEQUENCE) - len(deferred)

    def test_a_quick_skipped_gate_is_never_started_and_is_still_recorded(
        self, recording_pool: _RecordingPool, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("SKIP_AUTOFIX", "1")

        seen = _drive(jobs=8, quick=True)

        quick = {i for i, gate in enumerate(pre_pr_sequence._SEQUENCE) if gate.skip_when_quick}
        assert quick
        assert set(recording_pool.started).isdisjoint(quick)
        assert {name for name, _cb, skip in seen if skip} == {
            pre_pr_sequence._SEQUENCE[i].name for i in quick
        }

    def test_the_pool_gets_the_base_ref_state_for_this_checkout(
        self, recording_pool: _RecordingPool, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("SKIP_AUTOFIX", "1")

        _drive(jobs=8)

        (worker_state,) = recording_pool.worker_states
        assert worker_state.func is pre_pr_jobs.base_ref_worker_state
        assert worker_state.args == (REPO_ROOT,)


class TestWorkerCount:
    def test_no_jobs_attribute_runs_every_gate_in_this_process(
        self, recording_pool: _RecordingPool
    ) -> None:
        _drive()

        assert recording_pool.opened == [1]
        assert recording_pool.started == []

    @pytest.mark.parametrize("autofix", [None, "0", ""])
    def test_jobs_without_skip_autofix_stays_serial_and_says_so(
        self,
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

        assert recording_pool.opened == [1]
        assert recording_pool.started == []
        assert "--jobs needs SKIP_AUTOFIX=1" in capsys.readouterr().err

    def test_one_job_prints_no_note(
        self,
        recording_pool: _RecordingPool,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        monkeypatch.delenv("SKIP_AUTOFIX", raising=False)

        _drive(jobs=1)

        assert capsys.readouterr().err == ""

    @pytest.mark.usefixtures("no_rewriters")
    @pytest.mark.parametrize(("cpus", "workers"), [(64, 8), (8, 8), (2, 2), (1, 1), (None, 1)])
    def test_the_worker_count_is_held_to_the_cpus(
        self,
        recording_pool: _RecordingPool,
        monkeypatch: pytest.MonkeyPatch,
        cpus: int | None,
        workers: int,
    ) -> None:
        monkeypatch.setenv("SKIP_AUTOFIX", "1")
        monkeypatch.setattr(os, "process_cpu_count", lambda: cpus)

        _drive(jobs=8)

        assert recording_pool.opened == [workers]


class TestGatesThatRewriteTheTree:
    def test_each_one_is_a_gate_that_the_hook_defers(self) -> None:
        by_name = {gate.name: gate for gate in pre_pr_sequence._SEQUENCE}

        assert pre_pr_jobs._REWRITES_THE_TREE
        for name in pre_pr_jobs._REWRITES_THE_TREE:
            # A renamed gate would leave this set naming nothing.
            assert name in by_name
            assert by_name[name].already_run_by or by_name[name].ci_owned_by

    def test_a_run_in_which_one_will_run_stays_serial_and_says_so(
        self,
        recording_pool: _RecordingPool,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        monkeypatch.setenv("SKIP_AUTOFIX", "1")

        _drive(jobs=8)

        assert recording_pool.opened == [1]
        assert recording_pool.started == []
        note = capsys.readouterr().err
        assert "Generated Artifact Staleness rewrites files while it runs" in note

    def test_the_hook_defers_it_and_keeps_its_workers(
        self,
        recording_pool: _RecordingPool,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        monkeypatch.setenv("SKIP_AUTOFIX", "1")
        monkeypatch.setenv(pre_pr_sequence.FAST_STAGE_RAN_ENV, "1")

        _drive(jobs=8)

        assert recording_pool.opened == [8]
        assert recording_pool.started
        assert "rewrites files" not in capsys.readouterr().err


class TestReadingStarted:
    """The wrapped runner hands the loop's gate to the real runner, started or not."""

    @staticmethod
    def _runner(
        calls: list[tuple[str, object, object, bool]], verdict: bool
    ) -> Callable[..., bool]:
        def run(
            name: str, state: object, callback: Callable[[], object], skip: bool = False
        ) -> bool:
            calls.append((name, state, callback(), skip))
            return verdict

        return run

    def test_a_started_gate_returns_the_worker_result(self) -> None:
        calls: list[tuple[str, object, object, bool]] = []
        run = pre_pr_jobs.reading_started(self._runner(calls, True), {"Gate": lambda: False})

        assert run("Gate", "state", lambda: True) is True
        assert calls == [("Gate", "state", False, False)]

    def test_a_gate_that_was_not_started_runs_the_callback_the_loop_gave(self) -> None:
        calls: list[tuple[str, object, object, bool]] = []
        run = pre_pr_jobs.reading_started(self._runner(calls, True), {"Gate": lambda: False})

        run("Other", "state", lambda: True)

        assert calls == [("Other", "state", True, False)]

    def test_the_skip_flag_and_the_runner_verdict_pass_through(self) -> None:
        calls: list[tuple[str, object, object, bool]] = []
        run = pre_pr_jobs.reading_started(self._runner(calls, False), {})

        assert run("Gate", "state", lambda: True, skip=True) is False
        assert calls == [("Gate", "state", True, True)]
