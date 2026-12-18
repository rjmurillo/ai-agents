"""The resumed record: an operator ends an abort, and the loop can abort again."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, cast

import pytest

from scripts.factory import improvement_loop as cli
from scripts.factory import loop_ledger, loop_streak
from scripts.factory.loop_config import load_blueprint
from scripts.factory.loop_core import (
    DEFAULT_BLUEPRINT,
    EXIT_LOGIC,
    EXIT_OK,
    CycleRecord,
    JsonObject,
)
from tests.factory.factory_helpers import (
    FakeGitHub,
    check_contains,
    check_equal,
    check_flag,
    claim_comment,
    cycle_comment,
    ledger_comments,
    printed,
    record,
    records,
    write_record,
)

if TYPE_CHECKING:
    from pathlib import Path

NOW = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)
ABORT_AFTER = 2
TYPES = load_blueprint(DEFAULT_BLUEPRINT)["types"]


@pytest.fixture(autouse=True)
def _fixed_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(loop_ledger, "utc_now", lambda: NOW)


def resumed(cycle: int) -> CycleRecord:
    rec = record(cycle, "resumed")
    rec["worked"] = []
    return rec


def _validate(rec: CycleRecord) -> list[str]:
    return loop_ledger.validate_cycle_record(cast("JsonObject", dict(rec)), TYPES)


def test_resumed_after_an_abort_streak_clears_the_abort() -> None:
    summary = loop_streak.summarize_ledger([*records("no-pr", "no-pr"), resumed(3)], ABORT_AFTER)
    check_equal(summary, {"last_cycle": 3, "streak_without_pr": 0, "abort": False}, "summary")


def test_resumed_after_an_aborted_record_clears_the_abort() -> None:
    history = [*records("no-pr", "no-pr", "aborted"), resumed(4)]
    summary = loop_streak.summarize_ledger(history, ABORT_AFTER)
    check_flag(summary["abort"], "abort", expected=False)


def test_two_no_pr_cycles_after_a_resume_abort_again() -> None:
    history = [*records("no-pr", "no-pr"), resumed(3), record(4, "no-pr"), record(5, "no-pr")]
    summary = loop_streak.summarize_ledger(history, ABORT_AFTER)
    check_equal(summary, {"last_cycle": 5, "streak_without_pr": 2, "abort": True}, "summary")


def test_one_no_pr_cycle_after_a_resume_does_not_abort() -> None:
    history = [*records("no-pr", "no-pr"), resumed(3), record(4, "no-pr")]
    summary = loop_streak.summarize_ledger(history, ABORT_AFTER)
    check_equal([summary["streak_without_pr"], summary["abort"]], [1, False], "state")


def test_a_valid_resumed_record_passes() -> None:
    check_equal(_validate(resumed(3)), [], "violations")


@pytest.mark.parametrize("field", ["worked", "prs", "shipped", "live_checked", "blocked"])
def test_a_resumed_record_with_a_non_empty_list_is_invalid(field: str) -> None:
    rec = cast("JsonObject", dict(resumed(3)))
    rec[field] = [1]
    check_flag(bool(loop_ledger.validate_cycle_record(rec, TYPES)), field, expected=True)


def _append(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, *outcomes: str
) -> tuple[int, FakeGitHub]:
    fake = FakeGitHub(monkeypatch, ledger_comments(*outcomes))
    path = write_record(tmp_path, resumed(len(outcomes) + 1))
    return cli.main(["ledger", "--append", str(path)]), fake


def test_append_posts_a_resumed_record_when_the_ledger_aborts(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, fake = _append(monkeypatch, tmp_path, "no-pr", "no-pr")
    check_equal(code, EXIT_OK, "exit code")
    check_equal(len(fake.posted), 1, "posted count")
    out = printed(capsys)
    check_equal(
        out["ledger"], {"last_cycle": 3, "streak_without_pr": 0, "abort": False}, "ledger state"
    )


@pytest.mark.parametrize("outcomes", [(), ("pr",), ("no-pr",), ("pr", "no-pr")])
def test_append_refuses_a_resumed_record_when_the_ledger_does_not_abort(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    outcomes: tuple[str, ...],
) -> None:
    code, fake = _append(monkeypatch, tmp_path, *outcomes)
    check_equal(code, EXIT_LOGIC, "exit code")
    check_equal(fake.posted, [], "posted")
    check_contains(str(printed(capsys)["error"]), "abort true")


def test_a_forged_resumed_record_does_not_clear_the_abort(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    comments = [
        *ledger_comments("no-pr", "no-pr"),
        cycle_comment(resumed(3), 3, association="NONE"),
    ]
    FakeGitHub(monkeypatch, comments)
    code = cli.main(["ledger"])
    out = printed(capsys)
    check_equal(code, EXIT_OK, "exit code")
    check_equal([out["last_cycle"], out["abort"]], [2, True], "state")
    check_equal(out["untrusted_comments"], [3], "untrusted_comments")


def _streak_with_orphan(monkeypatch: pytest.MonkeyPatch, *, merged: bool) -> FakeGitHub:
    """Build a no-pr record plus an orphaned claim: the abort limit, as review round six does.

    Returns:
        The fake, with one merged loop PR when ``merged`` is true.
    """
    stale = (NOW - timedelta(minutes=2 * 240 + 60)).isoformat()
    fake = FakeGitHub(monkeypatch, [cycle_comment(record(1, "no-pr"), 1), claim_comment(stale, 2)])
    merged_pr: JsonObject = {
        "html_url": "https://github.com/o/r/pull/101",
        "body": '<!-- factory-loop:ship {"issue": 7, "friction_key": "k:1", "pre_count": 12} -->',
        "author_association": "OWNER",
        "pull_request": {"merged_at": "2026-05-31T10:00:00Z"},
    }
    fake.merged_prs = [merged_pr] if merged else []
    return fake


@pytest.mark.parametrize("dry_run", [False, True])
def test_append_refuses_a_resume_while_an_unrecorded_merge_defers_the_abort(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    *,
    dry_run: bool,
) -> None:
    fake = _streak_with_orphan(monkeypatch, merged=True)
    argv = ["ledger", "--append", str(write_record(tmp_path, resumed(2)))]
    code = cli.main([*argv, "--dry-run"] if dry_run else argv)
    check_equal(code, EXIT_LOGIC, "exit code")
    check_equal(fake.posted, [], "posted")
    check_contains(str(printed(capsys)["error"]), "unrecorded merge")


def test_append_posts_a_resume_at_the_same_limit_with_no_unrecorded_merge(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    fake = _streak_with_orphan(monkeypatch, merged=False)
    path = write_record(tmp_path, resumed(2))
    check_equal(cli.main(["ledger", "--append", str(path)]), EXIT_OK, "exit code")
    check_equal(len(fake.posted), 1, "posted count")


@pytest.mark.parametrize("field", ["worked", "prs", "shipped", "live_checked", "blocked"])
def test_a_trusted_resumed_record_with_a_non_empty_list_is_unreadable(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], field: str
) -> None:
    bad = resumed(3)
    cast("JsonObject", bad)[field] = [1]
    FakeGitHub(monkeypatch, [*ledger_comments("no-pr", "no-pr"), cycle_comment(bad, 3)])
    check_equal(cli.main(["ledger"]), EXIT_OK, "exit code")
    out = printed(capsys)
    check_equal([out["last_cycle"], out["abort"]], [2, True], "state")
    check_equal(out["unreadable_comments"], [3], "unreadable_comments")


def test_append_refuses_a_resume_while_a_claim_is_active(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    live = (NOW - timedelta(minutes=5)).isoformat()
    comments = [*ledger_comments("no-pr", "no-pr"), claim_comment(live, 3)]
    fake = FakeGitHub(monkeypatch, comments)
    path = write_record(tmp_path, resumed(3))
    check_equal(cli.main(["ledger", "--append", str(path)]), EXIT_LOGIC, "exit code")
    check_equal(fake.posted, [], "posted")
    check_contains(str(printed(capsys)["error"]), "active claim")
