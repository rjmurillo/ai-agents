"""Replay the settlement filing cases through the judge CLI and GitHub boundary."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import TYPE_CHECKING, override

import pytest

from scripts.friction_judge import __main__ as judge
from scripts.friction_judge import cycle, ledger, recurrence, settlements
from scripts.friction_judge.findings import MAX_IDS, issue_body, read_findings, write_findings
from scripts.friction_judge.github_io import GitHubError
from tests.friction_judge.conftest import make_finding
from tests.friction_judge.fake_github import (
    CONFIG,
    LEDGER_ISSUE,
    LEDGER_TITLE,
    FakeGitHub,
    cycle_record,
    recurrence_state,
)
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.friction_judge.schema import IssueRow, JsonObject, JsonValue, ScriptData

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


class SettlementGitHub(FakeGitHub):
    lookup_down = False

    def __init__(self) -> None:
        super().__init__()
        self.milestones: dict[int, str | None] = {}

    @override
    def list_issues(
        self, *, label: str | None = None, search: str | None = None, state: str = "open"
    ) -> list[IssueRow]:
        ledger_label = CONFIG["ledger"]["label"]
        if state == "closed" and (label == ledger_label or (search and "author:" in search)):
            # Simulate an older archive outside the unfiltered result window.
            if not search:
                return []
            expect(f'label:"{ledger_label}"' in search, "closed ledger label filter")
            return [
                self._closed_row(n)
                for n in self.closed
                if ledger_label in self.issues[n]["labels"]
                and f"author:{self.issues[n].get('author', '')}" in search
            ]
        if search and ("in:title" in search or "in:body" in search):
            expect_equal(state, "closed")
            return self._closed_search(search)
        if state == "closed":
            return [self._closed_row(n) for n in self.closed if label in self.issues[n]["labels"]]
        return super().list_issues(label=label, search=search, state=state)

    def _closed_row(self, number: int) -> IssueRow:
        issue = self.issues[number]
        return {
            "number": number,
            "title": issue["title"],
            "author": issue.get("author", "rjmurillo"),
        }

    def _closed_search(self, query: str) -> list[IssueRow]:
        if self.lookup_down:
            message = "closed settlement search unavailable"
            raise GitHubError(message)
        expect('label:"friction"' in query, "closed issue queue filter")
        term = query.split('"', 2)[1]
        title_only = "in:title" in query
        return [
            self._closed_row(n)
            for n in self.closed
            if "friction" in self.issues[n]["labels"]
            and term in (self.issues[n]["title"] if title_only else self.issues[n]["body"])
            and (
                'milestone:"Future"' not in query or self.issue_context(n)["milestone"] == "Future"
            )
        ]

    @override
    def issue_context(self, number: int) -> ScriptData:
        issue = self.issues[number]
        return {
            "state": self.issue_state(number),
            "author": issue.get("author", "rjmurillo"),
            "body": issue["body"],
            "labels": issue["labels"],
            "milestone": self.milestones.get(number, "Future"),
        }


@pytest.fixture
def replay(run_dir: Path, monkeypatch: pytest.MonkeyPatch):
    _, meta = read_findings(run_dir / "findings.json")
    meta["window_start"] = "2026-12-19T00:00:00Z"
    meta["window_end"] = "2026-12-20T00:00:00Z"
    write_findings(run_dir / "findings.json", [], meta)
    (run_dir / "samples.json").write_text("[]", encoding="utf-8")
    recurrence.write_state(run_dir, recurrence_state())
    verdicts = run_dir / "verdicts.json"
    verdicts.write_text("[]", encoding="utf-8")
    github = SettlementGitHub()

    def connect(_owner: str, _repo: str, *, milestone: str) -> FakeGitHub:
        github.milestone = milestone
        return github

    monkeypatch.setattr(judge, "GitHub", connect)

    def ingest(records: list[JsonObject]) -> int:
        (run_dir / "settlement-reviews.json").write_text(json.dumps(records), encoding="utf-8")
        return judge.main(["ingest", "--run-dir", str(run_dir), "--verdicts", str(verdicts)])

    def file(*options: str) -> int:
        return judge.main(["file", "--run-dir", str(run_dir), *options])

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


def test_corroborating_receipts_over_the_id_limit_remain_in_the_issue(
    replay, run_dir: Path
) -> None:
    github, ingest, file = replay
    receipts = [
        f"https://github.com/rjmurillo/ai-agents/issues/{number}" for number in range(MAX_IDS)
    ]
    expect_equal(ingest([{**EVENT, "receipt": receipt} for receipt in receipts]), 0)
    expect_equal(file(), 0)
    [issue] = github.created
    expect(all(f"`{receipt}`" in issue["body"] for receipt in receipts), "issue lost a receipt")
    [finding] = read_findings(run_dir / "findings.json")[0]
    expect_equal(len(finding.ids), MAX_IDS)
    digest = settlements.evidence_fingerprint(finding)
    expect_equal(ingest([{**EVENT, "receipt": receipt} for receipt in reversed(receipts)]), 0)
    [reordered] = read_findings(run_dir / "findings.json")[0]
    expect_equal(settlements.evidence_fingerprint(reordered), digest)
    expect_equal(file(), 0)


def test_closed_explicit_duplicate_requires_a_trusted_author(replay, run_dir: Path) -> None:
    github, ingest, file = replay
    expect_equal(ingest([EVENT]), 0)
    expect_equal(file(), 0)
    [issue] = github.created
    [finding] = read_findings(run_dir / "findings.json")[0]
    number = issue["number"]
    github.issues[number]["author"] = "untrusted"
    (run_dir / "filing.json").rename(run_dir / "existing-filing.json")
    duplicate = f"{finding.key}={number}"
    expect_equal(file("--duplicate", duplicate), 0)
    github.closed.add(number)
    expect_equal(file("--duplicate", duplicate), 1)
    github.issues[number]["author"] = "rjmurillo"
    expect_equal(file("--duplicate", duplicate), 0)
    expect_equal(len(github.created), 1)


def test_explicit_settlement_duplicate_overrides_a_stale_open_match(replay, run_dir: Path) -> None:
    github, ingest, file = replay
    expect_equal(ingest([EVENT]), 0)
    expect_equal(file(), 0)
    [issue] = github.created
    [finding] = read_findings(run_dir / "findings.json")[0]
    stale = github.issues[issue["number"]]
    replacement = issue["number"] + 1
    github.issues[replacement] = stale.copy()
    stale["body"] = stale["body"].replace(OUTSTANDING, "An unrelated item.")
    (run_dir / "filing.json").rename(run_dir / "stale-filing.json")
    expect_equal(file("--duplicate", f"{finding.key}={replacement}"), 0)
    expect_equal(len(github.created), 1)


def test_filing_retry_accepts_crlf_issue_bodies(replay) -> None:
    github, ingest, file = replay
    expect_equal(ingest([EVENT]), 0)
    expect_equal(file(), 0)
    [issue] = github.created
    github.issues[issue["number"]]["body"] = issue["body"].replace("\n", "\r\n")
    expect_equal(file(), 0)
    expect_equal(len(github.created), 1)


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


def test_verified_review_survives_a_recorded_cycle_that_omitted_it(replay, run_dir: Path) -> None:
    github, ingest, file = replay
    recorded_at = datetime(2026, 12, 20, tzinfo=UTC)
    review = {**EVENT, "verified_at": "2026-12-19T23:58:00Z"}
    expect_equal(ingest([]), 0)
    expect_equal(file(), 0)
    record = cycle.record(CONFIG, github, run_dir, scan_tokens=0, now=recorded_at)

    _, meta = read_findings(run_dir / "findings.json")
    meta["window_start"] = record["window_end"]
    meta["window_end"] = "2026-12-20T06:00:00Z"
    meta["ledger_issue"] = record["ledger_issue"]
    write_findings(run_dir / "findings.json", [], meta)
    (run_dir / "filing.json").rename(run_dir / "prior-filing.json")
    expect_equal(ingest([review]), 0)
    expect_equal(file(), 0)
    expect(any(OUTSTANDING in row["body"] for row in github.created), "review lost after record")


def test_record_refuses_an_ingested_settlement_missing_from_the_plan(replay, run_dir: Path) -> None:
    github, ingest, file = replay
    expect_equal(file(), 0)
    expect_equal(ingest([EVENT]), 0)
    with pytest.raises(settlements.ReviewError, match="no filing outcome"):
        cycle.record(CONFIG, github, run_dir, scan_tokens=0, now=datetime(2026, 12, 20, tzinfo=UTC))


@pytest.mark.parametrize("unqualified", ["author", "milestone"])
def test_untrusted_closed_issue_cannot_acknowledge_settlement(
    replay, run_dir: Path, unqualified: str
) -> None:
    github, ingest, file = replay
    expect_equal(ingest([EVENT]), 0)
    expect_equal(file(), 0)
    [issue] = github.created
    number = issue["number"]
    if unqualified == "author":
        github.issues[number]["author"] = "another-contributor"
    else:
        github.milestones[number] = None
    github.closed.add(number)
    (run_dir / "filing.json").rename(run_dir / "untrusted-filing.json")
    expect_equal(file(), 0)
    expect_equal(len(github.created), 2)


def test_closed_lookup_failure_does_not_stop_unrelated_filing(replay, run_dir: Path) -> None:
    github, ingest, file = replay
    expect_equal(ingest([EVENT]), 0)
    path = run_dir / "findings.json"
    findings, meta = read_findings(path)
    write_findings(path, [*findings, make_finding("actions:red:other", [])], meta)

    github.lookup_down = True
    expect_equal(file(), 3)
    [unrelated] = github.created
    expect("actions:red:other" in unrelated["body"], "the unrelated filing was deferred")

    github.lookup_down = False
    expect_equal(file(), 0)
    expect_equal(len(github.created), 2)


def test_ingest_upgrades_legacy_findings_before_writing_settlement_evidence(
    replay, run_dir: Path
) -> None:
    _, ingest, _ = replay
    path = run_dir / "findings.json"
    old = json.loads(path.read_text(encoding="utf-8"))
    path.write_text(json.dumps({**old, "schema_version": 2}), encoding="utf-8")
    expect_equal(ingest([EVENT]), 0)
    findings, meta = read_findings(path)
    expect_equal(meta["schema_version"], 3)
    expect_equal(findings[0].evidence, [f"Outstanding item: {OUTSTANDING}"])


def test_renamed_closed_issue_reuses_its_body_key(replay, run_dir: Path) -> None:
    github, ingest, file = replay
    expect_equal(ingest([EVENT]), 0)
    expect_equal(file(), 0)
    [issue] = github.created
    number = issue["number"]
    github.issues[number]["title"] = "Triage hand-back review"
    github.closed.add(number)
    (run_dir / "filing.json").rename(run_dir / "renamed-filing.json")
    expect_equal(file(), 0)
    expect_equal(len(github.created), 1)


def test_closed_issue_keeps_its_identity_after_a_milestone_change(replay, run_dir: Path) -> None:
    github, ingest, file = replay
    expect_equal(ingest([EVENT]), 0)
    expect_equal(file(), 0)
    [issue] = github.created
    number = issue["number"]
    github.milestones[number] = "Next release"
    github.closed.add(number)
    (run_dir / "filing.json").rename(run_dir / "rescheduled-filing.json")
    expect_equal(file(), 0)
    expect_equal(len(github.created), 1)


def test_rotated_ledger_author_can_acknowledge_a_prior_filing(replay, run_dir: Path) -> None:
    github, ingest, file = replay
    expect_equal(ingest([EVENT]), 0)
    expect_equal(file(), 0)
    [issue] = github.created
    number = issue["number"]
    github.issues[number]["author"] = "old-judge"
    archive = 42
    github.issues[archive] = {
        "title": CONFIG["ledger"]["title"],
        "labels": [CONFIG["ledger"]["label"]],
        "body": "Archived judge ledger",
        "author": "old-judge",
    }
    github.closed.update({number, archive})
    (run_dir / "filing.json").rename(run_dir / "rotated-filing.json")
    expect_equal(file(), 0)
    expect_equal(len(github.created), 1)


def _remember_settlement(github: FakeGitHub, key: str, number: int) -> None:
    github.issues[LEDGER_ISSUE] = {"title": LEDGER_TITLE, "labels": ["friction-judge"], "body": ""}
    prior = cycle_record(
        duplicates={key: number},
        decision={"action": "continue", "cadence_minutes": 360, "reason": "filing complete"},
    )
    github.comments[LEDGER_ISSUE] = [{"author": "judge", "body": ledger.render_record(prior)}]


def test_unreadable_old_settlement_does_not_block_unrelated_filing(
    replay, run_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    github, _, file = replay
    _remember_settlement(github, "settlement-review:prior-attempt", 933)
    path = run_dir / "findings.json"
    _, meta = read_findings(path)
    write_findings(path, [make_finding("actions:red:other", [])], meta)

    def unreadable(_number: int) -> str:
        message = "historical settlement is unavailable"
        raise GitHubError(message)

    monkeypatch.setattr(github, "issue_state", unreadable)
    expect_equal(file(), 0)
    expect_equal(len(github.created), 1)


def test_repurposed_issue_is_rechecked_before_duplicate_acknowledgment(
    replay, run_dir: Path
) -> None:
    github, ingest, file = replay
    expect_equal(ingest([EVENT]), 0)
    findings, _ = read_findings(run_dir / "findings.json")
    number = 933
    _remember_settlement(github, findings[0].key, number)
    github.issues[number] = {"title": "Another issue", "labels": ["friction"], "body": "Other work"}
    expect_equal(file(), 0)
    expect_equal(len(github.created), 1)


def test_record_waits_for_corroborating_evidence_added_after_filing(replay, run_dir: Path) -> None:
    github, ingest, file = replay
    expect_equal(ingest([EVENT]), 0)
    expect_equal(file(), 0)
    [issue] = github.created
    extra = "A release checklist entry at /home/judge/checklist\nalso needed a hand-back."
    expect_equal(ingest([{**EVENT, "outstanding_items": [OUTSTANDING, extra]}]), 0)
    now = datetime(2026, 12, 20, tzinfo=UTC)
    with pytest.raises(settlements.ReviewError, match="evidence changed after filing"):
        cycle.record(CONFIG, github, run_dir, scan_tokens=0, now=now)
    expect_equal(file(), 1)

    findings, meta = read_findings(run_dir / "findings.json")
    github.issues[issue["number"]]["body"] = issue_body(
        findings[0], (meta["window_start"], meta["window_end"])
    )
    github.milestones[issue["number"]] = None
    expect_equal(file(), 1)
    github.milestones[issue["number"]] = "Future"
    expect_equal(file(), 0)
    expect_equal(len(github.created), 1)
    expect_equal(
        cycle.record(CONFIG, github, run_dir, scan_tokens=0, now=now)["new_filed"],
        [issue["number"]],
    )
