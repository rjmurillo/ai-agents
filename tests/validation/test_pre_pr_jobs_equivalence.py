"""``pre_pr.py --jobs N`` reports what ``--jobs 1`` reports.

The other ``--jobs`` tests replace one side of the join: the pool records, or
the runner records. This file replaces neither. Real gates run in real
spawned workers, the real ``pre_pr.run_validation`` records them, and
the real loop in ``pre_pr_sequence.run_all_validations`` decides the order and
the skips. The same table then runs with one job, and the two runs must agree
on every recorded outcome, on both output streams, and on the counters.

The table is ``pre_pr_equivalence_gates.GATES``: a pass, a fail, a raise, an
absent script, output on both streams, and each kind of skip.

Coverage:

- positive: in the pre-push hook, with and without ``--compact`` and
  ``--quick``, the pooled run and the serial run record the same outcomes in
  the same order and print the same lines.
- negative: a failing gate, a raising gate, and a gate with no script each
  reach the runner as they do in the serial run, so none is lost in a worker.
- edge: the pooled run really used workers (every started gate is a
  ``PooledGate`` and no note reports a missing result); a deferred gate runs
  in no process.

One difference is known and is not covered here: a gate whose child process
writes to the inherited descriptor, not to a pipe the gate reads. A worker
holds that output with the gate's own; the serial runner's ``HeldOutput``
holds only what Python prints. ``test_pre_pr_pool.py`` covers the worker side.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple

import pytest

from scripts.validation import pre_pr
from scripts.validation.pre_pr_pooled_gate import PooledGate
from scripts.validation.pre_pr_state import ValidationState
from tests.lib.expectations import expect, expect_equal
from tests.validation import pre_pr_equivalence_gates as table
from tests.validation.pre_pr_pool_helpers import POOL_STARTS

REPO_ROOT = Path(__file__).resolve().parents[2]

# Import the way production imports (issue #2223), as the registry tests do.
_VALIDATION_DIR = REPO_ROOT / "scripts" / "validation"
if str(_VALIDATION_DIR) not in sys.path:
    sys.path.insert(0, str(_VALIDATION_DIR))
import pre_pr_jobs
import pre_pr_sequence

# The one part of the report that may differ between two runs: a run time.
_RUN_TIME = re.compile(r"completed in \d+\.\d+s")


class _Report(NamedTuple):
    """What one run leaves behind, with run times removed."""

    outcomes: tuple[tuple[str, str, str, str, int | None, int | None], ...]
    counters: tuple[int, ...]
    printed: str
    errors: str
    pool: dict[str, int | list[str]]


_Run = Callable[..., _Report]


@pytest.fixture
def run(monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str]) -> _Run:
    """Return a function that runs the table once and reports what it left behind.

    Returns:
        A runner that normalizes only elapsed times.
    """
    monkeypatch.setattr(pre_pr_sequence, "_SEQUENCE", table.GATES)
    monkeypatch.setenv("SKIP_AUTOFIX", "1")
    monkeypatch.setenv(pre_pr_sequence.FAST_STAGE_RAN_ENV, "1")
    monkeypatch.setattr(os, "process_cpu_count", lambda: 8)
    # The real state queries ``gh``; these gates read no base ref.
    monkeypatch.setattr(pre_pr_jobs, "base_ref_worker_state", lambda _root: (None, ()))

    def run_once(jobs: int, *, compact: bool, quick: bool) -> _Report:
        args = argparse.Namespace(quick=quick, jobs=jobs)
        state = ValidationState(compact=compact)
        use = pre_pr_jobs.PoolUse()
        capfd.readouterr()
        with pre_pr_jobs.started_gates(REPO_ROOT, args, table.REGISTRY, use) as started:
            if jobs > 1:
                expect(started, "started")
                expect(
                    all(isinstance(gate, PooledGate) for gate in started.values()),
                    "all(isinstance(gate, PooledGate) for gate in started.values())",
                )
            runner = pre_pr_jobs.reading_started(pre_pr.run_validation, started)
            pre_pr_sequence.run_all_validations(REPO_ROOT, args, state, runner)
        printed, errors = capfd.readouterr()
        outcomes = tuple(
            (
                record.name,
                record.status,
                record.message,
                getattr(record.outcome, "reason", ""),
                getattr(record.outcome, "examined", None),
                getattr(record.outcome, "findings", None),
            )
            for record in state.results
        )
        counters = (state.total, state.passed, state.failed, state.skipped, state.blocked)
        printed = _RUN_TIME.sub("completed in <time>", printed)
        return _Report(outcomes, counters, printed, errors, use.summary())

    return run_once


_WORKERS = pytest.mark.skipif(not POOL_STARTS, reason="the pool starts no worker here")


@pytest.mark.skipif(
    os.name != "posix",
    reason="no POSIX workers, so --jobs runs serially",
)
class TestThePooledRunReportsWhatTheSerialRunReports:
    @staticmethod
    @_WORKERS
    @pytest.mark.parametrize("quick", [False, True])
    @pytest.mark.parametrize("compact", [False, True])
    def test_outcomes_output_and_counters_agree(run: _Run, *, compact: bool, quick: bool) -> None:
        serial = run(1, compact=compact, quick=quick)
        pooled = run(3, compact=compact, quick=quick)

        expect_equal(pooled.outcomes, serial.outcomes)
        expect_equal(pooled.counters, serial.counters)
        expect_equal(pooled.printed, serial.printed)
        expect_equal(pooled.errors, serial.errors)

    @staticmethod
    def test_the_serial_run_has_every_kind_of_outcome(run: _Run) -> None:
        # The comparison above proves nothing on a table where every gate
        # passes, so pin what the serial side holds.
        serial = run(1, compact=False, quick=True)

        by_name = {name: (status, reason) for name, status, _message, reason, *_ in serial.outcomes}
        counts = {name: tuple(rest) for name, _status, _message, _reason, *rest in serial.outcomes}
        expect_equal(
            [name for name, *_rest in serial.outcomes], [gate.name for gate in table.GATES]
        )
        expect_equal(by_name["Passes"][0], "PASS")
        expect_equal(by_name["Fails With An Outcome"][0], "FAIL")
        expect_equal(by_name["Fails With Counts"][0], "FAIL")
        expect_equal(counts["Fails With Counts"], table.FAILS_WITH_COUNTS)
        expect_equal(by_name["Fails With False"][0], "FAIL")
        expect_equal(by_name["Raises"], ("FAIL", pre_pr.REASON_VALIDATOR_RAISED))
        expect_equal(by_name["Has No Script"], ("SKIP", pre_pr.REASON_SCRIPT_ABSENT))
        expect_equal(by_name["Skipped When Quick"], ("SKIP", pre_pr.REASON_QUICK_MODE))
        expect_equal({by_name[name][0] for name in table.DEFERRED}, {"SKIP"})
        expect("warning on stderr\n" in serial.errors, '"warning on stderr\\n" in serial.errors')
        expect(
            "line from a child process\n" in serial.printed,
            '"line from a child process\\n" in serial.printed',
        )

    @staticmethod
    @_WORKERS
    def test_no_gate_of_the_pooled_run_fell_back_to_this_process(run: _Run) -> None:
        pooled = run(3, compact=False, quick=False)

        expect("NOTE:" not in pooled.errors, '"NOTE:" not in pooled.errors')
        expect_equal(pooled.pool["workers"], 3)
        expect_equal(pooled.pool["gates_run_in_caller"], [])
        expect(pooled.pool["gates_offered"], "The pool was offered no gate")

    @staticmethod
    def test_the_serial_run_reports_no_workers(run: _Run) -> None:
        serial = run(1, compact=False, quick=False)

        expect_equal(serial.pool, {"workers": 0, "gates_offered": 0, "gates_run_in_caller": []})
