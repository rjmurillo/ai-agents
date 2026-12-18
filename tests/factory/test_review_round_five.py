"""Round five: unrecorded merges and ownership of an appended record."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import TYPE_CHECKING, cast

import pytest

from scripts.factory import improvement_loop as cli
from scripts.factory import loop_github as github
from scripts.factory import loop_ledger, loop_reconcile
from scripts.factory.loop_core import EXIT_CONFIG, EXIT_LOGIC, EXIT_OK, Json, JsonObject
from tests.factory.factory_helpers import (
    FakeGitHub,
    check_equal,
    check_flag,
    claim_comment,
    cycle_comment,
    pr_record,
    printed,
    record,
    write_record,
)

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.factory.loop_core import CycleRecord

NOW = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)
WINDOW = 2 * 240
PR_ONE = "https://github.com/o/r/pull/101"
PR_TWO = "https://github.com/o/r/pull/102"
MARKER = '<!-- factory-loop:ship {"issue": 7, "friction_key": "k:1", "pre_count": 12} -->'
MERGED = "2026-05-30T10:00:00Z"


def _pr(url: str, body: str | None = MARKER, **extra: Json) -> JsonObject:
    item: JsonObject = {
        "html_url": url,
        "body": body,
        "author_association": "OWNER",
        "pull_request": {"merged_at": MERGED},
    }
    item.update(extra)
    return item


def _obj(value: Json) -> JsonObject:
    return cast("JsonObject", value)


# The marker parser.


def test_a_valid_marker_is_read() -> None:
    check_equal(
        loop_reconcile.parse_ship_marker(f"intro\n{MARKER}\noutro"),
        {"issue": 7, "friction_key": "k:1", "pre_count": 12},
        "marker",
    )


def test_a_marker_may_have_an_empty_friction_key() -> None:
    body = '<!-- factory-loop:ship {"issue": 7, "friction_key": "", "pre_count": 0} -->'
    check_equal(_obj(loop_reconcile.parse_ship_marker(body))["friction_key"], "", "key")


@pytest.mark.parametrize(
    "body",
    [
        None,
        "",
        "no marker here",
        "<!-- factory-loop:ship not json -->",
        '<!-- factory-loop:ship {"issue": 7, "friction_key": "k"} -->',
        '<!-- factory-loop:ship {"issue": "7", "friction_key": "k", "pre_count": 1} -->',
        '<!-- factory-loop:ship {"issue": 7, "friction_key": "k", "pre_count": -1} -->',
        '<!-- factory-loop:ship {"issue": 7, "friction_key": "k", "pre_count": 1, "x": 1} -->',
        '<!-- factory-loop:ship {"issue": NaN, "friction_key": "k", "pre_count": 1} -->',
    ],
)
def test_a_bad_marker_reads_as_none(body: str | None) -> None:
    check_equal(loop_reconcile.parse_ship_marker(body), None, "marker")


def test_the_first_marker_wins() -> None:
    body = (
        f'{MARKER}\n<!-- factory-loop:ship {{"issue": 9, "friction_key": "", "pre_count": 1}} -->'
    )
    check_equal(_obj(loop_reconcile.parse_ship_marker(body))["issue"], 7, "issue")


# The reconciliation list.


def test_an_unrecorded_trusted_merge_becomes_a_shipped_shaped_entry() -> None:
    ready, unmarked = loop_reconcile.unrecorded_merges([_pr(PR_ONE)], [])
    check_equal(
        ready,
        [
            {
                "pr": PR_ONE,
                "issue": 7,
                "friction_key": "k:1",
                "pre_count": 12,
                "merged_at": MERGED,
            }
        ],
        "ready",
    )
    check_equal(unmarked, [], "unmarked")


def test_a_merge_that_a_record_lists_is_not_unrecorded() -> None:
    rec = pr_record(1)
    rec["shipped"][0]["pr"] = PR_ONE
    ready, _ = loop_reconcile.unrecorded_merges([_pr(PR_ONE), _pr(PR_TWO)], [rec])
    check_equal([entry["pr"] for entry in ready], [PR_TWO], "prs")


def test_an_untrusted_author_is_ignored() -> None:
    item = _pr(PR_ONE, author_association="NONE")
    check_equal(loop_reconcile.unrecorded_merges([item], []), ([], []), "result")


def test_a_pr_without_a_valid_marker_is_listed_as_unmarked() -> None:
    ready, unmarked = loop_reconcile.unrecorded_merges([_pr(PR_ONE, body="plain")], [])
    check_equal([ready, unmarked], [[], [PR_ONE]], "result")


def test_a_pr_with_no_merge_time_is_listed_as_unmarked() -> None:
    item: JsonObject = {"html_url": PR_ONE, "body": MARKER, "author_association": "OWNER"}
    ready, unmarked = loop_reconcile.unrecorded_merges([item], [])
    check_equal([ready, unmarked], [[], [PR_ONE]], "result")


def test_the_closed_time_stands_in_for_a_missing_merge_time() -> None:
    item = _pr(PR_ONE, closed_at=MERGED)
    item["pull_request"] = {}
    ready, _ = loop_reconcile.unrecorded_merges([item], [])
    check_equal(_obj(ready[0])["merged_at"], MERGED, "merged_at")


def test_the_search_reads_the_last_thirty_days_with_the_label(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: dict[str, Json] = {}

    def fake(
        _owner: str,
        _repo: str,
        since: date,
        *,
        label: str | None = None,
        base: str | None = None,
    ) -> github.SearchResult:
        seen.update({"since": since.isoformat(), "label": label, "base": base})
        return github.SearchResult([], 0, incomplete=False)

    monkeypatch.setattr(github, "fetch_merged_prs", fake)
    loop_reconcile.reconcile_state("o", "r", "factory-loop", [], NOW)
    check_equal(seen, {"since": "2026-05-02", "label": "factory-loop", "base": "main"}, "search")


@pytest.mark.parametrize(("base", "present"), [("main", True), (None, False)])
def test_the_merged_pr_search_filters_by_base(
    monkeypatch: pytest.MonkeyPatch, base: str | None, *, present: bool
) -> None:
    queries: list[str] = []

    def fake(query: str, _page: int) -> JsonObject:
        queries.append(query)
        return {"items": [], "total_count": 0}

    monkeypatch.setattr(github, "_search_page", fake)
    github.fetch_merged_prs("o", "r", date(2026, 5, 1), base=base)
    check_flag("base:main" in queries[0], "base in query", expected=present)


@pytest.mark.parametrize(("label", "present"), [("factory-loop", True), (None, False)])
def test_the_merged_pr_search_filters_by_label(
    monkeypatch: pytest.MonkeyPatch, label: str | None, *, present: bool
) -> None:
    queries: list[str] = []

    def fake(query: str, _page: int) -> JsonObject:
        queries.append(query)
        return {"items": [], "total_count": 0}

    monkeypatch.setattr(github, "_search_page", fake)
    github.fetch_merged_prs("o", "r", date(2026, 5, 1), label=label)
    check_flag('label:"factory-loop"' in queries[0], "label in query", expected=present)


def test_the_ledger_output_lists_unrecorded_merges(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fake = FakeGitHub(monkeypatch, [])
    fake.merged_prs = [_pr(PR_ONE), _pr(PR_TWO, body="plain")]
    check_equal(cli.main(["ledger"]), EXIT_OK, "exit code")
    out = printed(capsys)
    check_equal(_obj(cast("list[Json]", out["unrecorded_merges"])[0])["pr"], PR_ONE, "pr")
    check_equal(out["unmarked_merges"], [PR_TWO], "unmarked")


# Ownership of an appended record.


@pytest.fixture(autouse=True)
def _clock(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(loop_ledger, "utc_now", lambda: NOW)


def _iso(minutes_ago: int) -> str:
    return (NOW - timedelta(minutes=minutes_ago)).isoformat()


def _append(tmp_path: Path, *extra: str, rec: Json | None = None) -> int:
    path = write_record(tmp_path, cast("CycleRecord", rec or record(1, "no-pr")))
    return cli.main(["ledger", "--append", str(path), *extra])


def test_a_later_losing_claim_does_not_stop_the_owner_s_append(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    fake = FakeGitHub(monkeypatch, [claim_comment(_iso(30), 1), claim_comment(_iso(5), 2)])
    check_equal(_append(tmp_path, "--claim-at", _iso(30)), EXIT_OK, "exit code")
    check_equal(len(fake.posted), 1, "posted")


def test_an_active_claim_ahead_of_the_run_s_own_stops_the_append(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    fake = FakeGitHub(monkeypatch, [claim_comment(_iso(60), 1), claim_comment(_iso(30), 2)])
    check_equal(_append(tmp_path, "--claim-at", _iso(30)), EXIT_LOGIC, "exit code")
    check_equal(fake.posted, [], "posted")
    check_flag("owns the cycle" in capsys.readouterr().out, "message", expected=True)


def test_an_expired_own_claim_behind_an_active_one_stops_the_append(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    fake = FakeGitHub(monkeypatch, [claim_comment(_iso(WINDOW + 5), 1), claim_comment(_iso(5), 2)])
    check_equal(_append(tmp_path, "--claim-at", _iso(WINDOW + 5)), EXIT_LOGIC, "exit code")
    check_equal(fake.posted, [], "posted")
    check_flag("owns the cycle" in capsys.readouterr().out, "message", expected=True)


def test_the_run_s_own_claim_does_not_stop_the_append(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    fake = FakeGitHub(monkeypatch, [claim_comment(_iso(30), 1)])
    check_equal(_append(tmp_path, "--claim-at", _iso(30)), EXIT_OK, "exit code")
    check_equal(len(fake.posted), 1, "posted")


def test_a_newer_claim_that_has_expired_does_not_stop_the_append(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    window = WINDOW
    FakeGitHub(
        monkeypatch, [claim_comment(_iso(window + 100), 1), claim_comment(_iso(window + 5), 2)]
    )
    check_equal(_append(tmp_path, "--claim-at", _iso(window + 100)), EXIT_OK, "exit code")


def test_without_a_claim_time_a_newer_claim_is_not_checked(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    FakeGitHub(monkeypatch, [claim_comment(_iso(5), 2)])
    check_equal(_append(tmp_path), EXIT_OK, "exit code")


def test_a_record_for_the_same_cycle_that_appears_before_the_post_stops_the_append(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    fake = FakeGitHub(monkeypatch, [])
    reads = iter([[], [cycle_comment(record(1, "no-pr"), 9)]])
    monkeypatch.setattr(github, "fetch_comments", lambda *_args: next(reads))
    check_equal(_append(tmp_path), EXIT_LOGIC, "exit code")
    check_equal(fake.posted, [], "posted")
    check_flag("cycle 1 already exists" in capsys.readouterr().out, "message", expected=True)


def test_a_bad_claim_time_is_a_usage_error(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    FakeGitHub(monkeypatch, [])
    check_equal(_append(tmp_path, "--claim-at", "yesterday"), EXIT_CONFIG, "bad text")
    check_equal(_append(tmp_path, "--claim-at", "2026-06-01T10:00:00"), EXIT_CONFIG, "naive")


def test_a_claim_time_without_append_is_a_usage_error(monkeypatch: pytest.MonkeyPatch) -> None:
    FakeGitHub(monkeypatch, [])
    check_equal(cli.main(["ledger", "--claim-at", _iso(5)]), EXIT_CONFIG, "exit code")


def test_the_dry_run_does_not_read_the_ledger_again(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    FakeGitHub(monkeypatch, [claim_comment(_iso(5), 2)])
    check_equal(_append(tmp_path, "--claim-at", _iso(30), "--dry-run"), EXIT_OK, "exit code")
