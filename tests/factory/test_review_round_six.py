from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, cast

import pytest

from scripts.factory import improvement_loop as cli
from scripts.factory import loop_ledger
from scripts.factory.loop_core import EXIT_CONFIG, EXIT_OK, JsonObject
from tests.factory.factory_helpers import (
    FakeGitHub,
    check_equal,
    check_flag,
    claim_comment,
    cycle_comment,
    printed,
    record,
    write_record,
)

if TYPE_CHECKING:
    from pathlib import Path


NOW = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)
WINDOW = 2 * 240
MARKER = '<!-- factory-loop:ship {"issue": 7, "friction_key": "k:1", "pre_count": 12} -->'
PR_URL = "https://github.com/o/r/pull/101"
EARLY_YEAR = "0001-01-01T00:00:00+01:00"
LATE_YEAR = "9999-12-31T23:59:59-01:00"


@pytest.fixture(autouse=True)
def _clock(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(loop_ledger, "utc_now", lambda: NOW)


def _merged_pr() -> JsonObject:
    return {
        "html_url": PR_URL,
        "body": MARKER,
        "author_association": "OWNER",
        "pull_request": {"merged_at": "2026-05-31T10:00:00Z"},
    }


def _streak_at_the_limit(monkeypatch: pytest.MonkeyPatch, *, merged: bool) -> None:
    """Build a ``no-pr`` record plus an orphaned claim: 2 cycles, the abort limit."""
    stale = (NOW - timedelta(minutes=WINDOW + 60)).isoformat()
    fake = FakeGitHub(monkeypatch, [cycle_comment(record(1, "no-pr"), 1), claim_comment(stale, 2)])
    fake.merged_prs = [_merged_pr()] if merged else []


# Item 1: an unrecorded merge defers the abort.


def test_an_unrecorded_merge_defers_the_abort(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _streak_at_the_limit(monkeypatch, merged=True)
    check_equal(cli.main(["ledger"]), EXIT_OK, "exit code")
    out = printed(capsys)
    check_equal(
        [
            out["abort"],
            out.get("abort_deferred"),
            len(cast("list[object]", out["unrecorded_merges"])),
        ],
        [False, "unrecorded_merges", 1],
        "abort, reason, merges",
    )


def test_without_an_unrecorded_merge_the_abort_stands(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _streak_at_the_limit(monkeypatch, merged=False)
    check_equal(cli.main(["ledger"]), EXIT_OK, "exit code")
    out = printed(capsys)
    check_equal([out["abort"], "abort_deferred" in out], [True, False], "abort, no reason")


# Item 4: a time that cannot convert to UTC is unreadable, not a crash.


@pytest.mark.parametrize("text", [EARLY_YEAR, LATE_YEAR])
def test_a_claim_comment_with_an_unconvertible_time_is_skipped(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], text: str
) -> None:
    FakeGitHub(monkeypatch, [claim_comment(text, 1)])
    check_equal(cli.main(["ledger"]), EXIT_OK, "exit code")
    out = printed(capsys)
    check_equal([out["claimed_at"], out["claim_active"]], [None, False], "claim")


@pytest.mark.parametrize("text", [EARLY_YEAR, LATE_YEAR])
def test_a_claim_time_flag_outside_the_utc_range_is_a_usage_error(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, text: str
) -> None:
    FakeGitHub(monkeypatch, [])
    path = write_record(tmp_path, record(1, "no-pr"))
    code = cli.main(["ledger", "--append", str(path), "--claim-at", text])
    check_equal(code, EXIT_CONFIG, "exit code")


# A race that posts two records for one cycle number.


def test_two_records_for_one_cycle_count_once_and_the_later_id_stays_visible(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    FakeGitHub(
        monkeypatch,
        [cycle_comment(record(3, "no-pr"), 11), cycle_comment(record(3, "no-pr"), 12)],
    )
    check_equal(cli.main(["ledger"]), EXIT_OK, "exit code")
    out = printed(capsys)
    check_equal(
        [out["cycles"], out["streak_without_pr"], out["abort"], out["unreadable_comments"]],
        [1, 1, False, [12]],
        "cycles, streak, abort, unreadable",
    )


def test_the_first_record_of_a_cycle_wins_even_when_the_outcomes_differ(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    FakeGitHub(
        monkeypatch,
        [cycle_comment(record(3, "no-pr"), 11), cycle_comment(record(3, "aborted"), 12)],
    )
    check_equal(cli.main(["ledger"]), EXIT_OK, "exit code")
    out = printed(capsys)
    check_equal([out["streak_without_pr"], out["abort"]], [1, False], "first record only")


def test_a_late_duplicate_does_not_cancel_the_next_cycle_s_claim(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fresh = (NOW - timedelta(minutes=5)).isoformat()
    FakeGitHub(
        monkeypatch,
        [
            cycle_comment(record(3, "no-pr"), 11),
            claim_comment(fresh, 12),
            cycle_comment(record(3, "no-pr"), 13),
        ],
    )
    check_equal(cli.main(["ledger"]), EXIT_OK, "exit code")
    check_flag(printed(capsys)["claim_active"], "claim_active", expected=True)


def test_a_new_record_still_closes_the_claims_before_it(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fresh = (NOW - timedelta(minutes=5)).isoformat()
    FakeGitHub(
        monkeypatch,
        [
            cycle_comment(record(3, "no-pr"), 11),
            claim_comment(fresh, 12),
            cycle_comment(record(4, "no-pr"), 13),
        ],
    )
    check_equal(cli.main(["ledger"]), EXIT_OK, "exit code")
    check_flag(printed(capsys)["claim_active"], "claim_active", expected=False)
