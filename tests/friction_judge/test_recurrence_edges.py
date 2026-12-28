"""Edge cases of the pattern count: overlaps, unjudged sessions, markers, and closes."""

from __future__ import annotations

import json
from copy import copy
from datetime import timedelta
from typing import TYPE_CHECKING
from unittest.mock import Mock

import pytest

from scripts.friction_judge import __main__ as judge
from scripts.friction_judge import cycle, recurrence, scorers
from scripts.friction_judge.findings import key_marker
from scripts.friction_judge.github_io import GitHubError
from scripts.friction_judge.sources import iso_z
from tests.friction_judge.fake_github import CONFIG, LEDGER_ISSUE
from tests.friction_judge.pattern_judge import (
    ISSUE,
    KEY,
    LATE,
    SAMPLE_TOKENS,
    Scored,
    make_verdict,
    run_cycles,
)
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from tests.friction_judge.fake_github import IssueRecord
    from tests.friction_judge.pattern_judge import Judge

USAGE_EXIT = 2


def test_the_count_before_a_merge_stays_the_same_after_the_issue_closes(
    factory: Judge, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    run_cycles(factory, late=10, passed=20)
    merged = iso_z(factory.now)
    factory.run(Scored("after", LATE), Scored("clean"))
    # A close in the second of the merge still belongs to the time after it.
    factory.gh.close(ISSUE, merged)
    monkeypatch.setattr(judge, "GitHub", lambda *_, **__: factory.gh)
    expect_equal(judge.main(["recurrence", "--key", KEY, "--until", merged]), 0)
    report = json.loads(capsys.readouterr().out)
    expect_equal((report["failed_runs"], report["total_runs"]), (10, 30))


def test_a_session_that_nobody_could_judge_counts_in_neither_number(factory: Judge) -> None:
    factory.run(Scored("a", LATE), Scored("b", LATE), Scored("c", LATE))
    record = factory.run(Scored("d", scorers.INSUFFICIENT), Scored("e", scorers.INSUFFICIENT))
    expect_equal(factory.status(), (3, 3, "below_threshold"))
    expect_equal([row["session_id"] for row in record["scored"]], ["d", "e"])


@pytest.mark.parametrize(
    ("hours", "events", "tokens"),
    [(8, 2, 8 * SAMPLE_TOKENS), (1, 4, 2 * SAMPLE_TOKENS)],
    ids=["overlap", "separate"],
)
def test_the_cost_counts_overlapping_spans_of_one_session_once(
    factory: Judge, hours: int, events: int, tokens: int
) -> None:
    factory.run(Scored("a", LATE))
    run_dir = factory.scan([Scored("a", LATE, hours)])
    cycle.ingest(CONFIG, run_dir, [make_verdict(Scored("a", LATE))])
    [finding] = json.loads((run_dir / "findings.json").read_text(encoding="utf-8"))["findings"]
    counts = finding["counts"]
    expect_equal((counts["waste_events"], counts["session_tokens"]), (events, tokens))
    expect_equal((counts["failed_runs"], finding["cost"]["value"]), (1, events))


def test_a_failing_verdict_without_a_waste_source_is_refused(factory: Judge) -> None:
    run_dir = factory.scan([Scored("a", LATE)])
    verdict = make_verdict(Scored("a", LATE))
    verdict["waste_source"] = "none"
    with pytest.raises(cycle.CycleError, match="must name its waste_source"):
        cycle.ingest(CONFIG, run_dir, [verdict])


def test_a_merge_compares_no_session_with_itself(factory: Judge) -> None:
    factory.run(Scored("a", LATE), Scored("b", LATE))
    merged = factory.now + timedelta(hours=5, minutes=30)
    # ``c`` was at work while the merge landed, so it is evidence for neither side.
    factory.run(Scored("a"), Scored("c", LATE))
    factory.run(Scored("a"), Scored("b"), Scored("c"), Scored("d"))
    before, after = (
        recurrence.report(CONFIG, factory.gh, factory.now, KEY, period)
        for period in (
            recurrence.Period(until=iso_z(merged)),
            recurrence.Period(since=iso_z(merged)),
        )
    )
    expect_equal((before["scored_sessions"], after["scored_sessions"]), (["a", "b"], ["d"]))


def test_a_failed_record_loses_no_session_when_it_runs_again(factory: Judge) -> None:
    run_dir = factory.scan([Scored("a", LATE)])
    cycle.ingest(CONFIG, run_dir, [make_verdict(Scored("a", LATE))])
    factory.file(run_dir)
    with factory.patch.context() as patch:
        patch.setattr(factory.gh, "comment", Mock(side_effect=GitHubError("down")))
        with pytest.raises(cycle.CycleError, match="while recording"):
            cycle.record(CONFIG, factory.gh, run_dir, scan_tokens=1, now=factory.now)
    cycle.record(CONFIG, factory.gh, run_dir, scan_tokens=1, now=factory.now)
    factory.run(Scored("b", LATE))
    expect_equal(factory.status(), (2, 2, "below_threshold"))


def test_a_session_that_ends_at_the_merge_is_only_after_it(factory: Judge) -> None:
    record = factory.run(Scored("a", LATE))
    [row] = record["scored"]
    merged = row["first_seen"] = row["last_seen"]
    periods = [("2026-01-01T00:00:00Z", merged), (merged, iso_z(factory.now))]
    found = [recurrence.read_rows(factory.gh, CONFIG, [record], period) for period in periods]
    expect_equal(found, [[], [row]])


def test_a_retry_never_replaces_the_issue_that_a_timeout_search_found(factory: Judge) -> None:
    run_dir = factory.scan([Scored("a", LATE)])
    cycle.ingest(CONFIG, run_dir, [make_verdict(Scored("a", LATE))])
    plan = factory.file(run_dir)
    body = f"A report that quotes the marker.\n{key_marker(KEY)}\n"
    factory.gh.issues[ISSUE] |= {"body": body, "author": "stranger"}
    plan = factory.file(run_dir)
    expect_equal((factory.gh.issues[ISSUE]["body"], plan["updated"]), (body, {}))
    expect("does not hold this key" in plan["not_updated"][KEY], "the plan gives no reason")


@pytest.mark.parametrize("first", [key_marker("actions:red:x"), "My notes on the late check."])
def test_an_issue_that_quotes_a_pattern_marker_does_not_hold_the_key(
    factory: Judge, first: str
) -> None:
    factory.run(Scored("a", LATE))
    body = f"{first}\n{key_marker(KEY)}\n"
    quote: IssueRecord = {"title": "t", "labels": ["friction"], "body": body, "author": "judge"}
    factory.gh.issues = {7: quote, **factory.gh.issues}
    factory.run(Scored("b", LATE))
    expect_equal(factory.gh.issues[7]["body"], body)
    factory.gh.close(7, iso_z(factory.now))
    factory.run(Scored("c", LATE))
    expect_equal((factory.status()[:2], len(factory.gh.created)), ((3, 3), 1))


def test_the_report_restarts_when_the_issue_closes(
    factory: Judge, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    factory.run(Scored("a", LATE), Scored("b"))
    factory.gh.close(ISSUE, iso_z(factory.now))
    factory.run(Scored("c", LATE))
    monkeypatch.setattr(judge, "GitHub", lambda *_, **__: factory.gh)
    expect_equal(judge.main(["recurrence", "--key", KEY, "--until", iso_z(factory.now)]), 0)
    report = json.loads(capsys.readouterr().out)
    expect_equal((report["failed_sessions"], report["scored_sessions"]), (["c"], ["c"]))


def test_an_issue_that_lost_its_marker_gets_a_successor(factory: Judge) -> None:
    factory.run(Scored("a", LATE))
    factory.run(Scored("b", LATE))
    factory.gh.issues[ISSUE]["body"] = "edited by hand"
    factory.run(Scored("c", LATE))
    expect_equal(factory.status(ISSUE + 1)[:2], (3, 3))


def test_a_close_after_the_scan_holds_back_only_that_pattern(factory: Judge) -> None:
    factory.run(Scored("a", LATE))
    rows = [Scored("b", LATE), Scored("c", scorers.OTHER_PATTERN)]
    run_dir = factory.scan(rows)
    factory.gh.close(ISSUE, iso_z(factory.now + timedelta(minutes=30)))
    cycle.ingest(CONFIG, run_dir, [make_verdict(row) for row in rows])
    plan = factory.file(run_dir)
    expect_equal((list(plan["not_updated"]), len(plan["filed"])), ([KEY], 1))
    expect(KEY not in plan["filed"], "the closed pattern was filed again")


def test_a_closed_issue_with_another_title_is_not_a_ledger(factory: Judge) -> None:
    factory.run(Scored("a", LATE))
    factory.gh.issues[7] = copy(factory.gh.issues[LEDGER_ISSUE])
    factory.gh.issues[7]["title"] = "Notes on the ledger"
    factory.gh.comments[7] = factory.gh.comments[LEDGER_ISSUE]
    factory.gh.comments[LEDGER_ISSUE] = []
    factory.gh.close(7, iso_z(factory.now))
    factory.run(Scored("b", LATE))
    expect_equal(factory.status()[:2], (1, 1))


def test_file_refuses_a_run_directory_from_another_judge(factory: Judge) -> None:
    run_dir = factory.scan([Scored("a", LATE)])
    cycle.ingest(CONFIG, run_dir, [make_verdict(Scored("a", LATE))])
    (run_dir / recurrence.FILE_NAME).write_text('{"schema_version": 0}', encoding="utf-8")
    with pytest.raises(cycle.CycleError, match="run scan again") as caught:
        factory.file(run_dir)
    expect_equal(caught.value.code, USAGE_EXIT)
