"""``pre_pr.py --jobs`` at its two ends: the flag and the recorded run time.

``test_pre_pr_jobs.py`` covers what happens between the flag and the pool.

Coverage:

- positive: ``--jobs 8`` parses; ``main`` records the result of a started gate,
  not a second run of it; the wrapped runner hands a started gate's result to
  the real runner; a callback that carries a worker's run time sets the
  recorded duration; the lefthook pre-push job passes ``--jobs`` above 1 and
  sets the ``SKIP_AUTOFIX=1`` it needs.
- negative: ``--jobs`` rejects a word with exit 2.
- edge: ``--jobs`` defaults to 1; a callback with no measured time, and a plain
  function, use the runner's own clock; a gate that was not started runs the
  callback the loop gave; the skip flag and the runner's verdict pass through.
"""

from __future__ import annotations

import argparse
import contextlib
import re
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
import yaml

from scripts.validation import pre_pr
from scripts.validation.pre_pr_state import ValidationState

REPO_ROOT = Path(__file__).resolve().parents[2]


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


class TestMainJoinsThePoolToTheLoop:
    def test_main_records_the_started_gate_and_not_a_second_run(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        jobs_seen: list[int] = []

        @contextlib.contextmanager
        def fake_started(
            _root: Path, args: argparse.Namespace
        ) -> Iterator[dict[str, Callable[[], bool]]]:
            jobs_seen.append(args.jobs)
            yield {"Started Gate": lambda: True}

        def fake_sequence(
            _root: Path, _args: argparse.Namespace, state: object, run: Callable[..., bool]
        ) -> None:
            # The loop's own callback fails, so only the started result can pass.
            run("Started Gate", state, lambda: False)

        monkeypatch.setattr(pre_pr, "started_gates", fake_started)
        monkeypatch.setattr(pre_pr, "run_all_validations", fake_sequence)
        monkeypatch.delenv("PRE_PR_SUMMARY_JSON", raising=False)

        assert pre_pr.main(["--jobs", "8"]) == 0
        assert jobs_seen == [8]
        assert "[PASS] Started Gate" in capsys.readouterr().out

    def test_a_gate_that_was_not_started_is_recorded_from_the_loop(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        @contextlib.contextmanager
        def nothing_started(
            _root: Path, _args: argparse.Namespace
        ) -> Iterator[dict[str, Callable[[], bool]]]:
            yield {}

        def fake_sequence(
            _root: Path, _args: argparse.Namespace, state: object, run: Callable[..., bool]
        ) -> None:
            run("Loop Gate", state, lambda: False)

        monkeypatch.setattr(pre_pr, "started_gates", nothing_started)
        monkeypatch.setattr(pre_pr, "run_all_validations", fake_sequence)
        monkeypatch.delenv("PRE_PR_SUMMARY_JSON", raising=False)

        assert pre_pr.main([]) == 1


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
        run = pre_pr.reading_started(self._runner(calls, True), {"Gate": lambda: False})

        assert run("Gate", "state", lambda: True) is True
        assert calls == [("Gate", "state", False, False)]

    def test_a_gate_that_was_not_started_runs_the_callback_the_loop_gave(self) -> None:
        calls: list[tuple[str, object, object, bool]] = []
        run = pre_pr.reading_started(self._runner(calls, True), {"Gate": lambda: False})

        run("Other", "state", lambda: True)

        assert calls == [("Other", "state", True, False)]

    def test_the_skip_flag_and_the_runner_verdict_pass_through(self) -> None:
        calls: list[tuple[str, object, object, bool]] = []
        run = pre_pr.reading_started(self._runner(calls, False), {})

        assert run("Gate", "state", lambda: True, skip=True) is False
        assert calls == [("Gate", "state", True, True)]
