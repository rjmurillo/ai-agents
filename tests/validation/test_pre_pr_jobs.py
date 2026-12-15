"""``pre_pr.py --jobs`` from the flag to the pool: what starts, and what stays serial.

``test_pre_pr_pool.py`` covers the worker processes, and
``test_pre_pr_jobs_flag.py`` covers the CLI flag, the runner's clock, and the
lefthook job. This file covers the decisions between them, all in
``pre_pr_jobs``: the worker count, which gates start, and the base-ref answer
every worker adopts. ``_drive`` joins ``started_gates`` and ``reading_started``
to the real sequence loop the way ``pre_pr.main`` does.

Coverage:

- positive: every gate the loop runs was started, and the loop reads each one
  in table order; the caller resolves the base ref once and a worker adopts
  the answer.
- negative: ``--jobs`` without ``SKIP_AUTOFIX=1`` stays serial and says so.
- edge: no ``jobs`` attribute and ``--jobs 1`` open no pool and print no note; a
  deferred or quick-skipped gate is never started; the state a worker adopts is
  a copy.
"""

from __future__ import annotations

import argparse
import contextlib
import importlib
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
import checks_common
import pre_pr_console
import pre_pr_jobs
import pre_pr_sequence


class _RecordingPool:
    """Stands in for ``GatePool``: records what the sequence starts."""

    def __init__(self) -> None:
        self.started: list[int] = []
        self.opened: list[int] = []
        self.worker_states: list[Any] = []

    def submit(self, index: int, _inline: Callable[[], object]) -> Callable[[], object]:
        self.started.append(index)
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
    return pool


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

    def test_gate_names_are_unique_because_a_result_is_read_by_name(self) -> None:
        names = [gate.name for gate in pre_pr_sequence._SEQUENCE]

        assert len(set(names)) == len(names)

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


# The cache key and the note the fake resolver leaves behind.
_Resolved = tuple[tuple[str, ...], str]


class TestWorkersShareOneBaseRefAnswer:
    """One ``gh pr view`` query and one base-ref note per run, not one per worker."""

    @pytest.fixture
    def resolved(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> _Resolved:
        """An empty process whose resolver answers ``origin/main`` and prints one note."""
        key = (str(tmp_path), "feature", "abc123")
        note = "[base-ref] selected origin/main: open PR base branch"

        def resolve(_root: Path) -> str:
            checks_common._gh_pr_base_cache[key] = "origin/main"
            pre_pr_console.note_once(note)
            return "origin/main"

        monkeypatch.setattr(checks_common, "_gh_pr_base_cache", {})
        monkeypatch.setattr(pre_pr_console, "_noted", set())
        monkeypatch.setattr(checks_common, "_resolve_branch_base_ref", resolve)
        return key, note

    def test_the_caller_state_is_adopted_by_a_worker(
        self, resolved: _Resolved, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        key, note = resolved

        adopt, state = pre_pr_jobs.base_ref_worker_state(tmp_path)
        assert state == ({key: "origin/main"}, frozenset({note}))

        # A worker starts empty, adopts, and then answers without a query or a note.
        monkeypatch.setattr(checks_common, "_gh_pr_base_cache", {})
        monkeypatch.setattr(pre_pr_console, "_noted", set())
        adopt(*state)

        assert checks_common._gh_pr_base_cache == {key: "origin/main"}
        assert pre_pr_console._noted == {note}

    def test_the_caller_resolves_once_and_prints_the_note_once(
        self,
        resolved: _Resolved,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        _key, note = resolved

        pre_pr_jobs.base_ref_worker_state(tmp_path)

        assert capsys.readouterr().err.count(note) == 1

    def test_a_worker_can_import_the_adopter_by_name(
        self, resolved: _Resolved, tmp_path: Path
    ) -> None:
        # A forkserver worker receives the function as a module and a name.
        adopt, _state = pre_pr_jobs.base_ref_worker_state(tmp_path)

        module = importlib.import_module(adopt.__module__)

        assert getattr(module, adopt.__qualname__) is adopt

    def test_the_state_is_a_copy(self, resolved: _Resolved, tmp_path: Path) -> None:
        key, _note = resolved

        _adopt, (cache, _printed) = pre_pr_jobs.base_ref_worker_state(tmp_path)
        cache[("x", "y", "z")] = None

        assert checks_common._gh_pr_base_cache == {key: "origin/main"}

    def test_the_sequence_hands_the_pool_this_state_for_its_own_checkout(
        self, recording_pool: _RecordingPool, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("SKIP_AUTOFIX", "1")

        _drive(jobs=8)

        (worker_state,) = recording_pool.worker_states
        assert worker_state.func is pre_pr_jobs.base_ref_worker_state
        assert worker_state.args == (REPO_ROOT,)
