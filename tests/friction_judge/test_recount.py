"""An open issue shows the count of the whole count window."""

from __future__ import annotations

import os
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

import pytest

from scripts.friction_judge import recurrence
from scripts.friction_judge.sources import iso_z
from tests.friction_judge.fake_github import CONFIG
from tests.friction_judge.recount_host import (
    CYCLE_START,
    DAY,
    KEY,
    NOW,
    OPEN_ISSUE,
    RED,
    WORKFLOW,
    Host,
)
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture
def host(tmp_path: Path) -> Host:
    return Host(tmp_path)


def test_failures_of_many_cycles_add_up_on_the_open_issue(host: Host) -> None:
    host.sessions("old", DAY, "xxxxxxxx..")
    host.sessions("new", datetime.fromisoformat(CYCLE_START), "xxxxx")
    [finding] = host.found()
    host.open_issue(finding)
    expect_equal(host.status(), (5, 5, "ready"))
    host.sessions("quiet", DAY + timedelta(days=1), "." * 15)
    host.open_issue(host.found()[0])
    plan = host.file(host.found())
    expect_equal(host.status(), (13, 30, "ready"))
    expect_equal((plan["updated"], plan["duplicates"]), ({KEY: OPEN_ISSUE}, {KEY: OPEN_ISSUE}))
    expect_equal(plan["filed"], {})


def test_a_stale_high_count_goes_down_to_the_true_count(host: Host) -> None:
    host.sessions("copied", DAY, "x" * 29)
    [inflated] = host.found("2026-12-07T00:00:00Z")
    for path in host.folder.iterdir():
        path.write_text("", encoding="utf-8")
    host.sessions("real", DAY, "xx" + "." * 10)
    host.open_issue(inflated)
    expect_equal(host.status(), (29, 29, "ready"))
    host.file([])
    expect_equal(host.status(), (2, 12, "below_threshold"))


def test_an_issue_with_no_failure_left_shows_zero_and_can_count_again(host: Host) -> None:
    host.sessions("new", datetime.fromisoformat(CYCLE_START), "xxxxx")
    host.open_issue(host.found()[0])
    for path in host.folder.iterdir():
        path.write_text("", encoding="utf-8")
    host.sessions("clean", DAY, "....")
    for _ in range(2):
        host.file([])
        expect_equal(host.status(), (0, 4, "below_threshold"))
    host.sessions("back", DAY + timedelta(days=2), "x")
    host.file([])
    expect_equal(host.status(), (1, 5, "below_threshold"))


def test_a_failure_that_names_a_home_directory_can_go_to_zero(host: Host) -> None:
    error = "cannot read /home/someone/src/x.py"
    for index in range(5):
        moment = datetime.fromisoformat(CYCLE_START) + timedelta(hours=index)
        host.session(f"new{index}", moment, failed=True, error=error)
    [finding] = host.found()
    expect("someone" not in host.open_issue(finding), "the body holds a user name")
    for path in host.folder.iterdir():
        path.write_text("", encoding="utf-8")
    host.sessions("clean", DAY, "....")
    plan = host.file([])
    expect_equal(plan["updated"], {finding.key: OPEN_ISSUE})
    expect_equal(host.status(), (0, 4, "below_threshold"))


def test_a_new_issue_starts_with_the_count_of_the_window(host: Host) -> None:
    host.sessions("old", DAY, "xxxx....")
    host.sessions("new", datetime.fromisoformat(CYCLE_START), "xxxxx")
    plan = host.file(host.found())
    number = plan["filed"][KEY]
    expect(number is not None, "the finding was not filed")
    expect_equal(host.status(int(number or 0))[:2], (9, 13))
    body = host.gh.issues[int(number or 0)]["body"]
    expect("Count window: 2026-12-06T00:00:00Z to 2026-12-20T00:00:00Z" in body, body)


def test_a_closed_issue_restarts_the_count(host: Host) -> None:
    start = datetime.fromisoformat(CYCLE_START)
    host.sessions("new", start, "xxxxxxx")
    closed = iso_z(start + timedelta(hours=1, minutes=30))
    plan = host.file(host.found(), {KEY: closed})
    expect_equal(host.status(int(plan["filed"][KEY] or 0))[:2], (5, 5))


def test_failures_from_before_the_close_file_no_new_issue(host: Host) -> None:
    start = datetime.fromisoformat(CYCLE_START)
    host.sessions("new", start, "xxxxxxx")
    closed = iso_z(start + timedelta(hours=4, minutes=30))
    plan = host.file(host.found(), {KEY: closed})
    expect_equal(plan["filed"], {})
    expect_equal(plan["not_updated"], {KEY: "2 failed runs since its issue closed"})


@pytest.mark.parametrize("source", ["present", "missing"])
def test_nothing_after_the_close_files_no_new_issue(host: Host, source: str) -> None:
    start = datetime.fromisoformat(CYCLE_START)
    host.sessions("new", start, "xxxxx")
    closed = iso_z(start + timedelta(hours=4, minutes=30))
    plan = host.file(host.found(), {KEY: closed}, with_transcripts=source == "present")
    expect_equal(plan["filed"], {})
    expect("no count since its issue closed" in plan["not_updated"][KEY], "no reason")


def test_a_red_workflow_with_no_run_after_the_close_files_no_new_issue(host: Host) -> None:
    start = datetime.fromisoformat(CYCLE_START)
    host.gh.add_runs(start, "xxxxx")
    plan = host.file(host.found(), {RED: iso_z(start + timedelta(hours=4, minutes=30))})
    expect_equal(plan["filed"], {})


def test_the_scan_stores_the_close_time_of_a_tool_failure_issue(host: Host) -> None:
    host.sessions("new", datetime.fromisoformat(CYCLE_START), "xxxxx")
    host.open_issue(host.found()[0])
    host.gh.close(OPEN_ISSUE, "2026-12-19T13:00:00Z")
    state = recurrence.read_state(host.gh, CONFIG, (None, []), datetime.fromisoformat(NOW))
    expect_equal(state["restarts"], {KEY: "2026-12-19T13:00:00Z"})


def test_a_strangers_issue_is_a_duplicate_and_keeps_its_body(host: Host) -> None:
    host.sessions("new", datetime.fromisoformat(CYCLE_START), "xxxxx")
    [finding] = host.found()
    host.sessions("more", DAY, "xxx")
    body = host.open_issue(finding, author="stranger")
    plan = host.file([finding])
    expect_equal(host.gh.issues[OPEN_ISSUE]["body"], body)
    expect_equal((plan["duplicates"], plan["updated"]), ({KEY: OPEN_ISSUE}, {}))


@pytest.mark.parametrize("mode", ["dry run", "real run"])
def test_an_unavailable_source_leaves_the_count_and_says_why(host: Host, mode: str) -> None:
    host.sessions("new", datetime.fromisoformat(CYCLE_START), "xxxxx")
    body = host.open_issue(host.found()[0])
    plan = host.file([], dry_run=mode == "dry run", with_transcripts=False)
    expect_equal(host.gh.issues[OPEN_ISSUE]["body"], body)
    expect("unavailable" in plan["not_updated"][KEY], str(plan["not_updated"]))


def test_a_new_finding_keeps_its_own_count_when_the_source_goes_away(host: Host) -> None:
    host.sessions("new", datetime.fromisoformat(CYCLE_START), "xxxxx")
    plan = host.file(host.found(), with_transcripts=False)
    expect_equal(host.status(int(plan["filed"][KEY] or 0))[:2], (5, 5))


def test_a_dry_run_names_the_update_and_writes_nothing(host: Host) -> None:
    host.sessions("new", datetime.fromisoformat(CYCLE_START), "xxxxx")
    body = host.open_issue(host.found()[0])
    host.sessions("more", DAY, "xxx")
    plan = host.file([], dry_run=True)
    expect_equal(plan["updated"], {KEY: OPEN_ISSUE})
    expect_equal((host.gh.issues[OPEN_ISSUE]["body"], host.gh.edited), (body, []))


def test_a_body_that_does_not_name_the_failure_is_left_alone(host: Host) -> None:
    host.sessions("new", datetime.fromisoformat(CYCLE_START), "xxxxx")
    [finding] = host.found()
    body = host.open_issue(finding).replace("The normalized failure", "Something")
    host.gh.issues[OPEN_ISSUE]["body"] = body
    for path in host.folder.iterdir():
        path.write_text("", encoding="utf-8")
    host.sessions("clean", DAY, "....")
    plan = host.file([])
    expect_equal(host.gh.issues[OPEN_ISSUE]["body"], body)
    expect("does not name" in plan["not_updated"][KEY], str(plan["not_updated"]))


def test_no_session_in_the_window_is_no_evidence_of_zero(host: Host) -> None:
    host.sessions("new", datetime.fromisoformat(CYCLE_START), "xxxxx")
    body = host.open_issue(host.found()[0])
    for path in host.folder.iterdir():
        path.write_text("", encoding="utf-8")
    plan = host.file([])
    expect_equal(host.gh.issues[OPEN_ISSUE]["body"], body)
    expect("no session" in plan["not_updated"][KEY], str(plan["not_updated"]))


def test_a_red_workflow_adds_up_past_one_window(host: Host) -> None:
    host.gh.add_runs(DAY, "xxx......." * 8)
    host.gh.add_runs(datetime.fromisoformat(CYCLE_START), "xxx......")
    [finding] = host.found()
    host.open_issue(finding)
    expect_equal(host.status(), (3, 9, "below_threshold"))
    host.file([finding])
    expect_equal(host.status(), (27, 89, "ready"))


def test_a_workflow_that_turned_green_shows_zero(host: Host) -> None:
    host.gh.add_runs(datetime.fromisoformat(CYCLE_START), "xxx")
    host.open_issue(host.found()[0])
    host.gh.runs.clear()
    host.gh.add_runs(DAY, "......")
    host.file([])
    expect_equal(host.status(), (0, 6, "below_threshold"))


@pytest.mark.parametrize(
    ("marks", "minutes", "reason"),
    [("xxx", 26 * 60, "open over one day"), ("", 10, "no completed run")],
)
def test_an_incomplete_run_history_leaves_the_count(
    host: Host, marks: str, minutes: int, reason: str
) -> None:
    host.gh.add_runs(datetime.fromisoformat(CYCLE_START), "xxx")
    body = host.open_issue(host.found()[0])
    host.gh.runs.clear()
    host.gh.add_runs(DAY, marks, minutes)
    plan = host.file([])
    expect_equal(host.gh.issues[OPEN_ISSUE]["body"], body)
    expect(reason in plan["not_updated"][RED], str(plan["not_updated"]))


def test_a_red_workflow_body_must_name_the_workflow_of_its_key(host: Host) -> None:
    host.gh.add_runs(datetime.fromisoformat(CYCLE_START), "xxx")
    body = host.open_issue(host.found()[0]).replace(WORKFLOW, ".github/workflows/other.yml")
    host.gh.issues[OPEN_ISSUE]["body"] = body
    plan = host.file([])
    expect_equal(host.gh.issues[OPEN_ISSUE]["body"], body)
    expect("does not name" in plan["not_updated"][RED], str(plan["not_updated"]))


@pytest.mark.skipif(not hasattr(os, "geteuid") or os.geteuid() == 0, reason="root reads all")
def test_an_unreadable_project_leaves_the_count_and_says_why(host: Host) -> None:
    host.sessions("new", datetime.fromisoformat(CYCLE_START), "xxxxx")
    body = host.open_issue(host.found()[0])
    readable = host.folder.with_name(f"{host.folder.name}-2")
    readable.mkdir()
    (host.folder / "new00.jsonl").rename(readable / "new00.jsonl")
    host.folder.chmod(0)
    try:
        plan = host.file([])
    finally:
        host.folder.chmod(0o700)
    expect_equal(host.gh.issues[OPEN_ISSUE]["body"], body)
    expect("transcripts unavailable" in plan["not_updated"][KEY], str(plan["not_updated"]))
