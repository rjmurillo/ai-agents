"""Failure taxonomy: one fixture per class, and the counting rules."""

from __future__ import annotations

from pathlib import Path

import _skillopt_taxonomy as tx
import pytest
from plugin_eval_helpers import grader, run, write_trace

EXPECTED = {"g1"}


def _classify(r: dict, trace: tx.TraceInfo | None = None, timeout: float | None = 300) -> str:
    return tx.classify_run(r, EXPECTED, timeout, trace)


class TestClasses:
    def test_genuine_pass_and_fail(self) -> None:
        assert _classify(run({"g1": True})) == tx.GENUINE
        assert _classify(run({"g1": False})) == tx.GENUINE

    def test_timeout_by_abort_and_by_duration(self) -> None:
        assert _classify(run({"g1": True}, aborted=True)) == tx.TIMEOUT
        assert _classify(run({"g1": True}, duration=300)) == tx.TIMEOUT
        assert _classify(run({"g1": True}, duration=299.9)) == tx.GENUINE

    def test_timeout_without_a_case_limit_uses_abort_only(self) -> None:
        assert _classify(run({"g1": True}, duration=9999), timeout=None) == tx.GENUINE

    @pytest.mark.parametrize(
        "error", ["429 rate limit", "401 unauthorized", "503", "ECONNRESET", "odd"]
    )
    def test_harness_or_serving_from_any_error(self, error: str) -> None:
        assert _classify(run({"g1": True}, error=error)) == tx.HARNESS

    def test_grader_error_from_skipped_paid_grader(self) -> None:
        assert _classify(run({"g1": True}, skipped=["judge"])) == tx.GRADER_ERROR

    def test_grader_error_when_expected_grader_missing_or_unscored(self) -> None:
        assert _classify(run({"other": True})) == tx.GRADER_ERROR
        unscored = run({}, extra=[grader("g1", True, scored=False)])
        assert _classify(unscored) == tx.GRADER_ERROR

    def test_grader_error_when_no_expected_set(self) -> None:
        assert tx.classify_run(run({"g1": True}), set(), 300, None) == tx.GRADER_ERROR

    def test_refusal_needs_trace_zero_tools_and_phrase(self) -> None:
        refused = tx.TraceInfo(True, None, 0, "I can't help with that request.")
        assert _classify(run({"g1": False}), refused) == tx.REFUSAL
        assert (
            _classify(run({"g1": False}), tx.TraceInfo(True, None, 2, "I can't help with that"))
            == tx.GENUINE
        )
        assert (
            _classify(run({"g1": False}), tx.TraceInfo(True, None, 0, "Here is the answer."))
            == tx.GENUINE
        )
        assert _classify(run({"g1": False}), tx.NO_TRACE) == tx.GENUINE

    def test_error_wins_over_refusal(self) -> None:
        refused = tx.TraceInfo(True, None, 0, "I cannot assist")
        assert _classify(run({"g1": False}, error="x"), refused) == tx.HARNESS


class TestExpectedSet:
    def test_with_only_graders_are_not_expected(self) -> None:
        case_graders = [
            {"name": "g1", "type": "regex"},
            {"name": "route", "type": "tool_used"},
            {"name": "judge", "type": "llm"},
        ]
        runs = [run({"g1": True}, extra=[grader("route", True, with_only=True)])]
        assert tx.expected_deterministic(case_graders, runs) == {"g1"}

    def test_advisory_types_excluded(self) -> None:
        assert tx.expected_deterministic([{"name": "j", "type": "llm"}], []) == set()


class TestStats:
    def test_only_genuine_and_refusal_are_scored(self) -> None:
        runs = [
            run({"g1": True}),
            run({"g1": False}),
            run({"g1": True}, error="429"),
            run({"g1": True}, aborted=True),
            run({"g1": True}, skipped=["j"]),
        ]
        stats = tx.case_arm_stats(runs, EXPECTED, 300, read_traces=False)
        assert stats["scored"] == 2 and stats["passes"] == 1
        assert stats["classes"] == {
            "genuine": 2,
            "harness_or_serving": 1,
            "timeout": 1,
            "grader_error": 1,
        }

    def test_refusal_counts_as_failed_scored(self, tmp_path: Path) -> None:
        trace = write_trace(
            tmp_path / "t.jsonl", model=None, tools=0, text="I can't help with that."
        )
        stats = tx.case_arm_stats(
            [run({"g1": False}, trace=trace), run({"g1": True})], EXPECTED, 300
        )
        assert stats["classes"]["refusal"] == 1
        assert stats["scored"] == 2 and stats["passes"] == 1

    def test_summary_prints_every_class(self) -> None:
        summary = tx.summarize({"a": {"classes": {"genuine": 2}}, "b": {"classes": {"timeout": 1}}})
        assert summary == {
            "genuine": 2, "timeout": 1, "harness_or_serving": 0, "refusal": 0, "grader_error": 0,
        }  # fmt: skip

    def test_run_passed_needs_every_expected_grader_scored(self) -> None:
        assert tx.run_passed(run({"g1": True}), EXPECTED)
        assert not tx.run_passed(run({"g1": True}), {"g1", "g2"})
        assert not tx.run_passed(run({"g1": True}), set())


class TestTraceReader:
    def test_reads_model_tools_and_last_message(self, tmp_path: Path) -> None:
        path = write_trace(tmp_path / "t.jsonl", model="claude-x", tools=2, text="done")
        info = tx.read_trace(path)
        assert (info.available, info.model, info.tool_calls, info.last_message) == (
            True,
            "claude-x",
            2,
            "done",
        )

    def test_missing_file_and_none(self, tmp_path: Path) -> None:
        assert tx.read_trace(tmp_path / "nope") is tx.NO_TRACE
        assert tx.read_trace(None) is tx.NO_TRACE

    def test_malformed_lines_are_skipped(self, tmp_path: Path) -> None:
        path = tmp_path / "t.jsonl"
        path.write_text('not json\n[1]\n{"message": {"content": "str"}}\n', encoding="utf-8")
        info = tx.read_trace(path)
        assert info.available and info.model is None and info.tool_calls == 0
