"""Ledger reading: summary, trust, claims, record validation, issue lookup."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import cast

import pytest

from scripts.factory import loop_github as github
from scripts.factory import loop_ledger, loop_streak
from scripts.factory.loop_config import Config, load_blueprint
from scripts.factory.loop_core import (
    DEFAULT_BLUEPRINT,
    EXIT_LOGIC,
    Comment,
    CycleRecord,
    Issue,
    Json,
    JsonObject,
    LoopError,
)
from tests.factory.factory_helpers import (
    CONFIG,
    LEDGER_TITLE,
    check_contains,
    check_equal,
    check_flag,
    claim_comment,
    comment,
    cycle_comment,
    pr_record,
    record,
    record_with,
    records,
)

MARKER = CONFIG["cycle_marker"]
NOW = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)
CADENCE = 240
ABORT_AFTER = 2
TYPES = load_blueprint(DEFAULT_BLUEPRINT)["types"]
CLAIM_ISO = "2026-06-01T11:00:00+00:00"


def _loose(rec: CycleRecord) -> JsonObject:
    return cast("JsonObject", dict(rec))


def _validate(rec: CycleRecord) -> list[str]:
    return loop_ledger.validate_cycle_record(_loose(rec), TYPES)


def _read(*comments: Comment) -> loop_ledger.LedgerRead:
    return loop_ledger.read_ledger(list(comments), MARKER)


def _cycles(read: loop_ledger.LedgerRead) -> list[int]:
    return [rec["cycle"] for rec in read.records]


def test_streak_counts_consecutive_no_pr() -> None:
    summary = loop_streak.summarize_ledger(records("pr", "no-pr", "no-pr"), ABORT_AFTER)
    check_equal(summary, {"last_cycle": 3, "streak_without_pr": 2, "abort": True}, "summary")


def test_pr_resets_streak() -> None:
    summary = loop_streak.summarize_ledger(records("no-pr", "no-pr", "pr", "no-pr"), ABORT_AFTER)
    check_equal(summary, {"last_cycle": 4, "streak_without_pr": 1, "abort": False}, "summary")


def test_empty_ledger() -> None:
    summary = loop_streak.summarize_ledger([], ABORT_AFTER)
    check_equal(summary, {"last_cycle": 0, "streak_without_pr": 0, "abort": False}, "summary")


def test_newest_aborted_sets_abort() -> None:
    summary = loop_streak.summarize_ledger(records("pr", "aborted"), ABORT_AFTER)
    check_flag(summary["abort"], "abort", expected=True)
    check_equal(summary["streak_without_pr"], 0, "streak")


def test_old_aborted_does_not_abort_after_pr() -> None:
    summary = loop_streak.summarize_ledger(records("aborted", "pr"), ABORT_AFTER)
    check_flag(summary["abort"], "abort", expected=False)


def test_order_is_by_cycle_not_position() -> None:
    shuffled = [record(3, "pr"), record(1, "no-pr"), record(2, "no-pr")]
    summary = loop_streak.summarize_ledger(shuffled, ABORT_AFTER)
    check_equal(summary, {"last_cycle": 3, "streak_without_pr": 0, "abort": False}, "summary")


def test_no_op_is_not_an_outcome() -> None:
    check_flag("no-op" in loop_ledger.CYCLE_OUTCOMES, "no-op listed", expected=False)


def test_reads_records_and_flags_unreadable() -> None:
    comments = [
        cycle_comment(record(1, "pr"), 10, MARKER),
        comment("no marker here", comment_id=11),
        comment(f"{MARKER}\n```json\n{{x\n```", comment_id=12),
        comment(f"{MARKER}\nno block", comment_id=13),
        cycle_comment(record(2, "no-op"), 14, MARKER),
        comment(None, comment_id=15),
    ]
    read = loop_ledger.read_ledger(comments, MARKER)
    check_equal(_cycles(read), [1], "cycles")
    check_equal(read.unreadable, [12, 13, 14], "unreadable")


def test_non_finite_numbers_make_a_record_unreadable() -> None:
    body = f'{MARKER}\n```json\n{{"cycle": NaN, "outcome": "pr"}}\n```'
    read = loop_ledger.read_ledger([comment(body, comment_id=1)], MARKER)
    check_equal(read.records, [], "records")
    check_equal(read.unreadable, [1], "unreadable")


def test_forged_records_are_ignored_and_reported() -> None:
    comments = [
        cycle_comment(record(1, "pr"), 1, MARKER),
        cycle_comment(record(2, "aborted"), 2, MARKER, association="NONE"),
    ]
    read = loop_ledger.read_ledger(comments, MARKER)
    check_equal(_cycles(read), [1], "cycles")
    check_equal(read.untrusted, [2], "untrusted")
    check_equal(read.unreadable, [], "unreadable")


def test_no_claims() -> None:
    state = loop_ledger.claim_state(_read(), NOW, CADENCE)
    check_equal(state, {"claimed_at": None, "claim_active": False}, "state")


def test_fresh_claim_after_the_last_record_is_active() -> None:
    read = _read(cycle_comment(record(1, "pr"), 1, MARKER), claim_comment(CLAIM_ISO))
    state = loop_ledger.claim_state(read, NOW, CADENCE)
    check_equal(state, {"claimed_at": CLAIM_ISO, "claim_active": True}, "state")


def test_claim_older_than_two_cadences_is_stale() -> None:
    # 2 x 240 = 480 minutes. 12:00 minus 480 minutes is 04:00.
    stale = _read(claim_comment("2026-06-01T03:59:00+00:00"))
    edge = _read(claim_comment("2026-06-01T04:01:00+00:00"))
    check_flag(
        loop_ledger.claim_state(stale, NOW, CADENCE)["claim_active"], "stale", expected=False
    )
    check_flag(loop_ledger.claim_state(edge, NOW, CADENCE)["claim_active"], "edge", expected=True)


def test_claim_before_the_newest_record_is_done() -> None:
    read = _read(claim_comment(CLAIM_ISO, 1), cycle_comment(record(1, "pr"), 2, MARKER))
    state = loop_ledger.claim_state(read, NOW, CADENCE)
    check_flag(state["claim_active"], "claim_active", expected=False)
    check_equal(state["claimed_at"], CLAIM_ISO, "claimed_at")


def test_offset_timestamps_are_normalised_to_utc() -> None:
    read = _read(claim_comment("2026-06-01T13:00:00+02:00"))
    check_equal(loop_ledger.claim_state(read, NOW, CADENCE)["claimed_at"], CLAIM_ISO, "claimed_at")


def test_newest_claim_wins() -> None:
    read = _read(
        claim_comment("2026-06-01T03:00:00+00:00", 1), claim_comment("2026-06-01T11:30:00+00:00", 2)
    )
    check_flag(
        loop_ledger.claim_state(read, NOW, CADENCE)["claim_active"], "claim_active", expected=True
    )


def test_forged_claim_is_ignored() -> None:
    read = _read(claim_comment("2026-06-01T11:59:00+00:00", association="NONE"))
    check_equal(read.claims, [], "claims")
    check_flag(
        loop_ledger.claim_state(read, NOW, CADENCE)["claim_active"], "claim_active", expected=False
    )


@pytest.mark.parametrize("started", ["yesterday", "2026-06-01T11:00:00", 5, None])
def test_unreadable_claims_are_flagged_not_used(started: Json) -> None:
    read = _read(claim_comment(started, 9))
    check_equal(read.claims, [], "claims")
    check_equal(read.unreadable, [9], "unreadable")


@pytest.mark.parametrize("outcome", ["pr", "no-pr", "aborted"])
def test_valid_record(outcome: str) -> None:
    rec = pr_record(1) if outcome == "pr" else record(1, outcome)
    check_equal(_validate(rec), [], "errors")


def test_a_pr_record_needs_a_shipped_entry() -> None:
    bare = _loose(record(1, "pr"))
    errors = loop_ledger.validate_cycle_record(bare, TYPES)
    check_contains("\n".join(errors), "'shipped' is a required property")
    empty: JsonObject = {**bare, "shipped": []}
    check_flag(
        bool(loop_ledger.validate_cycle_record(empty, TYPES)),
        "empty shipped list is refused",
        expected=True,
    )


def test_missing_unknown_and_bad_outcome() -> None:
    bad = _loose(record(1, "later"))
    del bad["prs"]
    bad["extra"] = 1
    errors = "\n".join(loop_ledger.validate_cycle_record(bad, TYPES))
    check_contains(errors, "'prs' is a required property", "'extra' was unexpected", "outcome")


def test_no_op_is_rejected() -> None:
    errors = "\n".join(_validate(record(1, "no-op")))
    check_contains(errors, "outcome")


def test_wrong_types_and_zero_cycle() -> None:
    bad = _loose(record(0, "pr"))
    bad["worked"] = ["one"]
    errors = "\n".join(loop_ledger.validate_cycle_record(bad, TYPES))
    check_contains(errors, "worked", "cycle: 0 is less than the minimum of 1")


def test_pr_outcome_needs_prs() -> None:
    errors = "\n".join(_validate(record_with(1, "pr", [])))
    check_contains(errors, "prs")


def test_no_pr_outcome_needs_empty_prs() -> None:
    errors = "\n".join(_validate(record_with(1, "no-pr", ["x"])))
    check_contains(errors, "prs")


def test_not_an_object_and_missing_type() -> None:
    errors = "\n".join(loop_ledger.validate_cycle_record([], TYPES))
    check_contains(errors, "is not of type 'object'")
    check_equal(
        loop_ledger.validate_cycle_record({}, {}),
        ["blueprint types.CycleRecord is missing"],
        "errors",
    )


def _ledger_issue(number: int, state: str = "open", **extra: Json) -> Issue:
    base = {"number": number, "title": LEDGER_TITLE, "state": state, "author_association": "OWNER"}
    return cast("Issue", {**base, **extra})


def _find(monkeypatch: pytest.MonkeyPatch, issues: list[Issue]) -> Issue | None:
    asked: list[str] = []

    def fetch(_owner: str, _repo: str, _label: str, state: str) -> list[Issue]:
        asked.append(state)
        return issues

    monkeypatch.setattr(github, "fetch_issues", fetch)
    config = cast("Config", {**CONFIG, "ledger_issue_title": LEDGER_TITLE})
    found = loop_ledger.find_ledger_issue("o", "r", config)
    check_equal(asked, ["all"], "states asked")
    return found


def test_none_when_absent(monkeypatch: pytest.MonkeyPatch) -> None:
    check_equal(_find(monkeypatch, []), None, "empty")
    check_equal(_find(monkeypatch, [_ledger_issue(1, title="other")]), None, "other title")


def test_open_match(monkeypatch: pytest.MonkeyPatch) -> None:
    found = _find(monkeypatch, [_ledger_issue(9), _ledger_issue(4)])
    check_equal(found["number"] if found else None, 4, "number")


def test_closed_ledger_is_an_error_not_a_reset(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(LoopError, match="#5 is closed") as excinfo:
        _find(monkeypatch, [_ledger_issue(5, "closed")])
    check_equal(excinfo.value.code, EXIT_LOGIC, "code")
    check_contains(excinfo.value.message, "reset")


def test_a_closed_lowest_ledger_is_never_replaced_by_a_higher_open_one(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with pytest.raises(LoopError, match="#5 is closed") as excinfo:
        _find(monkeypatch, [_ledger_issue(5, "closed"), _ledger_issue(8)])
    check_equal(excinfo.value.code, EXIT_LOGIC, "code")


def test_the_lowest_open_ledger_wins_over_a_higher_closed_one(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    found = _find(monkeypatch, [_ledger_issue(8, "closed"), _ledger_issue(5)])
    check_equal(found["number"] if found else None, 5, "number")


def test_untrusted_and_pull_request_matches_are_skipped(monkeypatch: pytest.MonkeyPatch) -> None:
    issues = [
        _ledger_issue(3, author_association="NONE"),
        _ledger_issue(4, pull_request={"url": "x"}),
        _ledger_issue(6, "closed", author_association="NONE"),
    ]
    check_equal(_find(monkeypatch, issues), None, "found")
