"""``pre_pr.py --jobs`` at its two ends: the flag and the recorded run time.

``test_pre_pr_jobs.py`` covers what happens between the flag and the pool.

Coverage:

- positive: ``--jobs 8`` parses; a callback that carries a worker's run time
  sets the recorded duration; the lefthook pre-push job passes ``--jobs`` above
  1 and sets the ``SKIP_AUTOFIX=1`` it needs.
- negative: ``--jobs`` rejects a word with exit 2.
- edge: ``--jobs`` defaults to 1; a callback with no measured time, and a plain
  function, use the runner's own clock.
"""

from __future__ import annotations

import re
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
