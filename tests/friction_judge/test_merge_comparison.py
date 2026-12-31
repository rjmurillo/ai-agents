"""A merge is judged on two groups of runs that its time fixes, and the report shows them."""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from functools import partial
from typing import TYPE_CHECKING

import pytest

from scripts.friction_judge import __main__ as judge
from scripts.friction_judge import cycle, recount, recurrence
from scripts.friction_judge.sources import iso_z
from tests.friction_judge.fake_github import CONFIG
from tests.friction_judge.recount_host import CYCLE_START, DAY, KEY, NOW, OPEN_ISSUE, RED, Host
from tests.lib.expectations import expect_equal

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.friction_judge.schema import MergeReport

USAGE_EXIT, EXTERNAL_EXIT = 2, 3
MERGE = DAY + timedelta(days=5)
QUIET = "." * 100


@pytest.fixture
def host(tmp_path: Path) -> Host:
    return Host(tmp_path)


def _outcome(seen: MergeReport) -> tuple[int, int, bool, bool | None]:
    after = seen["after"]
    return after["failed_runs"], after["total_runs"], seen["measurable"], seen["moved"]


@pytest.mark.parametrize(
    ("before", "after", "outcome"),
    [
        # 10 of 20 before the merge: 24 failures in 100 runs show a drop, and 25 do not.
        ("x." * 10, "x" * 24 + "." * 76, (24, 100, True, True)),
        ("x." * 10, "x" * 25 + "." * 75, (25, 100, True, False)),
        # Only the first 100 runs count.
        ("x." * 10, QUIET + "x" * 60, (0, 100, True, True)),
        # A quiet period of fewer runs is no fix yet, and a bad one is no verdict yet.
        ("x." * 10, QUIET[1:], (0, 99, False, None)),
        ("x." * 10, "x" * 99, (99, 99, False, None)),
        # Too rare: the verdict comes with no run after the merge, once that is a day old.
        ("x" + "." * 49, "", (0, 0, True, False)),
        ("." * 5, "", (0, 0, True, False)),
        # The source does not cover the time before the merge.
        ("", QUIET, (0, 100, False, None)),
    ],
)
@pytest.mark.parametrize("key", [KEY, RED])
def test_a_merge_is_judged_on_the_first_100_runs(
    host: Host, key: str, before: str, after: str, outcome: tuple[int, int, bool, bool | None]
) -> None:
    _open_red_issue(host)
    for name, start, runs in zip("ab", (DAY, MERGE), (before, after), strict=True):
        if key == RED:
            host.gh.add_runs(start, runs)
        else:
            host.sessions(name, start, runs)
    seen = host.compare(key, MERGE)
    old = seen["before"]
    expect_equal((old["failed_runs"], old["total_runs"]), (before.count("x"), len(before)))
    expect_equal(_outcome(seen), outcome)


@pytest.mark.parametrize("key", [KEY, RED])
def test_only_the_7_days_before_the_merge_count(host: Host, key: str) -> None:
    _open_red_issue(host)
    add = host.gh.add_runs if key == RED else partial(host.sessions, "a")
    add(MERGE - timedelta(days=7, hours=2), "xxx.")
    expect_equal(host.compare(key, MERGE)["before"]["total_runs"], 2)


def test_an_earlier_close_does_not_shorten_the_time_before_the_merge(host: Host) -> None:
    host.sessions("a", DAY, "xxxxx.")
    host.open_issue(host.found("2026-12-07T00:00:00Z")[0])
    host.gh.close(OPEN_ISSUE, iso_z(DAY + timedelta(days=1)))
    expect_equal(host.compare(KEY, MERGE)["before"]["total_runs"], 6)


def test_a_later_read_finds_the_same_runs(host: Host) -> None:
    host.sessions("a", DAY, "x." * 10)
    host.sessions("b", MERGE, "x" + QUIET + "x" * 30)
    first = host.compare(KEY, MERGE, iso_z(MERGE + timedelta(hours=107)))
    expect_equal(_outcome(first), (1, 100, True, True))
    expect_equal(host.compare(KEY, MERGE), first)


def test_a_session_open_at_the_merge_counts_only_before_it(host: Host) -> None:
    host.sessions("a", DAY, "xx.")
    host.session("open", MERGE - timedelta(hours=1), failed=False)
    host.session("open", MERGE + timedelta(hours=1), failed=True)
    host.sessions("b", MERGE, "....")
    seen = host.compare(KEY, MERGE)
    expect_equal((seen["before"]["total_runs"], seen["after"]["failed_runs"]), (4, 0))


def _open_red_issue(host: Host) -> None:
    host.gh.add_runs(datetime.fromisoformat(CYCLE_START), "xxx")
    host.open_issue(host.found()[0])
    host.gh.runs.clear()


def test_a_run_created_before_the_merge_does_not_test_the_fix(host: Host) -> None:
    _open_red_issue(host)
    host.gh.add_runs(DAY, "xx.")
    host.gh.add_runs(MERGE - timedelta(minutes=5), "x")
    host.gh.add_runs(MERGE + timedelta(minutes=5), "....")
    seen = host.compare(RED, MERGE)
    old, new = seen["before"], seen["after"]
    expect_equal((old["failed_runs"], old["total_runs"]), (3, 4))
    expect_equal((new["failed_runs"], new["total_runs"]), (0, 4))


def test_a_run_created_before_the_7_days_does_not_count_when_it_ends_in_them(host: Host) -> None:
    _open_red_issue(host)
    host.gh.add_runs(MERGE - timedelta(days=7, minutes=5), "x..")
    expect_equal(host.compare(RED, MERGE)["before"]["total_runs"], 2)


def test_a_session_that_started_before_the_7_days_does_not_count(host: Host) -> None:
    host.sessions("a", DAY, "xx.")
    host.session("long", MERGE - timedelta(days=8), failed=False)
    host.session("long", MERGE - timedelta(days=6), failed=True)
    old = host.compare(KEY, MERGE)["before"]
    expect_equal((old["failed_runs"], old["total_runs"]), (2, 3))


@pytest.mark.parametrize("key", [KEY, RED])
def test_a_rare_finding_gets_its_verdict_one_day_after_the_merge(host: Host, key: str) -> None:
    _open_red_issue(host)
    add = host.gh.add_runs if key == RED else partial(host.sessions, "a")
    add(DAY, "x" + "." * 49)
    early = host.compare(key, MERGE, iso_z(MERGE + timedelta(hours=23)))
    expect_equal(_outcome(early), (0, 0, False, None))
    late = host.compare(key, MERGE, iso_z(MERGE + timedelta(hours=24)))
    expect_equal(_outcome(late), (0, 0, True, False))


def test_a_workflow_run_of_the_last_day_has_not_ended(host: Host) -> None:
    # A run that was created before it can still be open, and it takes an earlier place.
    _open_red_issue(host)
    host.gh.add_runs(DAY, "x." * 10)
    host.gh.add_runs(MERGE, QUIET)
    last = MERGE + timedelta(hours=99)
    early = host.compare(RED, MERGE, iso_z(last + timedelta(hours=23)))
    expect_equal(_outcome(early), (0, 98, False, None))
    late = host.compare(RED, MERGE, iso_z(last + timedelta(hours=25)))
    expect_equal(_outcome(late), (0, 100, True, True))


def test_a_rerun_after_the_merge_stays_a_run_from_before_it(host: Host) -> None:
    _open_red_issue(host)
    host.gh.add_runs(MERGE - timedelta(hours=6), "xxx..")
    host.gh.add_runs(MERGE, "...")
    host.gh.rerun(slice(3, 5), MERGE + timedelta(hours=1))
    seen = host.compare(RED, MERGE)
    expect_equal((seen["before"]["total_runs"], seen["measurable"]), (5, False))


def test_a_session_with_no_agent_reply_does_not_test_the_fix(host: Host) -> None:
    host.sessions("a", DAY, "xxx..")
    host.sessions_without_reply("b", MERGE, 5)
    seen = host.compare(KEY, MERGE)
    expect_equal((seen["after"]["total_runs"], seen["measurable"]), (0, False))


def test_a_session_with_no_agent_reply_does_not_count_before_the_merge(host: Host) -> None:
    host.sessions("a", DAY, "xxx..")
    host.sessions_without_reply("c", DAY, 4)
    expect_equal(host.compare(KEY, MERGE)["before"]["total_runs"], 5)


def test_a_session_with_only_an_api_error_does_not_test_the_fix(host: Host) -> None:
    host.sessions("a", DAY, "xxx..")
    host.sessions_without_reply("b", MERGE, 5)
    for path in host.folder.glob("b*.jsonl"):
        prompt = json.loads(path.read_text(encoding="utf-8").splitlines()[0])
        error = {**prompt, "type": "assistant", "isApiErrorMessage": True}
        path.write_text(f"{json.dumps(prompt)}\n{json.dumps(error)}\n", encoding="utf-8")
    seen = host.compare(KEY, MERGE)
    expect_equal((seen["after"]["total_runs"], seen["measurable"]), (0, False))


@pytest.mark.parametrize("failed", [True, False])
@pytest.mark.parametrize(("hours_quiet", "ended"), [(5, 0), (7, 1)])
def test_an_open_session_is_not_counted_after_the_merge(
    host: Host, hours_quiet: int, ended: int, *, failed: bool
) -> None:
    host.sessions("a", DAY, "x." * 10)
    last = datetime.fromisoformat(NOW) - timedelta(hours=hours_quiet)
    host.session("b", last, failed=failed)
    expect_equal(host.compare(KEY, MERGE)["after"]["total_runs"], ended)


@pytest.mark.parametrize("replied", [True, False])
def test_an_open_session_among_the_first_100_holds_the_verdict_back(
    host: Host, *, replied: bool
) -> None:
    # A session without a reply can still get one, and then it takes its early place.
    host.sessions("a", DAY, "x." * 10)
    host.sessions("b", MERGE + timedelta(hours=2), QUIET)
    end = datetime.fromisoformat(NOW)
    for moment in (MERGE + timedelta(hours=1), end - timedelta(hours=1)):
        host.session("open", moment, failed=False)
    path = host.folder / "open.jsonl"
    rows = path.read_text(encoding="utf-8").splitlines()
    kept = rows if replied else [row for row in rows if '"assistant"' not in row]
    path.write_text("\n".join(kept) + "\n", encoding="utf-8")
    expect_equal(_outcome(host.compare(KEY, MERGE)), (0, 99, False, None))
    later = host.compare(KEY, MERGE, iso_z(end + timedelta(days=1)))
    expect_equal(_outcome(later), (0, 100, True, True))


def test_a_copied_call_that_fails_again_counts(host: Host) -> None:
    host.sessions("a", DAY, "x..")
    host.sessions("b", MERGE, "x..")
    path = host.folder / "b00.jsonl"
    call, result = path.read_text(encoding="utf-8").splitlines()
    copied = {**json.loads(call), "forkedFrom": {"sessionId": "a00"}}
    path.write_text(f"{json.dumps(copied)}\n{result}\n", encoding="utf-8")
    seen = host.compare(KEY, MERGE)
    expect_equal((seen["after"]["failed_runs"], seen["after"]["total_runs"]), (1, 3))


def test_a_call_from_before_the_window_that_fails_inside_it_counts(host: Host) -> None:
    host.sessions("a", DAY, "x..")
    host.session("crossing", DAY - timedelta(days=9), failed=True)
    path = host.folder / "crossing.jsonl"
    call, result = path.read_text(encoding="utf-8").splitlines()
    late = {**json.loads(result), "timestamp": iso_z(DAY + timedelta(hours=5))}
    path.write_text(f"{call}\n{json.dumps(late)}\n", encoding="utf-8")
    target = recount.Host(CONFIG, host.gh, host.env)
    report = recount.report(target, datetime.fromisoformat(NOW), KEY, recurrence.Period())
    expect_equal((report["failed_runs"], report["total_runs"]), (2, 4))


def test_the_red_workflow_report_agrees_with_the_issue_at_the_same_cutoff(host: Host) -> None:
    end = datetime.fromisoformat(NOW)
    host.gh.add_runs(datetime.fromisoformat(CYCLE_START), "xxx..")
    host.gh.add_runs(end - timedelta(minutes=5), "x")
    host.open_issue(host.found()[0])
    host.file([])
    target = recount.Host(CONFIG, host.gh, host.env)
    report = recount.report(target, end, RED, recurrence.Period(until=NOW))
    expect_equal((report["failed_runs"], report["total_runs"]), (3, 5))
    expect_equal(host.status()[:2], (3, 5))


def test_the_report_agrees_with_the_issue(host: Host) -> None:
    host.sessions("a", DAY, "xx.xxx")
    host.sessions_without_reply("b", DAY, 3)
    host.open_issue(host.found("2026-12-07T00:00:00Z")[0])
    host.file([])
    report = recount.report(
        recount.Host(CONFIG, host.gh, host.env),
        datetime.fromisoformat(NOW),
        KEY,
        recurrence.Period(),
    )
    expect_equal((report["failed_runs"], report["total_runs"]), host.status()[:2])
    expect_equal((report["failed_runs"], report["total_runs"]), (5, 9))
    expect_equal(report["failed_sessions"], ["a00", "a01", "a03", "a04", "a05"])


@pytest.mark.parametrize("author", ["stranger", CONFIG["repo"]["owner"]])
def test_only_a_trusted_issue_names_the_workflow_to_read(host: Host, author: str) -> None:
    host.gh.add_runs(datetime.fromisoformat(CYCLE_START), "xxxxx")
    host.open_issue(host.found()[0], author=author)
    target = recount.Host(CONFIG, host.gh, host.env)
    period = recurrence.Period()
    if author != "stranger":
        report = recount.report(target, datetime.fromisoformat(NOW), RED, period)
        expect_equal(report["failed_runs"], 5)
        return
    with pytest.raises(recount.SourceError, match="names its workflow"):
        recount.report(target, datetime.fromisoformat(NOW), RED, period)


@pytest.mark.parametrize(
    ("args", "source", "code"),
    [
        (["--key", KEY], "present", 0),
        (["--key", KEY, "--merged-at", "2026-12-12T00:00:00Z"], "present", 0),
        (["--key", KEY, "--sessions", "0"], "present", USAGE_EXIT),
        (["--key", KEY, "--merged-at", NOW, "--since", NOW], "present", USAGE_EXIT),
        (["--key", "hub:error:503"], "present", USAGE_EXIT),
        (["--key", KEY], "missing", EXTERNAL_EXIT),
        (["--key", "actions:red:nobody"], "present", EXTERNAL_EXIT),
    ],
)
def test_the_recurrence_command_exit_codes(
    host: Host,
    monkeypatch: pytest.MonkeyPatch,
    args: list[str],
    source: str,
    code: int,
) -> None:
    host.sessions("a", DAY, "xx.")
    monkeypatch.setattr(judge, "GitHub", lambda *_, **__: host.gh)
    monkeypatch.setattr(cycle, "environment", lambda: host.env if source == "present" else {})
    expect_equal(judge.main(["recurrence", *args]), code)
