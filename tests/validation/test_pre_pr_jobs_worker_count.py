"""``pre_pr.py --jobs``: how many workers open, and when a run stays serial.

This file covers the worker count that ``pre_pr_jobs`` picks: the CPU limit,
the ``SKIP_AUTOFIX=1`` condition, and the gates that rewrite the tree. The
fixtures and ``drive`` come from ``pre_pr_jobs_drive``; the pool only records.

Coverage:

- positive: the hook keeps its workers when it defers the gate that rewrites
  the tree to CI.
- negative: ``--jobs`` without ``SKIP_AUTOFIX=1`` stays serial and says so; so
  does a run in which a gate that rewrites the tree will run.
- edge: no ``jobs`` attribute and ``--jobs 1`` open no pool and print no note;
  the worker count is held to the CPUs; each gate that rewrites the tree is a
  real gate that the hook defers; one of them on two rows still keeps the run
  serial.

Other files: ``test_pre_pr_jobs.py`` (which gates start), and
``test_pre_pr_jobs_writers.py`` (the tripwire for a new gate that writes).
"""

from __future__ import annotations

import os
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
        by_name = {gate.name: gate for gate in pre_pr_jobs.gates()}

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
