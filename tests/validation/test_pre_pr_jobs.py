"""``pre_pr.py --jobs`` from the flag to the pool: which gates start.

This file covers the decisions in ``pre_pr_jobs`` about which gates start.
``drive`` in ``pre_pr_jobs_drive`` joins ``started_gates`` and
``reading_started`` to the real sequence loop the way ``pre_pr.main`` does,
with a pool that only records.

Coverage:

- positive: every gate the loop runs was started, and the loop reads each one
  in table order; in each of the four modes (``--quick`` or not, in the
  pre-push hook or not) the started set is the set the loop runs.
- edge: a deferred or quick-skipped gate is never started; a gate name on two
  rows is never started, and both rows still run.

Other files: ``test_pre_pr_jobs_worker_count.py`` (the worker count and the
serial fallbacks), ``test_pre_pr_pool.py`` (the worker processes),
``test_pre_pr_jobs_base_ref.py`` (the state a worker adopts),
``test_pre_pr_jobs_equivalence.py`` (serial against pooled through the real
runner), ``test_pre_pr_jobs_flag.py`` (the CLI flag and the lefthook job).
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from tests.lib.expectations import expect, expect_equal
from tests.validation import pre_pr_jobs_drive
from tests.validation.pre_pr_jobs_drive import RecordingPool as _RecordingPool
from tests.validation.pre_pr_jobs_drive import drive as _drive
from tests.validation.pre_pr_jobs_drive import passes as _passes

REPO_ROOT = Path(__file__).resolve().parents[2]

# Import the way production imports (issue #2223), as the registry tests do.
_VALIDATION_DIR = REPO_ROOT / "scripts" / "validation"
if str(_VALIDATION_DIR) not in sys.path:
    sys.path.insert(0, str(_VALIDATION_DIR))
import pre_pr_jobs
import pre_pr_sequence

# pytest finds a fixture by its name in the test module.
recording_pool = pre_pr_jobs_drive.recording_pool
no_rewriters = pre_pr_jobs_drive.no_rewriters


@pytest.mark.usefixtures("no_rewriters")
class TestSequenceStartsGatesInThePool:
    @staticmethod
    def test_every_gate_is_started_and_read_in_table_order(
        recording_pool: _RecordingPool, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("SKIP_AUTOFIX", "1")

        seen = _drive(jobs=8)

        names = [gate.name for gate in pre_pr_jobs.gates()]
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
        deferred = {g.name for g in pre_pr_jobs.gates() if g.already_run_by or g.ci_owned_by}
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

        quick = {i for i, gate in enumerate(pre_pr_jobs.gates()) if gate.skip_when_quick}
        expect(quick, "quick")
        expect(
            set(recording_pool.started).isdisjoint(quick),
            "set(recording_pool.started).isdisjoint(quick)",
        )
        expect_equal(
            {name for name, _cb, skip in seen if skip},
            {pre_pr_jobs.gates()[i].name for i in quick},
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
