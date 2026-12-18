"""Scorers: sampling, condensed views, and verdicts that become findings."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from scripts.friction_judge import scorers
from scripts.friction_judge.findings import Cost

SCORER = {
    "name": "factory-efficiency",
    "rubric": "r.md",
    "passing_score": 0.5,
    "sampling_rate": 1.0,
    "max_sessions": 2,
    "model": "sonnet",
    "self_improvement": False,
}


def _verdict(session: str, score: float, **overrides: Any) -> dict[str, Any]:
    values: dict[str, Any] = {
        "session_id": session,
        "scorer": "factory-efficiency",
        "label": "mostly_inefficient",
        "score": score,
        "reason": "three fix-test cycles",
        "waste_source": "rework",
        "stage": "implementer",
        "count": 3,
        "fixable_cause": "run pytest before push",
        "incident": "late local check",
    }
    values.update(overrides)
    return values


SAMPLES = {
    s: {
        "session_tokens": 10,
        "first_seen": f"2026-12-1{i}T00:00:00Z",
        "last_seen": f"2026-12-1{i}T01:00:00Z",
    }
    for i, s in enumerate(["a", "b", "c"])
}


class TestScorers:
    def test_failing_verdicts_group_by_incident(self) -> None:
        verdicts = [_verdict("a", 0.4), _verdict("b", 0.2), _verdict("c", 0.8)]
        [finding] = scorers.findings_from_verdicts(verdicts, SCORER, SAMPLES)
        assert finding.key == "scorer:factory-efficiency:late-local-check"
        assert finding.friction_class == "agent-prior-run"
        assert finding.cost == Cost(unit="rework_events", value=6)
        assert finding.score is not None and finding.score["score"] == 0.2
        assert (finding.first_seen, finding.last_seen) == (
            "2026-12-10T00:00:00Z",
            "2026-12-11T01:00:00Z",
        )

    def test_insufficient_evidence_never_files(self) -> None:
        verdict = _verdict("a", 0.5, label="insufficient_evidence", waste_source="none")
        assert (
            scorers.findings_from_verdicts([verdict], SCORER | {"passing_score": 0.6}, SAMPLES)
            == []
        )

    @pytest.mark.parametrize(
        ("field", "value"), [("score", 2), ("waste_source", "vibes"), ("count", -1)]
    )
    def test_bad_verdict_is_refused(self, field: str, value: object) -> None:
        with pytest.raises(ValueError):
            scorers.findings_from_verdicts([_verdict("a", 0.2) | {field: value}], SCORER, SAMPLES)

    def test_verdict_for_unsampled_session_is_refused(self) -> None:
        with pytest.raises(ValueError, match="did not sample"):
            scorers.findings_from_verdicts([_verdict("zzz", 0.2)], SCORER, SAMPLES)

    def test_sampling_puts_spend_outliers_first_and_caps(self, tmp_path: Path) -> None:
        files = [tmp_path / f"{n}.jsonl" for n in ("a", "b", "c", "d")]
        picked = scorers.sample_sessions(files, {"c", "missing"}, 1.0, 2, "seed")
        assert picked == [(files[2], "spend-anomaly"), (files[0], "random")]
        assert scorers.sample_sessions(files, set(), 0.0, 5, "seed") == []

    def test_condense_is_redacted_bounded_and_windowed(self, tmp_path: Path) -> None:
        path = tmp_path / "s.jsonl"
        records = [
            {
                "type": "user",
                "timestamp": "2026-12-12T00:00:00Z",
                "message": {"content": "deploy with token ghp_" + "a" * 36},
            },
            {
                "type": "assistant",
                "timestamp": "2026-12-12T00:01:00Z",
                "message": {
                    "content": [
                        {"type": "tool_use", "name": "Bash", "input": {"command": "x" * 5000}}
                    ]
                },
            },
            {
                "type": "user",
                "timestamp": "2026-12-12T00:02:00Z",
                "message": {
                    "content": [{"type": "tool_result", "is_error": True, "content": "boom"}]
                },
            },
            {
                "type": "user",
                "timestamp": "2026-11-01T00:00:00Z",
                "message": {"content": "outside"},
            },
        ]
        path.write_text("\n".join(json.dumps(r) for r in records), encoding="utf-8")
        text, first, last = scorers.condense(path, "2026-12-11", "2026-12-18", max_chars=400)
        assert "ghp_" + "a" * 36 not in text
        assert "outside" not in text
        assert "ERROR: boom" in text
        assert len(text) <= 440
        assert (first, last) == ("2026-12-12T00:00:00Z", "2026-12-12T00:02:00Z")

    def test_condense_keeps_long_sessions_and_summarizes_subagents(self, tmp_path: Path) -> None:
        path = tmp_path / "s.jsonl"
        records = [
            {
                "type": "user",
                "timestamp": f"2026-12-12T00:{i // 60:02d}:{i % 60:02d}Z",
                "message": {"content": f"step {i} " + "w" * 200},
            }
            for i in range(400)
        ]
        records.append(
            {
                "type": "user",
                "timestamp": "2026-12-12T09:00:00Z",
                "message": {"content": "late ghp_" + "b" * 36},
            }
        )
        path.write_text("\n".join(json.dumps(r) for r in records), encoding="utf-8")
        sub = tmp_path / "s" / "subagents" / "agent-x.jsonl"
        sub.parent.mkdir(parents=True)
        sub.write_text(
            json.dumps(
                {
                    "type": "user",
                    "timestamp": "2026-12-12T01:00:00Z",
                    "message": {"content": "review the diff"},
                }
            ),
            encoding="utf-8",
        )
        text, _, _ = scorers.condense(path, "2026-12-11", "2026-12-18", max_chars=60_000)
        assert len(text) > 40_000
        assert "late [redacted]" in text
        assert "agent-x: 0 tokens, 0 tool calls, 0 errors. Brief: review the diff" in text
