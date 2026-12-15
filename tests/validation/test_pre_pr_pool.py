"""``pre_pr.py --jobs`` runs gates in worker processes and drops none of them.

The pre-push ``pre-pr-validation`` job ran 137 gates one after another:
142.6s of wall clock on a 48-CPU host on 2026-12-15, the largest part of a
push. ``pre_pr_pool`` starts each gate in a worker process, and the runner
still reads the results in sequence order.

The tests in ``TestRealWorkers`` start real ``forkserver`` workers on the gate
table in ``pre_pr_pool_gates.py``, because the claims are about a process
boundary: output held in another process, an exception raised in this one, a
dead worker. The rest replace the pool or the worker with a fake.

Coverage:

- positive: a worker returns the same value the gate returns in this process;
  its output, a child process's output included, prints only when the caller
  asks for the result; the runner records the worker's run time; the sequence
  starts every gate that will run and keeps the table order.
- negative: a gate's raise, ``SystemExit`` included, is raised in the caller; a
  dead worker, a result that cannot cross the process boundary, and a pool that
  refuses work all run the gate in the caller, so no failure mode loses a gate;
  ``--jobs`` without ``SKIP_AUTOFIX=1`` stays serial and says so.
- edge: ``--jobs 1`` and a platform with no ``forkserver`` open no pool; a
  deferred or quick-skipped gate is never started; the worker restores the
  standard output descriptor; standard error is not held.
- integration: the lefthook pre-push job passes ``--jobs`` and sets the
  ``SKIP_AUTOFIX=1`` it needs.
"""

from __future__ import annotations

import argparse
import contextlib
import multiprocessing
import os
import re
import sys
from collections.abc import Callable, Iterator
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

from scripts.validation import pre_pr, pre_pr_pool
from scripts.validation.evidence import CheckOutcome, EvidenceState
from scripts.validation.pre_pr_state import ValidationState
from tests.validation import pre_pr_pool_gates as gates

REPO_ROOT = Path(__file__).resolve().parents[2]

# Import the way production imports (issue #2223), as the registry tests do.
_VALIDATION_DIR = REPO_ROOT / "scripts" / "validation"
if str(_VALIDATION_DIR) not in sys.path:
    sys.path.insert(0, str(_VALIDATION_DIR))
import pre_pr_sequence

_ARGS = argparse.Namespace(quick=False)
_INLINE_VALUE = CheckOutcome.passed("ran in the caller", revision="HEAD", scope="one gate")


def _inline() -> CheckOutcome:
    return _INLINE_VALUE


@contextlib.contextmanager
def _pool(jobs: int = 2, args: argparse.Namespace = _ARGS) -> Iterator[pre_pr_pool.GatePool]:
    with pre_pr_pool.open_gate_pool(gates.REGISTRY, REPO_ROOT, args, jobs) as pool:
        assert pool is not None
        yield pool


class TestRealWorkers:
    """Claims about the process boundary, checked with real worker processes."""

    def test_a_worker_returns_the_gate_value_and_holds_its_output(
        self, capfd: pytest.CaptureFixture[str]
    ) -> None:
        with _pool() as pool:
            passing = pool.submit(gates.PASSES, _inline)
            failing = pool.submit(gates.FAILS_WITH_OUTCOME, _inline)

            # Nothing prints until the caller asks, in the order it asks.
            failed = failing()
            assert capfd.readouterr().out == "docs/probe.md:3 finding\n"
            assert passing() is True
            assert capfd.readouterr().out == f"[OK] scanned {REPO_ROOT.name}\n"

        assert isinstance(failed, CheckOutcome)
        assert (failed.state, failed.detail) == (EvidenceState.FAIL, gates.FAILED_DETAIL)

    def test_a_worker_reports_its_own_run_time(self) -> None:
        with _pool() as pool:
            pooled = pool.submit(gates.PASSES, _inline)
            assert isinstance(pooled, pre_pr_pool.PooledGate)
            assert pooled.measured_seconds is None
            pooled()

        assert pooled.measured_seconds is not None
        assert pooled.measured_seconds >= 0.0

    def test_a_child_process_output_is_held_with_the_gate_output(
        self, capfd: pytest.CaptureFixture[str]
    ) -> None:
        with _pool() as pool:
            pooled = pool.submit(gates.PRINTS_FROM_A_CHILD, _inline)
            pool.submit(gates.PASSES, _inline)()
            capfd.readouterr()
            assert pooled() is True

        assert capfd.readouterr().out == f"line from the gate\n{gates.CHILD_LINE}\n"

    def test_the_worker_receives_the_caller_arguments(self) -> None:
        with _pool(args=argparse.Namespace(quick=True)) as pool:
            assert pool.submit(gates.READS_QUICK, _inline)() is True
        with _pool(args=argparse.Namespace(quick=False)) as pool:
            assert pool.submit(gates.READS_QUICK, _inline)() is False

    def test_a_gate_raise_is_raised_in_the_caller_after_its_output(
        self, capfd: pytest.CaptureFixture[str]
    ) -> None:
        with _pool() as pool:
            pooled = pool.submit(gates.RAISES, _inline)
            with pytest.raises(gates.GateSignalError, match="the validator raised"):
                pooled()

        assert capfd.readouterr().out == "before the raise\n"

    def test_a_gate_exit_is_raised_in_the_caller_and_the_pool_survives(self) -> None:
        with _pool() as pool:
            exiting = pool.submit(gates.EXITS, _inline)
            later = pool.submit(gates.PASSES, _inline)
            with pytest.raises(SystemExit) as raised:
                exiting()
            assert raised.value.code == 3
            assert later() is True

    def test_a_dead_worker_runs_its_gate_in_the_caller(self) -> None:
        with _pool() as pool:
            dying = pool.submit(gates.DIES, _inline)
            assert dying() is _INLINE_VALUE
            # The pool is broken now. Work it refuses also runs in the caller.
            assert pool.submit(gates.PASSES, _inline)() is _INLINE_VALUE

    @pytest.mark.parametrize("index", [gates.UNPICKLABLE_VALUE, gates.UNPICKLABLE_ERROR])
    def test_a_result_that_cannot_cross_the_boundary_runs_in_the_caller(self, index: int) -> None:
        with _pool() as pool:
            assert pool.submit(index, _inline)() is _INLINE_VALUE

    def test_work_not_asked_for_is_cancelled_on_exit(self) -> None:
        with _pool(jobs=2) as pool:
            pending = [pool.submit(gates.PASSES, _inline) for _ in range(6)]

        # After exit a result is either done or cancelled; a cancelled gate
        # runs in the caller, so asking for it still yields a result.
        assert all(result() in (True, _INLINE_VALUE) for result in pending)


class TestWorkerEntry:
    """``_run_gate`` in this process: what one worker does around one gate."""

    def test_it_restores_the_standard_output_descriptor(
        self, capfd: pytest.CaptureFixture[str]
    ) -> None:
        before = os.fstat(1)
        run = pre_pr_pool._run_gate(gates.REGISTRY, gates.PASSES, REPO_ROOT, _ARGS)
        after = os.fstat(1)
        print("printed after the gate")

        assert (before.st_dev, before.st_ino) == (after.st_dev, after.st_ino)
        assert run.output == f"[OK] scanned {REPO_ROOT.name}\n"
        assert capfd.readouterr().out == "printed after the gate\n"

    def test_it_restores_the_descriptor_when_the_gate_raises(self) -> None:
        before = os.fstat(1)
        run = pre_pr_pool._run_gate(gates.REGISTRY, gates.RAISES, REPO_ROOT, _ARGS)
        after = os.fstat(1)

        assert (before.st_dev, before.st_ino) == (after.st_dev, after.st_ino)
        assert isinstance(run.error, gates.GateSignalError)
        assert run.output == "before the raise\n"

    def test_standard_error_is_not_held(self, capfd: pytest.CaptureFixture[str]) -> None:
        run = pre_pr_pool._run_gate(gates.REGISTRY, gates.WRITES_TO_STDERR, REPO_ROOT, _ARGS)

        assert run.output == ""
        assert capfd.readouterr().err == "note on stderr\n"

    def test_it_returns_a_system_exit_as_data(self) -> None:
        run = pre_pr_pool._run_gate(gates.REGISTRY, gates.EXITS, REPO_ROOT, _ARGS)

        assert isinstance(run.error, SystemExit)
        assert run.error.code == 3


class TestNoPool:
    def test_one_job_opens_no_pool(self) -> None:
        for jobs in (1, 0, -3):
            with pre_pr_pool.open_gate_pool(gates.REGISTRY, REPO_ROOT, _ARGS, jobs) as pool:
                assert pool is None

    def test_one_job_never_computes_worker_state(self) -> None:
        def worker_state() -> tuple[Callable[..., None], tuple[object, ...]]:
            raise AssertionError("worker state is for a pool that starts")

        with pre_pr_pool.open_gate_pool(gates.REGISTRY, REPO_ROOT, _ARGS, 1, worker_state) as pool:
            assert pool is None

    @pytest.mark.parametrize("error", [ValueError("cannot find context"), OSError("no processes")])
    def test_a_platform_that_cannot_start_workers_opens_no_pool(
        self, monkeypatch: pytest.MonkeyPatch, error: Exception
    ) -> None:
        def refuse(_method: str) -> object:
            raise error

        monkeypatch.setattr(multiprocessing, "get_context", refuse)

        with pre_pr_pool.open_gate_pool(gates.REGISTRY, REPO_ROOT, _ARGS, 4) as pool:
            assert pool is None

    def test_workers_adopt_the_caller_state_before_their_first_gate(self) -> None:
        calls: list[int] = []

        def worker_state() -> tuple[Callable[..., None], tuple[object, ...]]:
            calls.append(1)
            return gates.adopt, ("adopted",)

        with pre_pr_pool.open_gate_pool(gates.REGISTRY, REPO_ROOT, _ARGS, 2, worker_state) as pool:
            assert pool is not None
            assert pool.submit(gates.PASSES, _inline)() is True

        assert calls == [1]


class _RecordingPool:
    """Stands in for ``GatePool``: records what the sequence starts."""

    def __init__(self) -> None:
        self.started: list[int] = []

    def submit(self, index: int, _inline: Callable[[], object]) -> Callable[[], object]:
        self.started.append(index)
        return lambda: ("pooled", index)


@pytest.fixture
def recording_pool(monkeypatch: pytest.MonkeyPatch) -> _RecordingPool:
    pool = _RecordingPool()
    opened: list[int] = []

    @contextlib.contextmanager
    def fake_open(
        _registry: object, _root: Path, _args: object, jobs: int, _state: object = None
    ) -> Iterator[_RecordingPool | None]:
        opened.append(jobs)
        yield pool if jobs > 1 else None

    monkeypatch.setattr(pre_pr_sequence, "open_gate_pool", fake_open)
    monkeypatch.delenv(pre_pr_sequence.FAST_STAGE_RAN_ENV, raising=False)
    pool.opened = opened  # type: ignore[attr-defined]
    return pool


def _drive(**flags: object) -> list[tuple[str, object, bool]]:
    """Run the real sequence with a runner that records each callback it is given."""
    seen: list[tuple[str, object, bool]] = []

    def fake_run_validation(
        name: str, _state: object, callback: Callable[[], object], skip: bool = False
    ) -> bool:
        seen.append((name, callback, bool(skip)))
        return True

    args = SimpleNamespace(**{"quick": False, **flags})
    pre_pr_sequence.run_all_validations(REPO_ROOT, args, ValidationState(), fake_run_validation)
    return seen


class TestSequenceStartsGatesInThePool:
    def test_every_gate_is_started_and_read_in_table_order(
        self, recording_pool: _RecordingPool, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("SKIP_AUTOFIX", "1")

        seen = _drive(jobs=8)

        count = len(pre_pr_sequence._SEQUENCE)
        assert recording_pool.started == list(range(count))
        assert [name for name, _cb, _skip in seen] == [g.name for g in pre_pr_sequence._SEQUENCE]
        assert [cb() for _name, cb, _skip in seen] == [("pooled", i) for i in range(count)]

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

    def test_no_jobs_attribute_runs_every_gate_in_this_process(
        self, recording_pool: _RecordingPool
    ) -> None:
        _drive()

        assert recording_pool.opened == [1]  # type: ignore[attr-defined]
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

        assert recording_pool.opened == [1]  # type: ignore[attr-defined]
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


class TestWorkersShareOneBaseRefAnswer:
    """One ``gh pr view`` query and one base-ref note per run, not one per worker."""

    def test_the_caller_state_is_adopted_by_a_worker(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        import checks_common
        import pre_pr_console

        key = (str(tmp_path), "feature", "abc123")
        note = "[base-ref] selected origin/main: open PR base branch"

        def resolve(_root: Path) -> str:
            checks_common._gh_pr_base_cache[key] = "origin/main"
            pre_pr_console.note_once(note)
            return "origin/main"

        monkeypatch.setattr(checks_common, "_gh_pr_base_cache", {})
        monkeypatch.setattr(pre_pr_console, "_noted", set())
        monkeypatch.setattr(checks_common, "_resolve_branch_base_ref", resolve)

        cache, printed = checks_common._base_ref_run_state(tmp_path)
        assert (cache, printed) == ({key: "origin/main"}, frozenset({note}))

        # A worker starts empty, adopts, and then answers without a query or a note.
        monkeypatch.setattr(checks_common, "_gh_pr_base_cache", {})
        monkeypatch.setattr(pre_pr_console, "_noted", set())
        checks_common._adopt_base_ref_run_state(cache, printed)

        assert checks_common._gh_pr_base_cache == {key: "origin/main"}
        assert pre_pr_console.noted() == frozenset({note})

    def test_the_snapshot_is_a_copy(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
        import checks_common

        monkeypatch.setattr(checks_common, "_gh_pr_base_cache", {})
        monkeypatch.setattr(checks_common, "_resolve_branch_base_ref", lambda _root: None)

        cache, _printed = checks_common._base_ref_run_state(tmp_path)
        cache[("x", "y", "z")] = None

        assert checks_common._gh_pr_base_cache == {}


class _Measured:
    """A callback that carries its own run time, as ``PooledGate`` does."""

    def __init__(self, seconds: float | None) -> None:
        self.measured_seconds = seconds

    def __call__(self) -> bool:
        return True


class TestRunnerRecordsTheWorkerRunTime:
    def test_a_measured_callback_sets_the_recorded_duration(self) -> None:
        state = ValidationState()

        pre_pr.run_validation("Gate", state, _Measured(12.5))

        assert state.results[0].duration == 12.5

    def test_a_callback_that_ran_in_this_process_uses_the_runner_clock(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        ticks = iter([100.0, 103.0])
        monkeypatch.setattr(pre_pr.time, "monotonic", lambda: next(ticks))
        state = ValidationState()

        pre_pr.run_validation("Gate", state, _Measured(None))

        assert state.results[0].duration == 3.0

    def test_a_plain_function_uses_the_runner_clock(self, monkeypatch: pytest.MonkeyPatch) -> None:
        ticks = iter([10.0, 10.25])
        monkeypatch.setattr(pre_pr.time, "monotonic", lambda: next(ticks))
        state = ValidationState()

        pre_pr.run_validation("Gate", state, lambda: True)

        assert state.results[0].duration == 0.25


class TestCli:
    def test_jobs_defaults_to_one(self) -> None:
        assert pre_pr.build_parser().parse_args([]).jobs == 1

    def test_jobs_parses_a_count(self) -> None:
        assert pre_pr.build_parser().parse_args(["--jobs", "8"]).jobs == 8

    def test_jobs_rejects_a_word(self, capsys: pytest.CaptureFixture[str]) -> None:
        with pytest.raises(SystemExit) as raised:
            pre_pr.build_parser().parse_args(["--jobs", "many"])

        assert raised.value.code == 2
        assert "invalid int value" in capsys.readouterr().err


class TestLefthookPassesJobs:
    @staticmethod
    def _job() -> dict[str, object]:
        document = yaml.safe_load((REPO_ROOT / "lefthook.yml").read_text(encoding="utf-8"))
        found: list[dict[str, object]] = []

        def walk(jobs: list[dict[str, object]]) -> None:
            for job in jobs:
                if job.get("name") == "pre-pr-validation":
                    found.append(job)
                group = job.get("group")
                if isinstance(group, dict):
                    walk(group.get("jobs", []))

        walk(document["pre-push"]["jobs"])
        assert len(found) == 1
        return found[0]

    def test_the_pre_push_job_passes_jobs_above_one(self) -> None:
        match = re.search(r"pre_pr\.py\b.*--jobs (\d+)\b", str(self._job()["run"]))

        assert match is not None
        assert int(match.group(1)) > 1

    def test_the_pre_push_job_sets_the_skip_autofix_that_jobs_needs(self) -> None:
        env = self._job()["env"]

        assert isinstance(env, dict)
        assert env["SKIP_AUTOFIX"] == "1"
