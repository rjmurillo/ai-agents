"""Shipped findings: pending live checks, the shipped queue status, and the ledger output."""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import TYPE_CHECKING, cast

import pytest

from scripts.factory import improvement_loop as cli
from scripts.factory import loop_github as github
from scripts.factory import loop_ledger, loop_queue, loop_shipped
from scripts.factory.loop_core import EXIT_LOGIC, EXIT_OK, JsonObject
from tests.factory import judge_fixtures
from tests.factory.factory_helpers import (
    CONFIG,
    LEDGER_TITLE,
    PR_URL,
    FakeGitHub,
    check_equal,
    check_flag,
    cycle_comment,
    issue,
    pr_record,
    printed,
    record_with,
    write_record,
)

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from scripts.factory.loop_core import Comment, CycleRecord, Issue

KEY = "transcripts:tool-failure:655673dc24c4"
OTHER_KEY = "hub:spend-anomaly:claude-cli"
PR_A = "https://example.test/pr/10"
PR_B = "https://example.test/pr/11"
TOOL_ISSUE = 8188
PRE_COUNT = 11
LEDGER_NUMBER = 7
MERGED = "2026-02-01T00:00:00Z"
AFTER_MERGE = "2026-03-01T00:00:00Z"


def shipped(
    key: str = KEY, pr: str = PR_A, pre_count: int = PRE_COUNT, number: int = TOOL_ISSUE
) -> JsonObject:
    return {
        "issue": number,
        "friction_key": key,
        "pr": pr,
        "pre_count": pre_count,
        "merged_at": MERGED,
    }


def checked(key: str = KEY, pr: str = PR_A, post_count: int = 3) -> JsonObject:
    return {
        "friction_key": key,
        "pr": pr,
        "post_count": post_count,
        "moved": post_count < PRE_COUNT,
    }


def rec(
    cycle: int,
    outcome: str = "pr",
    *,
    shipped_items: Sequence[JsonObject] = (),
    checked_items: Sequence[JsonObject] = (),
    worked: Sequence[int] = (1,),
) -> CycleRecord:
    record = record_with(cycle, outcome, [PR_URL] if outcome == "pr" else [])
    record["worked"] = list(worked)
    if shipped_items:
        record["shipped"] = list(shipped_items)
    if checked_items:
        record["live_checked"] = list(checked_items)
    return record


def _pending_pairs(records: list[CycleRecord]) -> list[tuple[str, str]]:
    return [
        (entry["friction_key"], entry["pr"]) for entry in loop_shipped.pending_live_checks(records)
    ]


def test_a_shipped_entry_with_no_later_check_is_pending() -> None:
    records = [rec(1, shipped_items=[shipped()])]
    check_equal(_pending_pairs(records), [(KEY, PR_A)], "pending")


def test_a_later_live_check_clears_the_entry() -> None:
    records = [
        rec(1, shipped_items=[shipped()]),
        rec(2, "no-pr", checked_items=[checked()], worked=[]),
    ]
    check_equal(_pending_pairs(records), [], "pending")


def test_an_earlier_record_does_not_clear_an_entry() -> None:
    records = [
        rec(1, "no-pr", checked_items=[checked()], worked=[]),
        rec(2, shipped_items=[shipped()]),
    ]
    check_equal(_pending_pairs(records), [(KEY, PR_A)], "pending")


def test_the_record_that_shipped_does_not_check_its_own_entry() -> None:
    records = [rec(1, shipped_items=[shipped()], checked_items=[checked()])]
    check_equal(_pending_pairs(records), [(KEY, PR_A)], "pending")


def test_the_check_must_match_both_the_key_and_the_pr() -> None:
    records = [
        rec(1, shipped_items=[shipped(), shipped(OTHER_KEY, PR_B)]),
        rec(2, "no-pr", checked_items=[checked(KEY, PR_B)], worked=[]),
    ]
    check_equal(_pending_pairs(records), [(KEY, PR_A), (OTHER_KEY, PR_B)], "pending")


def test_records_are_read_by_cycle_number_not_list_order() -> None:
    records = [
        rec(2, "no-pr", checked_items=[checked()], worked=[]),
        rec(1, shipped_items=[shipped()]),
    ]
    check_equal(_pending_pairs(records), [], "pending")


@pytest.mark.parametrize(
    "bad",
    [
        {"issue": 1, "friction_key": KEY, "pr": PR_A, "merged_at": MERGED},
        {"issue": 1, "friction_key": KEY, "pr": PR_A, "pre_count": 1},
        {"issue": "1", "friction_key": KEY, "pr": PR_A, "pre_count": 1, "merged_at": MERGED},
        {"issue": 1, "friction_key": KEY, "pr": "", "pre_count": 1, "merged_at": MERGED},
        {"issue": 1, "friction_key": KEY, "pr": PR_A, "pre_count": -1, "merged_at": MERGED},
    ],
)
def test_a_malformed_shipped_entry_is_dropped(bad: JsonObject) -> None:
    records = [rec(1, shipped_items=[bad, shipped()])]
    check_equal(_pending_pairs(records), [(KEY, PR_A)], "pending")


def test_a_malformed_live_check_does_not_clear_an_entry() -> None:
    bad: JsonObject = {"friction_key": KEY, "pr": PR_A, "moved": True}
    records = [rec(1, shipped_items=[shipped()]), rec(2, "no-pr", checked_items=[bad], worked=[])]
    check_equal(_pending_pairs(records), [(KEY, PR_A)], "pending")


def test_an_entry_without_a_friction_key_is_valid() -> None:
    records = [rec(1, shipped_items=[shipped(key="", number=5)])]
    check_equal(_pending_pairs(records), [("", PR_A)], "pending")


def test_shipped_state_lists_pending_and_checked_entries() -> None:
    records = [
        rec(1, shipped_items=[shipped()]),
        rec(2, "no-pr", checked_items=[checked()], worked=[]),
        rec(3, shipped_items=[shipped(OTHER_KEY, PR_B, number=8184)]),
    ]
    state = loop_shipped.shipped_state(records)
    check_equal([entry["issue"] for entry in state.entries], [TOOL_ISSUE, 8184], "entries")
    check_equal([entry["issue"] for entry in state.pending], [8184], "pending")
    check_equal(loop_shipped.shipped_state([rec(1)]), loop_queue.NO_SHIPPED, "empty")


def test_a_live_check_only_cycle_is_recognised() -> None:
    only = rec(2, "no-pr", checked_items=[checked()], worked=[])
    check_flag(loop_shipped.is_live_check_only(only), "live-check only", expected=True)
    for other in (
        rec(2, "no-pr", checked_items=[checked()], worked=[5]),
        rec(2, "no-pr", worked=[]),
        rec(2, "pr", checked_items=[checked()], worked=[]),
    ):
        check_flag(loop_shipped.is_live_check_only(other), "other cycle", expected=False)


def test_a_live_check_only_cycle_does_not_count_toward_the_abort_streak() -> None:
    records = [
        rec(1, "no-pr"),
        rec(2, "no-pr", checked_items=[checked()], worked=[]),
        rec(3, "no-pr"),
    ]
    state = loop_ledger.summarize_ledger(records, 3)
    check_equal(
        [state["streak_without_pr"], state["abort"], state["last_cycle"]], [2, False, 3], "state"
    )


def test_an_ordinary_no_pr_cycle_still_counts() -> None:
    state = loop_ledger.summarize_ledger([rec(1, "no-pr"), rec(2, "no-pr"), rec(3, "no-pr")], 3)
    check_equal([state["streak_without_pr"], state["abort"]], [3, True], "state")


def test_friction_key_is_read_from_the_judge_marker() -> None:
    check_equal(loop_queue.friction_key(judge_fixtures.TOOL_FAILURE), KEY, "key")
    check_equal(loop_queue.friction_key("no marker here"), "", "no marker")
    check_equal(loop_queue.friction_key(None), "", "no body")


def _state(*records: CycleRecord) -> loop_shipped.ShippedState:
    return loop_shipped.shipped_state(list(records))


def _queue(issues: list[Issue], state: loop_shipped.ShippedState) -> JsonObject:
    return loop_queue.build_queue(issues, {}, CONFIG, state)


def _numbers(queue: JsonObject, status: str) -> list[int]:
    return [cast("int", item["issue"]) for item in cast("list[JsonObject]", queue[status])]


def test_the_shipped_issue_moves_to_the_shipped_status() -> None:
    issues = [
        issue(TOOL_ISSUE, judge_fixtures.TOOL_FAILURE),
        issue(8184, judge_fixtures.SPEND_ANOMALY),
    ]
    queue = _queue(issues, _state(rec(1, shipped_items=[shipped()])))
    check_equal(_numbers(queue, "shipped"), [TOOL_ISSUE], "shipped")
    check_equal(_numbers(queue, "ready"), [8184], "ready")
    counts = cast("JsonObject", queue["counts"])
    check_equal([counts["shipped"], counts["ready"], counts["total"]], [1, 1, 2], "counts")
    item = cast("list[JsonObject]", queue["shipped"])[0]
    check_equal(item["friction_key"], KEY, "key on the item")


def test_an_unrelated_shipped_entry_leaves_the_issue_ready() -> None:
    state = _state(rec(1, shipped_items=[shipped(OTHER_KEY, PR_B, number=8184)]))
    queue = _queue([issue(TOOL_ISSUE, judge_fixtures.TOOL_FAILURE)], state)
    check_equal(_numbers(queue, "ready"), [TOOL_ISSUE], "ready")
    check_equal(queue["shipped"], [], "shipped")


def test_an_untrusted_issue_with_a_shipped_number_stays_untrusted() -> None:
    forged = issue(TOOL_ISSUE, judge_fixtures.TOOL_FAILURE, author_association="NONE")
    queue = _queue([forged], _state(rec(1, shipped_items=[shipped()])))
    check_equal(_numbers(queue, "untrusted"), [TOOL_ISSUE], "untrusted")
    check_equal(queue["shipped"], [], "shipped")


def test_an_unkeyed_finding_matches_its_shipped_entry_by_issue_number() -> None:
    state = _state(rec(1, shipped_items=[shipped(key="", number=5)]))
    queue = _queue(
        [issue(5, "Failed runs: 20\nRetries: 1"), issue(6, "Failed runs: 20\nRetries: 1")], state
    )
    check_equal(_numbers(queue, "shipped"), [5], "shipped")
    check_equal(_numbers(queue, "ready"), [6], "ready")


def test_a_pending_key_matches_a_judge_issue_created_before_the_merge() -> None:
    state = _state(rec(1, shipped_items=[shipped()]))
    older = issue(8300, judge_fixtures.TOOL_FAILURE, "2026-01-15T00:00:00Z")
    queue = _queue([older], state)
    check_equal(_numbers(queue, "shipped"), [8300], "shipped")


def test_a_pending_key_does_not_match_an_issue_created_after_the_merge() -> None:
    state = _state(rec(1, shipped_items=[shipped()]))
    newer = issue(8300, judge_fixtures.TOOL_FAILURE, AFTER_MERGE)
    check_equal(_numbers(_queue([newer], state), "ready"), [8300], "ready")


def test_a_recurring_key_after_a_completed_live_check_is_new_evidence() -> None:
    state = _state(
        rec(1, shipped_items=[shipped()]),
        rec(2, "no-pr", checked_items=[checked(post_count=PRE_COUNT)], worked=[]),
    )
    old = issue(TOOL_ISSUE, judge_fixtures.TOOL_FAILURE, "2026-01-15T00:00:00Z")
    recurring = issue(8300, judge_fixtures.TOOL_FAILURE, AFTER_MERGE)
    queue = _queue([old, recurring], state)
    check_equal(_numbers(queue, "shipped"), [TOOL_ISSUE], "the shipped issue stays shipped")
    check_equal(_numbers(queue, "ready"), [8300], "the recurrence is ready")


def test_a_completed_live_check_does_not_match_an_older_issue_by_key() -> None:
    state = _state(
        rec(1, shipped_items=[shipped()]),
        rec(2, "no-pr", checked_items=[checked()], worked=[]),
    )
    other = issue(8300, judge_fixtures.TOOL_FAILURE, "2026-01-15T00:00:00Z")
    check_equal(_numbers(_queue([other], state), "ready"), [8300], "ready")


def test_an_unreadable_merge_time_never_matches_by_key() -> None:
    entry = {**shipped(), "merged_at": "not a time"}
    other = issue(8300, judge_fixtures.TOOL_FAILURE)
    queue = _queue([other], _state(rec(1, shipped_items=[entry])))
    check_equal(_numbers(queue, "ready"), [8300], "ready")


def test_an_issue_without_a_key_never_matches_an_empty_key_entry() -> None:
    state = _state(rec(1, shipped_items=[shipped(key="", number=5)]))
    check_equal(_queue([issue(6, "no marker")], state)["shipped"], [], "shipped")


def _patch_github(
    monkeypatch: pytest.MonkeyPatch, issues: list[Issue], ledger: list[Comment]
) -> None:
    ledger_issue = issue(LEDGER_NUMBER, "", title=LEDGER_TITLE, state="open")

    def fetch_issues(_owner: str, _repo: str, label: str, _state: str) -> list[Issue]:
        return [ledger_issue] if label == CONFIG["ledger_label"] else issues

    def fetch_comments(_owner: str, _repo: str, number: int) -> list[Comment]:
        return ledger if number == LEDGER_NUMBER else []

    monkeypatch.setattr(github, "resolve_repo_params", lambda: SimpleNamespace(owner="o", repo="r"))
    monkeypatch.setattr(github, "fetch_issues", fetch_issues)
    monkeypatch.setattr(github, "fetch_comments", fetch_comments)


def test_the_queue_command_reads_the_ledger_for_shipped_keys(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    issues = [
        issue(TOOL_ISSUE, judge_fixtures.TOOL_FAILURE),
        issue(8184, judge_fixtures.SPEND_ANOMALY),
    ]
    ledger = [cycle_comment(rec(1, shipped_items=[shipped()]), 1)]
    _patch_github(monkeypatch, issues, ledger)
    check_equal(cli.main(["queue"]), EXIT_OK, "exit code")
    out = printed(capsys)
    check_equal(_numbers(out, "shipped"), [TOOL_ISSUE], "shipped")
    check_equal(_numbers(out, "ready"), [8184], "ready")


def test_a_checked_fix_stays_shipped_in_the_queue_command(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    issues = [issue(TOOL_ISSUE, judge_fixtures.TOOL_FAILURE)]
    ledger = [
        cycle_comment(rec(1, shipped_items=[shipped()]), 1),
        cycle_comment(rec(2, "no-pr", checked_items=[checked(post_count=PRE_COUNT)], worked=[]), 2),
    ]
    _patch_github(monkeypatch, issues, ledger)
    check_equal(cli.main(["queue"]), EXIT_OK, "exit code")
    check_equal(_numbers(printed(capsys), "shipped"), [TOOL_ISSUE], "shipped")


def test_the_queue_command_ignores_a_forged_ledger_record(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    issues = [issue(TOOL_ISSUE, judge_fixtures.TOOL_FAILURE)]
    forged = cycle_comment(rec(1, shipped_items=[shipped()]), 1, association="NONE")
    _patch_github(monkeypatch, issues, [forged])
    check_equal(cli.main(["queue"]), EXIT_OK, "exit code")
    check_equal(_numbers(printed(capsys), "ready"), [TOOL_ISSUE], "ready")


def _ledger(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, JsonObject]:
    code = cli.main(["ledger", *argv])
    return code, printed(capsys)


def test_the_ledger_command_lists_pending_live_checks(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    comments = [
        cycle_comment(rec(1, shipped_items=[shipped(), shipped(OTHER_KEY, PR_B)]), 1),
        cycle_comment(rec(2, "no-pr", checked_items=[checked(OTHER_KEY, PR_B)], worked=[]), 2),
    ]
    FakeGitHub(monkeypatch, comments)
    code, out = _ledger(capsys)
    check_equal(code, EXIT_OK, "exit code")
    check_equal(out["pending_live_checks"], [shipped()], "pending")


def test_an_unshipped_ledger_has_no_pending_live_checks(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    FakeGitHub(monkeypatch, [cycle_comment(rec(1), 1)])
    _, out = _ledger(capsys)
    check_equal(out["pending_live_checks"], [], "pending")


def test_append_accepts_shipped_and_live_checked_lists(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    FakeGitHub(monkeypatch, [])
    record = rec(1, shipped_items=[shipped()], checked_items=[checked()])
    code, out = _ledger(capsys, "--append", str(write_record(tmp_path, record)), "--dry-run")
    check_equal(code, EXIT_OK, "exit code")
    check_flag(out["dry_run"], "dry run", expected=True)


@pytest.mark.parametrize(
    "field",
    ["shipped", "live_checked"],
)
def test_append_rejects_a_malformed_entry(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    field: str,
) -> None:
    FakeGitHub(monkeypatch, [])
    path = tmp_path / "bad.json"
    path.write_text(json.dumps({**rec(1), field: [{"friction_key": KEY}]}), encoding="utf-8")
    code, out = _ledger(capsys, "--append", str(path), "--dry-run")
    check_equal(code, EXIT_LOGIC, "exit code")
    check_equal(out["error"], "the cycle record is invalid", "error")


def test_a_naive_merge_time_never_matches_and_never_raises() -> None:
    entry = {**shipped(), "merged_at": "2026-02-01T00:00:00"}
    aware = issue(8300, judge_fixtures.TOOL_FAILURE, "2026-01-15T00:00:00Z")
    queue = _queue([aware], _state(rec(1, shipped_items=[entry])))
    check_equal(_numbers(queue, "ready"), [8300], "ready")


def test_a_naive_issue_time_never_matches_and_never_raises() -> None:
    naive = issue(8300, judge_fixtures.TOOL_FAILURE, "2026-01-15T00:00:00")
    queue = _queue([naive], _state(rec(1, shipped_items=[shipped()])))
    check_equal(_numbers(queue, "ready"), [8300], "ready")


def test_append_refuses_a_shipped_entry_with_a_naive_merge_time(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    FakeGitHub(monkeypatch, [])
    naive = {**shipped(), "merged_at": "2026-02-01T00:00:00"}
    path = tmp_path / "naive.json"
    path.write_text(json.dumps({**pr_record(1), "shipped": [naive]}), encoding="utf-8")
    code, out = _ledger(capsys, "--append", str(path), "--dry-run")
    check_equal(code, EXIT_LOGIC, "exit code")
    check_equal(out["errors"], ["shipped.0.merged_at needs a timezone offset"], "errors")


def test_append_accepts_a_shipped_entry_with_an_offset(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    FakeGitHub(monkeypatch, [])
    offset = {**shipped(), "merged_at": "2026-02-01T00:00:00+02:00"}
    path = tmp_path / "offset.json"
    path.write_text(json.dumps({**pr_record(1), "shipped": [offset]}), encoding="utf-8")
    code, _ = _ledger(capsys, "--append", str(path), "--dry-run")
    check_equal(code, EXIT_OK, "exit code")
