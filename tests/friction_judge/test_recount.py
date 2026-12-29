"""An open issue shows the count of the whole count window, and a merge compares equal sizes."""

from __future__ import annotations

import json
import os
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, override

import pytest

from scripts.factory import loop_queue
from scripts.friction_judge import __main__ as judge
from scripts.friction_judge import cycle, recount, recurrence, sources, transcripts
from scripts.friction_judge.filing_gate import check_body
from scripts.friction_judge.findings import issue_body, write_findings
from scripts.friction_judge.sources import iso_z
from tests.friction_judge.fake_github import CONFIG, FakeGitHub, recurrence_state
from tests.friction_judge.pattern_judge import LOOP
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from scripts.friction_judge.findings import Finding
    from scripts.friction_judge.schema import FilingPlan, MergeReport, RunRow, ScanMeta

BOOM = "boom happened"
KEY = transcripts.finding_key(transcripts.failure_key("Read", BOOM, None) or "")
WORKFLOW = ".github/workflows/pytest.yml"
RED = "actions:red:github-workflows-pytest-yml"
DAY = datetime(2026, 12, 7, tzinfo=UTC)
CYCLE_START, NOW = "2026-12-19T12:00:00Z", "2026-12-20T00:00:00Z"
OPEN_ISSUE = 40
USAGE_EXIT, EXTERNAL_EXIT = 2, 3
LIMIT = LOOP["min_failed_runs"]


class Host:
    """A host with agent transcripts, a workflow history, and a fake GitHub."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.folder = root / "claude" / "projects" / "-src-ai-agents"
        self.folder.mkdir(parents=True)
        self.env = {CONFIG["sources"]["transcripts"]["root_env"]: str(root / "claude")}
        self.gh = RunsGitHub()

    def session(self, name: str, moment: datetime, *, failed: bool, error: str = BOOM) -> None:
        stamp = moment.strftime("%Y-%m-%dT%H:%M:%S.000Z")
        call = {"type": "tool_use", "id": name, "name": "Read", "input": {"file_path": "x"}}
        result = {
            "type": "tool_result",
            "tool_use_id": name,
            "is_error": failed,
            "content": error if failed else "ok",
        }
        rows = [
            {"type": "assistant", "timestamp": stamp, "message": {"id": name, "content": [call]}},
            {"type": "user", "timestamp": stamp, "message": {"content": [result]}},
        ]
        with (self.folder / f"{name}.jsonl").open("a", encoding="utf-8") as handle:
            handle.writelines(json.dumps(row) + "\n" for row in rows)

    def sessions(self, prefix: str, start: datetime, marks: str) -> None:
        # One session an hour. An ``x`` shows the failure and a dot does not.
        for index, mark in enumerate(marks):
            moment = start + timedelta(hours=index)
            self.session(f"{prefix}{index:02}", moment, failed=mark == "x")

    def sessions_without_reply(self, prefix: str, start: datetime, count: int) -> None:
        stamp = iso_z(start + timedelta(hours=1))
        row = {"type": "user", "timestamp": stamp, "message": {"content": "start"}}
        for index in range(count):
            path = self.folder / f"{prefix}{index}.jsonl"
            path.write_text(json.dumps(row) + "\n", encoding="utf-8")

    def found(self, start: str = CYCLE_START) -> list[Finding]:
        window = datetime.fromisoformat(start), datetime.fromisoformat(NOW)
        hits = sources.read_transcripts(CONFIG, self.env, *window).findings
        return [*hits, *sources.read_actions(CONFIG, self.gh, *window).findings]

    def file(
        self,
        found: list[Finding],
        restarts: dict[str, str] | None = None,
        *,
        dry_run: bool = False,
        env: Mapping[str, str] | None = None,
    ) -> FilingPlan:
        run_dir = self.root / f"run-{len(list(self.root.iterdir()))}"
        run_dir.mkdir()
        meta: ScanMeta = {
            "window_start": CYCLE_START,
            "window_end": NOW,
            "cadence_minutes": 360,
            "ledger_issue": None,
            "sources": {"hub": "ok", "actions": "ok", "transcripts": "ok"},
            "sessions_read": 0,
        }
        write_findings(run_dir / "findings.json", found, meta)
        recurrence.write_state(run_dir, {**recurrence_state(), "restarts": restarts or {}})
        return cycle.file_findings(
            CONFIG,
            self.gh,
            run_dir,
            dry_run=dry_run,
            duplicates={},
            file_anyway=set(),
            env=self.env if env is None else env,
        )

    def open_issue(self, finding: Finding, author: str = CONFIG["repo"]["owner"]) -> str:
        body = issue_body(finding, (CYCLE_START, NOW))
        self.gh.issues[OPEN_ISSUE] = {
            "title": "t",
            "labels": ["friction"],
            "body": body,
            "author": author,
        }
        return body

    def status(self, number: int = OPEN_ISSUE) -> tuple[int | None, int | None, str]:
        body = self.gh.issues[number]["body"]
        expect_equal(check_body(body).errors, [])
        parsed = loop_queue.parse_finding(body, LOOP["judge_format"])
        state = loop_queue.issue_status({"body": body}, parsed, LOOP)
        return parsed.failed_runs, parsed.total_runs, state

    def compare(self, key: str, merged_at: datetime, now: str = NOW) -> MergeReport:
        host = recount.Host(CONFIG, self.gh, self.env)
        return recount.compare(host, datetime.fromisoformat(now), key, iso_z(merged_at))


class RunsGitHub(FakeGitHub):
    """A fake GitHub that also answers with the runs of one workflow, newest first."""

    def __init__(self) -> None:
        super().__init__()
        self.runs: list[RunRow] = []

    def add_runs(self, start: datetime, marks: str, minutes: int = 10) -> None:
        for index, mark in enumerate(marks):
            created = start + timedelta(hours=index)
            self.runs.append(
                {
                    "id": len(self.runs),
                    "name": "Python Tests",
                    "workflow": "Python Tests",
                    "workflow_path": WORKFLOW,
                    "event": "push",
                    "conclusion": "failure" if mark == "x" else "success",
                    "created_at": iso_z(created),
                    "updated_at": iso_z(created + timedelta(minutes=minutes)),
                }
            )

    @override
    def workflow_runs(
        self,
        *,
        branch: str,
        status: str,
        workflow: str | None = None,
        limit: int = 100,
        page: int = 1,
    ) -> list[RunRow]:
        rows = [r for r in self.runs if status in {"completed", r["conclusion"]}]
        rows.sort(key=lambda r: r["created_at"], reverse=True)
        return rows[(page - 1) * limit : page * limit]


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


@pytest.mark.parametrize("env", [None, {}])
def test_nothing_after_the_close_files_no_new_issue(
    host: Host, env: Mapping[str, str] | None
) -> None:
    start = datetime.fromisoformat(CYCLE_START)
    host.sessions("new", start, "xxxxx")
    closed = iso_z(start + timedelta(hours=4, minutes=30))
    plan = host.file(host.found(), {KEY: closed}, env=env)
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


@pytest.mark.parametrize("dry_run", [True, False])
def test_an_unavailable_source_leaves_the_count_and_says_why(host: Host, dry_run: bool) -> None:
    host.sessions("new", datetime.fromisoformat(CYCLE_START), "xxxxx")
    body = host.open_issue(host.found()[0])
    plan = host.file([], dry_run=dry_run, env={})
    expect_equal(host.gh.issues[OPEN_ISSUE]["body"], body)
    expect("unavailable" in plan["not_updated"][KEY], str(plan["not_updated"]))


def test_a_new_finding_keeps_its_own_count_when_the_source_goes_away(host: Host) -> None:
    host.sessions("new", datetime.fromisoformat(CYCLE_START), "xxxxx")
    plan = host.file(host.found(), env={})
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


MERGE = DAY + timedelta(days=5)


@pytest.mark.parametrize(
    ("before", "after", "sizes", "verdict"),
    [
        # The newest runs that hold 10 failures are the 20 runs of the second half.
        ("." * 20 + "x." * LIMIT, "." * 25, (10, 20, 0, 20), (True, True)),
        ("x." * LIMIT, "x" + "." * 25, (10, 20, 1, 20), (True, True)),
        # A short quiet period after the merge is not a fix.
        ("x." * LIMIT, "...", (10, 20, 0, 3), (False, None)),
        ("x." * LIMIT, "", (10, 20, 0, 0), (False, None)),
        # A fix that does nothing.
        ("x." * LIMIT, "x." * LIMIT, (10, 20, 10, 20), (True, False)),
        # As many failures in fewer runs settles it early.
        ("x." * LIMIT, "x" * LIMIT, (10, 20, 10, 10), (True, False)),
        # Fewer than 10 failures: the rate path compares all runs of the window.
        ("xxx..", ".....", (3, 5, 0, 5), (True, True)),
        # Two zeros show nothing.
        (".....", ".....", (0, 5, 0, 5), (False, None)),
        ("", "xxx", (0, 0, 0, 0), (False, None)),
    ],
)
@pytest.mark.parametrize("key", [KEY, RED])
def test_a_merge_compares_equal_numbers_of_runs(
    host: Host,
    key: str,
    before: str,
    after: str,
    sizes: tuple[int, int, int, int],
    verdict: tuple[bool, bool | None],
) -> None:
    host.gh.add_runs(datetime.fromisoformat(CYCLE_START), "xxx")
    host.open_issue(host.found()[0])
    host.gh.runs.clear()
    add = host.gh.add_runs if key == RED else None
    for name, start, marks in (("a", DAY, before), ("b", MERGE, after)):
        if add:
            add(start, marks)
        else:
            host.sessions(name, start, marks)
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
    for run in host.gh.runs[3:5]:
        run["updated_at"] = iso_z(MERGE + timedelta(hours=1))
    seen = host.compare(RED, MERGE)
    expect_equal((seen["before"]["total_runs"], seen["measurable"]), (5, False))


def test_a_session_with_no_agent_reply_does_not_test_the_fix(host: Host) -> None:
    host.sessions("a", DAY, "xxx..")
    host.sessions_without_reply("b", MERGE, 5)
    seen = host.compare(KEY, MERGE)
    expect_equal((seen["after"]["total_runs"], seen["measurable"]), (0, False))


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


@pytest.mark.parametrize(("author", "found"), [("stranger", False), ("owner", True)])
def test_only_a_trusted_issue_names_the_workflow_to_read(
    host: Host, author: str, found: bool
) -> None:
    host.gh.add_runs(datetime.fromisoformat(CYCLE_START), "xxxxx")
    owner = CONFIG["repo"]["owner"]
    host.open_issue(host.found()[0], author=owner if author == "owner" else author)
    target = recount.Host(CONFIG, host.gh, host.env)
    period = recurrence.Period()
    if found:
        report = recount.report(target, datetime.fromisoformat(NOW), RED, period)
        expect_equal(report["failed_runs"], 5)
        return
    with pytest.raises(recount.SourceError, match="names its workflow"):
        recount.report(target, datetime.fromisoformat(NOW), RED, period)


@pytest.mark.parametrize(
    ("args", "with_transcripts", "code"),
    [
        (["--key", KEY], True, 0),
        (["--key", KEY, "--merged-at", "2026-12-12T00:00:00Z"], True, 0),
        (["--key", KEY, "--sessions", "0"], True, USAGE_EXIT),
        (["--key", KEY, "--merged-at", NOW, "--since", NOW], True, USAGE_EXIT),
        (["--key", "hub:error:503"], True, USAGE_EXIT),
        (["--key", KEY], False, EXTERNAL_EXIT),
        (["--key", "actions:red:nobody"], True, EXTERNAL_EXIT),
    ],
)
def test_the_recurrence_command_exit_codes(
    host: Host,
    monkeypatch: pytest.MonkeyPatch,
    args: list[str],
    with_transcripts: bool,
    code: int,
) -> None:
    host.sessions("a", DAY, "xx.")
    monkeypatch.setattr(judge, "GitHub", lambda *_, **__: host.gh)
    monkeypatch.setattr(cycle, "environment", lambda: host.env if with_transcripts else {})
    expect_equal(judge.main(["recurrence", *args]), code)
