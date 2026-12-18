"""Ledger reading: summary, trust, claims, record validation, issue lookup."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest

from scripts.factory import loop_github as github
from scripts.factory import loop_ledger
from scripts.factory.loop_config import load_blueprint
from scripts.factory.loop_core import DEFAULT_BLUEPRINT, EXIT_LOGIC, LoopError
from tests.factory.factory_helpers import (
    CONFIG,
    LEDGER_TITLE,
    claim_comment,
    cycle_comment,
    record,
    records,
)

MARKER = CONFIG["cycle_marker"]
NOW = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)
TYPES = load_blueprint(DEFAULT_BLUEPRINT)["types"]


class TestSummary:
    def test_streak_counts_consecutive_no_pr(self) -> None:
        summary = loop_ledger.summarize_ledger(records("pr", "no-pr", "no-pr"), 2)
        assert summary == {"last_cycle": 3, "streak_without_pr": 2, "abort": True}

    def test_pr_resets_streak(self) -> None:
        summary = loop_ledger.summarize_ledger(records("no-pr", "no-pr", "pr", "no-pr"), 2)
        assert summary == {"last_cycle": 4, "streak_without_pr": 1, "abort": False}

    def test_empty_ledger(self) -> None:
        summary = loop_ledger.summarize_ledger([], 2)
        assert summary == {"last_cycle": 0, "streak_without_pr": 0, "abort": False}

    def test_newest_aborted_sets_abort(self) -> None:
        summary = loop_ledger.summarize_ledger(records("pr", "aborted"), 2)
        assert summary["abort"] is True
        assert summary["streak_without_pr"] == 0

    def test_old_aborted_does_not_abort_after_pr(self) -> None:
        assert loop_ledger.summarize_ledger(records("aborted", "pr"), 2)["abort"] is False

    def test_order_is_by_cycle_not_position(self) -> None:
        shuffled = [record(3, "pr"), record(1, "no-pr"), record(2, "no-pr")]
        summary = loop_ledger.summarize_ledger(shuffled, 2)
        assert summary == {"last_cycle": 3, "streak_without_pr": 0, "abort": False}

    def test_no_op_is_not_an_outcome(self) -> None:
        assert "no-op" not in loop_ledger.CYCLE_OUTCOMES


class TestReadLedger:
    def test_reads_records_and_flags_unreadable(self) -> None:
        comments = [
            cycle_comment(record(1, "pr"), 10, MARKER),
            {"id": 11, "author_association": "OWNER", "body": "no marker here"},
            {"id": 12, "author_association": "OWNER", "body": f"{MARKER}\n```json\n{{x\n```"},
            {"id": 13, "author_association": "OWNER", "body": f"{MARKER}\nno block"},
            cycle_comment(record(2, "no-op"), 14, MARKER),
            {"id": 15, "author_association": "OWNER", "body": None},
        ]
        read = loop_ledger.read_ledger(comments, MARKER)
        assert [r["cycle"] for r in read.records] == [1]
        assert read.unreadable == [12, 13, 14]

    def test_non_finite_numbers_make_a_record_unreadable(self) -> None:
        body = f'{MARKER}\n```json\n{{"cycle": NaN, "outcome": "pr"}}\n```'
        comment = {"id": 1, "author_association": "OWNER", "body": body}
        read = loop_ledger.read_ledger([comment], MARKER)
        assert read.records == []
        assert read.unreadable == [1]

    def test_forged_records_are_ignored_and_reported(self) -> None:
        comments = [
            cycle_comment(record(1, "pr"), 1, MARKER),
            cycle_comment(record(2, "aborted"), 2, MARKER, association="NONE"),
        ]
        read = loop_ledger.read_ledger(comments, MARKER)
        assert [r["cycle"] for r in read.records] == [1]
        assert read.untrusted == [2]
        assert read.unreadable == []


class TestClaimState:
    def _read(self, *comments: dict[str, Any]) -> loop_ledger.LedgerRead:
        return loop_ledger.read_ledger(list(comments), MARKER)

    def test_no_claims(self) -> None:
        state = loop_ledger.claim_state(self._read(), NOW, 240)
        assert state == {"claimed_at": None, "claim_active": False}

    def test_fresh_claim_after_the_last_record_is_active(self) -> None:
        read = self._read(
            cycle_comment(record(1, "pr"), 1, MARKER),
            claim_comment("2026-06-01T11:00:00+00:00"),
        )
        state = loop_ledger.claim_state(read, NOW, 240)
        assert state == {"claimed_at": "2026-06-01T11:00:00+00:00", "claim_active": True}

    def test_claim_older_than_two_cadences_is_stale(self) -> None:
        # 2 x 240 = 480 minutes. 12:00 minus 480 minutes is 04:00.
        stale = self._read(claim_comment("2026-06-01T03:59:00+00:00"))
        edge = self._read(claim_comment("2026-06-01T04:01:00+00:00"))
        assert loop_ledger.claim_state(stale, NOW, 240)["claim_active"] is False
        assert loop_ledger.claim_state(edge, NOW, 240)["claim_active"] is True

    def test_claim_before_the_newest_record_is_done(self) -> None:
        read = self._read(
            claim_comment("2026-06-01T11:00:00+00:00", 1),
            cycle_comment(record(1, "pr"), 2, MARKER),
        )
        state = loop_ledger.claim_state(read, NOW, 240)
        assert state["claim_active"] is False
        assert state["claimed_at"] == "2026-06-01T11:00:00+00:00"

    def test_offset_timestamps_are_normalised_to_utc(self) -> None:
        read = self._read(claim_comment("2026-06-01T13:00:00+02:00"))
        assert loop_ledger.claim_state(read, NOW, 240)["claimed_at"] == "2026-06-01T11:00:00+00:00"

    def test_newest_claim_wins(self) -> None:
        read = self._read(
            claim_comment("2026-06-01T03:00:00+00:00", 1),
            claim_comment("2026-06-01T11:30:00+00:00", 2),
        )
        assert loop_ledger.claim_state(read, NOW, 240)["claim_active"] is True

    def test_forged_claim_is_ignored(self) -> None:
        read = self._read(claim_comment("2026-06-01T11:59:00+00:00", association="NONE"))
        assert read.claims == []
        assert loop_ledger.claim_state(read, NOW, 240)["claim_active"] is False

    @pytest.mark.parametrize("started", ["yesterday", "2026-06-01T11:00:00", 5, None])
    def test_unreadable_claims_are_flagged_not_used(self, started: Any) -> None:
        read = self._read(claim_comment(started, 9))
        assert read.claims == []
        assert read.unreadable == [9]


class TestValidateCycleRecord:
    def test_valid(self) -> None:
        assert loop_ledger.validate_cycle_record(record(1, "pr"), TYPES) == []
        assert loop_ledger.validate_cycle_record(record(2, "no-pr"), TYPES) == []
        assert loop_ledger.validate_cycle_record(record(3, "aborted"), TYPES) == []

    def test_missing_unknown_and_bad_outcome(self) -> None:
        bad = record(1, "later")
        del bad["prs"]
        bad["extra"] = 1
        errors = loop_ledger.validate_cycle_record(bad, TYPES)
        assert "field 'prs' is missing" in errors
        assert "field 'extra' is not in types.CycleRecord" in errors
        assert any("outcome" in e for e in errors)

    def test_no_op_is_rejected(self) -> None:
        errors = loop_ledger.validate_cycle_record(record(1, "no-op"), TYPES)
        assert any("outcome" in e for e in errors)

    def test_wrong_types_and_zero_cycle(self) -> None:
        bad = record(0, "pr")
        bad["worked"] = ["one"]
        errors = loop_ledger.validate_cycle_record(bad, TYPES)
        assert any("'worked'" in e for e in errors)
        assert "field 'cycle' must be at least 1" in errors

    def test_pr_outcome_needs_prs(self) -> None:
        errors = loop_ledger.validate_cycle_record(record(1, "pr", prs=[]), TYPES)
        assert "outcome 'pr' needs a non-empty 'prs'" in errors

    def test_no_pr_outcome_needs_empty_prs(self) -> None:
        errors = loop_ledger.validate_cycle_record(record(1, "no-pr", prs=["x"]), TYPES)
        assert "outcome 'no-pr' needs an empty 'prs'" in errors

    def test_not_an_object_and_missing_type(self) -> None:
        assert loop_ledger.validate_cycle_record([], TYPES) == ["record must be a JSON object"]
        assert loop_ledger.validate_cycle_record({}, {}) == [
            "blueprint types.CycleRecord is missing"
        ]


class TestFindLedgerIssue:
    def _find(self, monkeypatch: pytest.MonkeyPatch, issues: list[dict[str, Any]]) -> Any:
        asked: list[str] = []

        def fetch(owner: str, repo: str, label: str, state: str) -> list[dict[str, Any]]:
            asked.append(state)
            return issues

        monkeypatch.setattr(github, "fetch_issues", fetch)
        config = {**CONFIG, "ledger_issue_title": LEDGER_TITLE}
        result = loop_ledger.find_ledger_issue("o", "r", config)
        assert asked == ["all"]
        return result

    @staticmethod
    def _issue(number: int, state: str = "open", **extra: Any) -> dict[str, Any]:
        base = {"number": number, "title": LEDGER_TITLE, "state": state}
        return {**base, "author_association": "OWNER", **extra}

    def test_none_when_absent(self, monkeypatch: pytest.MonkeyPatch) -> None:
        assert self._find(monkeypatch, []) is None
        assert self._find(monkeypatch, [self._issue(1, title="other")]) is None

    def test_open_match(self, monkeypatch: pytest.MonkeyPatch) -> None:
        assert self._find(monkeypatch, [self._issue(9), self._issue(4)])["number"] == 4

    def test_closed_ledger_is_an_error_not_a_reset(self, monkeypatch: pytest.MonkeyPatch) -> None:
        with pytest.raises(LoopError) as excinfo:
            self._find(monkeypatch, [self._issue(5, "closed")])
        assert excinfo.value.code == EXIT_LOGIC
        assert "#5 is closed" in excinfo.value.message
        assert "reset" in excinfo.value.message

    def test_open_ledger_wins_over_a_closed_one(self, monkeypatch: pytest.MonkeyPatch) -> None:
        found = self._find(monkeypatch, [self._issue(5, "closed"), self._issue(8)])
        assert found["number"] == 8

    def test_untrusted_and_pull_request_matches_are_skipped(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        issues = [
            self._issue(3, author_association="NONE"),
            self._issue(4, pull_request={"url": "x"}),
            self._issue(6, "closed", author_association="NONE"),
        ]
        assert self._find(monkeypatch, issues) is None
