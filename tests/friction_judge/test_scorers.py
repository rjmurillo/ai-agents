"""Scorers: sampling, condensed views, and verdicts that become findings."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, TypedDict, Unpack, cast

import pytest

from scripts.friction_judge import scorers
from scripts.friction_judge.findings import Cost
from scripts.friction_judge.github_io import REPO_ROOT
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.friction_judge.schema import JsonValue, SampleRow, ScorerConfig, Verdict

RUBRIC = ".project-toolkit/operations/friction-judge/scorers/factory-efficiency.md"
SCORER: ScorerConfig = {
    "name": "factory-efficiency",
    "rubric": RUBRIC,
    "passing_score": 0.5,
    "sampling_rate": 1.0,
    "max_sessions": 2,
    "model": "sonnet",
    "self_improvement": False,
}
LOWEST_SCORE = 0.2
STRICT_PASSING_SCORE = 0.6
NEAR_PERFECT_SCORE = 0.9
REWORK_EVENTS = 6
CONDENSE_BUDGET = 400
CONDENSE_SLACK = 440
LONG_BUDGET = 60_000
LONG_FLOOR = 40_000
SESSION_COUNT = 400
TOKEN = "ghp_" + "a" * 36


class VerdictFields(TypedDict, total=False):
    session_id: str
    scorer: str
    label: str
    score: float
    reason: str
    waste_source: str
    stage: str
    count: int
    fixable_cause: str
    pattern: str
    incident: str


def _verdict(session: str, score: float, /, **overrides: Unpack[VerdictFields]) -> Verdict:
    values: Verdict = {
        "session_id": session,
        "scorer": "factory-efficiency",
        "label": "mostly_inefficient",
        "score": score,
        "reason": "three fix-test cycles",
        "waste_source": "rework",
        "stage": "implementer",
        "count": 3,
        "fixable_cause": "run pytest before push",
        "pattern": "other",
        "incident": "late local check",
    }
    values.update(overrides)
    return values


def _sample(session: str, day: int) -> SampleRow:
    return {
        "session_id": session,
        "thread": None,
        "why_sampled": "random",
        "first_seen": f"2026-12-1{day}T00:00:00Z",
        "last_seen": f"2026-12-1{day}T01:00:00Z",
        "session_tokens": 10,
        "condensed": f"{session}.txt",
        "scorer": "factory-efficiency",
        "rubric": "r.md",
        "model": "sonnet",
    }


SAMPLES = {s: _sample(s, i) for i, s in enumerate(["a", "b", "c"])}


def test_failing_verdicts_group_by_incident() -> None:
    verdicts = [
        _verdict("a", 0.4),
        _verdict("b", LOWEST_SCORE, label="highly_inefficient"),
        _verdict("c", 0.8, label="mostly_efficient"),
    ]
    [finding] = scorers.findings_from_verdicts(verdicts, SCORER, SAMPLES)
    expect_equal(finding.key, "scorer:factory-efficiency:late-local-check")
    expect_equal(finding.friction_class, "agent-prior-run")
    expect_equal(finding.cost, Cost(unit="rework_events", value=REWORK_EVENTS))
    score = finding.score
    if score is None:
        pytest.fail("finding has no score")
    expect_equal(score["score"], LOWEST_SCORE)
    expect_equal(
        (finding.first_seen, finding.last_seen),
        ("2026-12-10T00:00:00Z", "2026-12-11T01:00:00Z"),
    )


def test_insufficient_evidence_never_files() -> None:
    verdict = _verdict("a", 0.5, label="insufficient_evidence", waste_source="none")
    found = scorers.findings_from_verdicts(
        [verdict], SCORER | {"passing_score": STRICT_PASSING_SCORE}, SAMPLES
    )
    expect_equal(found, [])


@pytest.mark.parametrize(
    ("field", "value", "problem"),
    [
        ("score", 2, "score must be a number from 0 to 1"),
        ("waste_source", "vibes", "waste_source must be one of"),
        ("count", -1, "count must be a non-negative integer"),
        ("stage", 7, "stage must be a string"),
        ("incident", None, "incident must be a string"),
    ],
)
def test_bad_verdict_is_refused(field: str, value: JsonValue, problem: str) -> None:
    verdicts = [
        cast("Verdict", {**_verdict("a", LOWEST_SCORE, label="highly_inefficient"), field: value})
    ]
    with pytest.raises(ValueError, match=problem):
        scorers.findings_from_verdicts(verdicts, SCORER, SAMPLES)


def test_verdict_for_unsampled_session_is_refused() -> None:
    with pytest.raises(ValueError, match="did not sample"):
        scorers.findings_from_verdicts(
            [_verdict("zzz", LOWEST_SCORE, label="highly_inefficient")], SCORER, SAMPLES
        )


def test_label_table_is_read_from_the_rubric() -> None:
    expect_equal(
        scorers.label_scores(REPO_ROOT / RUBRIC),
        {
            "highly_efficient": 1.0,
            "mostly_efficient": 0.8,
            "mostly_inefficient": 0.4,
            "highly_inefficient": LOWEST_SCORE,
            "insufficient_evidence": 0.5,
        },
    )


def test_unreadable_rubric_is_refused(tmp_path: Path) -> None:
    (tmp_path / "bad.md").write_text("no front matter", encoding="utf-8")
    for name in ("missing.md", "bad.md"):
        with pytest.raises(ValueError, match="no readable label table"):
            scorers.label_scores(tmp_path / name)


@pytest.mark.parametrize(
    ("label", "score"),
    [("mostly_efficient", LOWEST_SCORE), ("highly_inefficient", 0.8), ("mostly_inefficient", 1)],
)
def test_score_that_contradicts_its_label_is_refused(label: str, score: float) -> None:
    with pytest.raises(ValueError, match="does not match label"):
        scorers.findings_from_verdicts([_verdict("a", score, label=label)], SCORER, SAMPLES)


def test_unknown_label_is_refused() -> None:
    with pytest.raises(ValueError, match="label must be one of"):
        scorers.findings_from_verdicts([_verdict("a", 0.4, label="vibes")], SCORER, SAMPLES)


def test_label_score_decides_pass_or_fail() -> None:
    verdict = _verdict("a", 0.8, label="mostly_efficient")
    expect_equal(scorers.findings_from_verdicts([verdict], SCORER, SAMPLES), [])
    found = scorers.findings_from_verdicts(
        [verdict], SCORER | {"passing_score": NEAR_PERFECT_SCORE}, SAMPLES
    )
    expect_equal(len(found), 1)


def test_home_directory_in_an_incident_never_reaches_the_key() -> None:
    verdict = _verdict("a", 0.4, incident="rework in /home/someone/src/x")
    [finding] = scorers.findings_from_verdicts([verdict], SCORER, SAMPLES)
    expect("someone" not in finding.key, f"the key leaked a username: {finding.key}")


def test_secrets_in_stage_and_incident_never_reach_the_title_or_key() -> None:
    verdict = _verdict("a", 0.4, stage=f"push {TOKEN}", incident=f"leak {TOKEN}")
    [finding] = scorers.findings_from_verdicts([verdict], SCORER, SAMPLES)
    expect(TOKEN not in finding.title, f"the title leaked a token: {finding.title}")
    expect(TOKEN[4:20] not in finding.key, f"the key leaked a token: {finding.key}")


def test_sampling_puts_spend_outliers_first_and_caps(tmp_path: Path) -> None:
    files = [tmp_path / f"{n}.jsonl" for n in ("a", "b", "c", "d")]
    picked = scorers.sample_sessions(files, {"c", "missing"}, 1.0, 2, "seed")
    expect_equal(picked, [(files[2], "spend-anomaly"), (files[0], "random")])
    expect_equal(scorers.sample_sessions(files, set(), 0.0, 5, "seed"), [])


def test_condense_is_redacted_bounded_and_windowed(tmp_path: Path) -> None:
    path = tmp_path / "s.jsonl"
    records = [
        {
            "type": "user",
            "timestamp": "2026-12-12T00:00:00Z",
            "message": {"content": f"deploy with token {TOKEN}"},
        },
        {
            "type": "assistant",
            "timestamp": "2026-12-12T00:01:00Z",
            "message": {
                "content": [{"type": "tool_use", "name": "Bash", "input": {"command": "x" * 5000}}]
            },
        },
        {
            "type": "user",
            "timestamp": "2026-12-12T00:02:00Z",
            "message": {"content": [{"type": "tool_result", "is_error": True, "content": "boom"}]},
        },
        {
            "type": "user",
            "timestamp": "2026-11-01T00:00:00Z",
            "message": {"content": "outside"},
        },
    ]
    path.write_text("\n".join(json.dumps(r) for r in records), encoding="utf-8")
    text, first, last = scorers.condense(
        path, "2026-12-11", "2026-12-18", max_chars=CONDENSE_BUDGET
    )
    expect(TOKEN not in text, "the token survived redaction")
    expect("outside" not in text, "a record outside the window was kept")
    expect("ERROR: boom" in text, "the tool error was dropped")
    expect(len(text) <= CONDENSE_SLACK, f"condensed text is {len(text)} characters")
    expect_equal((first, last), ("2026-12-12T00:00:00Z", "2026-12-12T00:02:00Z"))


def test_condense_takes_its_times_from_the_subagents_too(tmp_path: Path) -> None:
    def event(moment: str) -> str:
        row = {"type": "user", "timestamp": moment, "message": {"content": "review the diff"}}
        return json.dumps(row) + "\n"

    path = tmp_path / "s.jsonl"
    path.write_text(event("2026-12-10T00:00:00Z"), encoding="utf-8")
    sub = tmp_path / "s" / "subagents" / "agent-x.jsonl"
    sub.parent.mkdir(parents=True)
    times = ("2026-12-12T01:00:00Z", "2026-12-12T02:00:00Z")
    # A file is not always in time order.
    lines = map(event, ("2026-12-12T01:30:00Z", times[1], times[0]))
    sub.write_text("".join(lines), encoding="utf-8")
    _, first, last = scorers.condense(path, "2026-12-11", "2026-12-18", max_chars=LONG_BUDGET)
    expect_equal((first, last), times)


def test_condense_keeps_long_sessions_and_summarizes_subagents(tmp_path: Path) -> None:
    path = tmp_path / "s.jsonl"
    records = [
        {
            "type": "user",
            "timestamp": f"2026-12-12T00:{i // 60:02d}:{i % 60:02d}Z",
            "message": {"content": f"step {i} " + "w" * 200},
        }
        for i in range(SESSION_COUNT)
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
    text, _, _ = scorers.condense(path, "2026-12-11", "2026-12-18", max_chars=LONG_BUDGET)
    expect(len(text) > LONG_FLOOR, f"condensed text is {len(text)} characters")
    expect("late [redacted]" in text, "the late token was not redacted in place")
