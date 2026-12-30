"""A merge is judged on as many runs after it as before it, and the report shows those runs."""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

import pytest

from scripts.friction_judge import __main__ as judge
from scripts.friction_judge import cycle, recount, recurrence
from scripts.friction_judge.sources import iso_z
from tests.friction_judge.fake_github import CONFIG
from tests.friction_judge.pattern_judge import LOOP
from tests.friction_judge.recount_host import CYCLE_START, DAY, KEY, NOW, RED, Host
from tests.lib.expectations import expect_equal

if TYPE_CHECKING:
    from pathlib import Path

USAGE_EXIT, EXTERNAL_EXIT = 2, 3
LIMIT = LOOP["min_failed_runs"]
MERGE = DAY + timedelta(days=5)


@pytest.fixture
def host(tmp_path: Path) -> Host:
    return Host(tmp_path)


@pytest.mark.parametrize(
    ("marks", "sizes", "verdict"),
    [
        # The newest runs that hold 10 failures are the 20 runs of the second half.
        (("." * 20 + "x." * LIMIT, "." * 25), (10, 20, 0, 20), (True, True)),
        (("x." * LIMIT, "x" + "." * 25), (10, 20, 1, 20), (True, True)),
        # A short quiet period after the merge is not a fix.
        (("x." * LIMIT, "..."), (10, 20, 0, 3), (False, None)),
        (("x." * LIMIT, ""), (10, 20, 0, 0), (False, None)),
        # A fix that does nothing.
        (("x." * LIMIT, "x." * LIMIT), (10, 20, 10, 20), (True, False)),
        # As many failures in fewer runs settles it early.
        (("x." * LIMIT, "x" * LIMIT), (10, 20, 10, 10), (True, False)),
        # Fewer than 10 failures: the rate path compares all runs of the window.
        (("xxx..", "....."), (3, 5, 0, 5), (True, True)),
        # Two zeros show nothing.
        ((".....", "....."), (0, 5, 0, 5), (False, None)),
        (("", "xxx"), (0, 0, 0, 0), (False, None)),
    ],
)
@pytest.mark.parametrize("key", [KEY, RED])
def test_a_merge_compares_equal_numbers_of_runs(
    host: Host,
    key: str,
    marks: tuple[str, str],
    sizes: tuple[int, int, int, int],
    verdict: tuple[bool, bool | None],
) -> None:
    host.gh.add_runs(datetime.fromisoformat(CYCLE_START), "xxx")
    host.open_issue(host.found()[0])
    host.gh.runs.clear()
    add = host.gh.add_runs if key == RED else None
    for name, start, runs in zip("ab", (DAY, MERGE), marks, strict=True):
        if add:
            add(start, runs)
        else:
            host.sessions(name, start, runs)
    seen = host.compare(key, MERGE)
    old, new = seen["before"], seen["after"]
    counts = old["failed_runs"], old["total_runs"], new["failed_runs"], new["total_runs"]
    expect_equal(counts, sizes)
    expect_equal((seen["measurable"], seen["moved"]), verdict)


def test_a_session_open_at_the_merge_counts_only_before_it(host: Host) -> None:
    host.sessions("a", DAY, "xx.")
    host.session("open", MERGE - timedelta(hours=1), failed=False)
    host.session("open", MERGE + timedelta(hours=1), failed=True)
    host.sessions("b", MERGE, "....")
    seen = host.compare(KEY, MERGE)
    expect_equal((seen["before"]["total_runs"], seen["after"]["failed_runs"]), (4, 0))
    expect_equal((seen["measurable"], seen["moved"]), (True, True))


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
    expect_equal((new["failed_runs"], new["total_runs"], seen["moved"]), (0, 4, True))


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


def test_a_session_with_only_an_api_error_does_not_test_the_fix(host: Host) -> None:
    host.sessions("a", DAY, "xxx..")
    host.sessions_without_reply("b", MERGE, 5)
    for path in host.folder.glob("b*.jsonl"):
        prompt = json.loads(path.read_text(encoding="utf-8").splitlines()[0])
        error = {**prompt, "type": "assistant", "isApiErrorMessage": True}
        path.write_text(f"{json.dumps(prompt)}\n{json.dumps(error)}\n", encoding="utf-8")
    seen = host.compare(KEY, MERGE)
    expect_equal((seen["after"]["total_runs"], seen["measurable"]), (0, False))


@pytest.mark.parametrize(
    ("hours_quiet", "marks", "after"),
    [
        (5, "...", (0, 0)),
        (7, "...", (0, 3)),
        (5, "x..", (0, 0)),
        # As many failures as before: a session that is still open cannot take one back.
        (5, "xx.", (2, 3)),
    ],
)
def test_an_open_session_is_no_pass_after_the_merge(
    host: Host, hours_quiet: int, marks: str, after: tuple[int, int]
) -> None:
    host.sessions("a", DAY, "xx.")
    for index, mark in enumerate(marks):
        last = datetime.fromisoformat(NOW) - timedelta(hours=hours_quiet)
        host.session(f"b{index}", last, failed=mark == "x")
    new = host.compare(KEY, MERGE)["after"]
    expect_equal((new["failed_runs"], new["total_runs"]), after)


@pytest.mark.parametrize(("hours", "verdict"), [(2, (False, None)), (12, (True, True))])
def test_a_failure_behind_open_sessions_gives_no_early_verdict(
    host: Host, hours: int, verdict: tuple[bool, bool | None]
) -> None:
    host.sessions("a", DAY, "xx...")
    for index, mark in enumerate(".....xx"):
        host.session(f"b{index}", MERGE + timedelta(minutes=10 * index), failed=mark == "x")
    seen = host.compare(KEY, MERGE, iso_z(MERGE + timedelta(hours=hours)))
    expect_equal((seen["measurable"], seen["moved"]), verdict)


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
    host.sessions("b", MERGE, "x...")
    seen = host.compare(KEY, MERGE)
    expect_equal((seen["before"]["failed_runs"], seen["before"]["total_runs"]), (2, 4))
    expect_equal((seen["after"]["failed_runs"], seen["moved"]), (1, True))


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
