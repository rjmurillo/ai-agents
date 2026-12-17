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
from operator import is_
from pathlib import Path

import pytest
import yaml

from scripts.validation import pre_pr
from scripts.validation.pre_pr_state import ValidationState
from tests.lib.expectations import expect, expect_equal

REPO_ROOT = Path(__file__).resolve().parents[2]


class _Measured:
    """A callback that carries its own run time, as ``PooledGate`` does."""

    def __init__(self, seconds: float | None) -> None:
        self.measured_seconds = seconds

    def __call__(self) -> bool:
        return True


class TestRunnerRecordsTheWorkerRunTime:
    @staticmethod
    def test_a_measured_callback_sets_the_recorded_duration() -> None:
        state = ValidationState()

        pre_pr.run_validation("Gate", state, _Measured(12.5))

        expect_equal(state.results[0].duration, 12.5)

    @staticmethod
    def test_a_callback_that_ran_in_this_process_uses_the_runner_clock(
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        ticks = iter([100.0, 103.0])
        monkeypatch.setattr(pre_pr.time, "monotonic", lambda: next(ticks))
        state = ValidationState()

        pre_pr.run_validation("Gate", state, _Measured(None))

        expect_equal(state.results[0].duration, 3.0)

    @staticmethod
    def test_a_plain_function_uses_the_runner_clock(monkeypatch: pytest.MonkeyPatch) -> None:
        ticks = iter([10.0, 10.25])
        monkeypatch.setattr(pre_pr.time, "monotonic", lambda: next(ticks))
        state = ValidationState()

        pre_pr.run_validation("Gate", state, lambda: True)

        expect_equal(state.results[0].duration, 0.25)


class TestCli:
    @staticmethod
    def test_jobs_defaults_to_one() -> None:
        expect_equal(pre_pr.build_parser().parse_args([]).jobs, 1)

    @staticmethod
    def test_jobs_parses_a_count() -> None:
        expect_equal(pre_pr.build_parser().parse_args(["--jobs", "8"]).jobs, 8)

    @staticmethod
    def test_jobs_rejects_a_word(capsys: pytest.CaptureFixture[str]) -> None:
        with pytest.raises(SystemExit) as raised:
            pre_pr.build_parser().parse_args(["--jobs", "many"])

        expect_equal(raised.value.code, 2)
        expect(
            "invalid int value" in capsys.readouterr().err,
            '"invalid int value" in capsys.readouterr().err',
        )


class TestMainJoinsThePoolToTheLoop:
    @staticmethod
    def test_main_records_the_started_gate_and_not_a_second_run(
        monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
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

        expect_equal(pre_pr.main(["--jobs", "8"]), 0)
        expect_equal(jobs_seen, [8])
        expect(
            "[PASS] Started Gate" in capsys.readouterr().out,
            '"[PASS] Started Gate" in capsys.readouterr().out',
        )

    @staticmethod
    def test_a_gate_that_was_not_started_is_recorded_from_the_loop(
        monkeypatch: pytest.MonkeyPatch,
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

        expect_equal(pre_pr.main([]), 1)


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
        expect_equal(len(found), 1)
        return found[0]

    def test_the_pre_push_job_passes_jobs_above_one(self) -> None:
        match = re.search(r"pre_pr\.py\b.*--jobs (\d+)\b", str(self._job()["run"]))

        if match is None:
            pytest.fail("Expected a value for match, got None")
        expect(int(match.group(1)) > 1, "int(match.group(1)) > 1")

    def test_the_pre_push_job_sets_the_skip_autofix_that_jobs_needs(self) -> None:
        env = self._job()["env"]

        if not isinstance(env, dict):
            pytest.fail("Expected env to be a dict")
        expect_equal(env["SKIP_AUTOFIX"], "1")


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

        expect(
            is_(run("Gate", "state", lambda: True), True),
            'run("Gate", "state", lambda: True) is True',
        )
        expect_equal(calls, [("Gate", "state", False, False)])

    def test_a_gate_that_was_not_started_runs_the_callback_the_loop_gave(self) -> None:
        calls: list[tuple[str, object, object, bool]] = []
        run = pre_pr.reading_started(self._runner(calls, True), {"Gate": lambda: False})

        run("Other", "state", lambda: True)

        expect_equal(calls, [("Other", "state", True, False)])

    def test_the_skip_flag_and_the_runner_verdict_pass_through(self) -> None:
        calls: list[tuple[str, object, object, bool]] = []
        run = pre_pr.reading_started(self._runner(calls, False), {})

        expect(
            is_(run("Gate", "state", lambda: True, skip=True), False),
            'run("Gate", "state", lambda: True, skip=True) is False',
        )
        expect_equal(calls, [("Gate", "state", True, True)])
