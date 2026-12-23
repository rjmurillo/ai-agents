"""Replay the settlement filing cases through the judge CLI and GitHub boundary."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from scripts.friction_judge import __main__ as judge
from scripts.friction_judge.findings import read_findings, write_findings
from tests.friction_judge.fake_github import FakeGitHub
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.friction_judge.schema import JsonObject, JsonValue

THREAD = "t3-thread://v2/00000000-0000-4000-8000-000000000001/mcp:fixture-1"
RECEIPT = "https://github.com/rjmurillo/ai-agents/issues/8278"
OUTSTANDING = "Duplicate-close evidence still owed to the release thread."
EVENT: JsonObject = {
    "outcome": "failed",
    "thread": THREAD,
    "attempted_at": "2026-12-19T23:51:50.610Z",
    "outstanding_items": [OUTSTANDING],
    "rework_cycles": 1,
    "receipt": RECEIPT,
}


@pytest.fixture
def replay(run_dir: Path, monkeypatch: pytest.MonkeyPatch):
    _, meta = read_findings(run_dir / "findings.json")
    meta["window_start"] = "2026-12-19T00:00:00Z"
    meta["window_end"] = "2026-12-20T00:00:00Z"
    write_findings(run_dir / "findings.json", [], meta)
    (run_dir / "samples.json").write_text("[]", encoding="utf-8")
    verdicts = run_dir / "verdicts.json"
    verdicts.write_text("[]", encoding="utf-8")
    github = FakeGitHub()

    def connect(_owner: str, _repo: str, *, milestone: str) -> FakeGitHub:
        github.milestone = milestone
        return github

    monkeypatch.setattr(judge, "GitHub", connect)

    def ingest(records: list[JsonObject]) -> int:
        (run_dir / "settlement-reviews.json").write_text(json.dumps(records), encoding="utf-8")
        return judge.main(["ingest", "--run-dir", str(run_dir), "--verdicts", str(verdicts)])

    def file() -> int:
        return judge.main(["file", "--run-dir", str(run_dir)])

    return github, ingest, file


def test_audited_hand_back_produces_a_milestoned_friction_issue(replay) -> None:
    github, ingest, file = replay
    expect_equal(ingest([EVENT]), 0)
    expect_equal(file(), 0)
    expect_equal(len(github.created), 1)
    [issue] = github.created
    for text in (THREAD, OUTSTANDING, RECEIPT, "1 iteration_cycles_events", "1/1 (100%)"):
        expect(text in issue["body"], f"filed issue lacks {text}")
    expect_equal(github.milestone, "Future")
    expect_equal(issue["labels"], ["friction"])


@pytest.mark.parametrize("outcome", ["passed", "held", "unverified"])
def test_non_failures_do_not_file(replay, outcome: str) -> None:
    github, ingest, file = replay
    expect_equal(ingest([{"outcome": outcome}]), 0)
    expect_equal(file(), 0)
    expect_equal(github.created, [])


@pytest.mark.parametrize("cycles", [None, 0, True])
def test_unmeasured_failure_is_refused(replay, cycles: JsonValue) -> None:
    github, ingest, _ = replay
    expect_equal(ingest([{**EVENT, "rework_cycles": cycles}]), 1)
    expect_equal(github.created, [])


def test_repeated_receipt_produces_one_issue(replay) -> None:
    github, ingest, file = replay
    expect_equal(ingest([EVENT, EVENT]), 0)
    expect_equal(file(), 0)
    expect_equal(ingest([EVENT]), 0)
    expect_equal(file(), 0)
    expect_equal(len(github.created), 1)


def test_distinct_attempts_on_one_thread_are_fileable(replay) -> None:
    github, ingest, file = replay
    second = {**EVENT, "attempted_at": "2026-12-19T23:59:50Z"}
    expect_equal(ingest([EVENT, second]), 0)
    expect_equal(file(), 0)
    expect_equal(len(github.created), 2)


def test_receipt_from_an_earlier_window_is_skipped(replay) -> None:
    github, ingest, file = replay
    expect_equal(ingest([{**EVENT, "attempted_at": "2026-12-18T10:30:00Z"}]), 0)
    expect_equal(file(), 0)
    expect_equal(github.created, [])


def test_delayed_evidence_is_filed_in_the_review_window(replay) -> None:
    github, ingest, file = replay
    late = {**EVENT, "attempted_at": "2026-12-18T10:30:00Z", "reviewed_at": EVENT["attempted_at"]}
    expect_equal(ingest([late]), 0)
    expect_equal(file(), 0)
    [issue] = github.created
    expect("2026-12-18T10:30:00Z to 2026-12-19T23:51:50.610000Z" in issue["body"], "cost span")


def test_closed_attempt_is_not_refiled_in_a_new_cycle(replay, run_dir: Path) -> None:
    github, ingest, file = replay
    expect_equal(ingest([EVENT]), 0)
    expect_equal(file(), 0)
    [issue] = github.created
    event = issue["title"].rsplit("(", 1)[1].rstrip(")")
    github.search_hits[event] = [issue["number"]]
    github.closed.add(issue["number"])
    (run_dir / "filing.json").rename(run_dir / "prior-filing.json")
    expect_equal(ingest([EVENT]), 0)
    expect_equal(file(), 0)
    expect_equal(len(github.created), 1)


def test_corroborating_receipts_share_one_cost_and_issue(replay) -> None:
    github, ingest, file = replay
    corroboration = "https://github.com/rjmurillo/ai-agents/issues/8277"
    other_item = "The missing follow-up still needed an issue."
    another = {
        **EVENT,
        "receipt": corroboration,
        "reviewed_at": "2026-12-19T23:58:00Z",
        "outstanding_items": [OUTSTANDING, other_item],
    }
    expect_equal(ingest([EVENT, another]), 0)
    expect_equal(file(), 0)
    [issue] = github.created
    for text in (THREAD, RECEIPT, corroboration, other_item, "1 iteration_cycles_events"):
        expect(text in issue["body"], f"filed issue lacks {text}")
    expect_equal(issue["body"].count(OUTSTANDING), 1)


def test_recovered_review_files_with_its_original_receipt(replay) -> None:
    github, ingest, file = replay
    recovered = {
        **EVENT,
        "attempted_at": "2026-12-18T10:30:00Z",
        "reviewed_at": "2026-12-18T11:40:00Z",
        "verified_at": "2026-12-20T00:10:00Z",
    }
    expect_equal(ingest([recovered]), 0)
    expect_equal(file(), 0)
    [issue] = github.created
    expect(RECEIPT in issue["body"], "the issue lost the original receipt")
    expect("2026-12-18T10:30:00Z to 2026-12-18T11:40:00Z" in issue["body"], "cost span")


def test_corroboration_with_conflicting_cost_is_refused(replay) -> None:
    github, ingest, _ = replay
    expect_equal(ingest([EVENT, {**EVENT, "rework_cycles": 2}]), 1)
    expect_equal(github.created, [])
