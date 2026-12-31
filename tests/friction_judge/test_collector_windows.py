"""Collector windows: Actions paging, timeouts, completion time, transcript pairing, hub keys."""

from __future__ import annotations

import itertools
import json
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, NamedTuple, cast

from scripts.friction_judge import actions, hub, sources, transcripts
from scripts.friction_judge.github_io import GitHub
from tests.friction_judge.builders import spend_findings_for
from tests.friction_judge.fake_github import CONFIG
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from scripts.friction_judge.github_io import Runner
    from scripts.friction_judge.schema import HubRow, JsonObject, RunRow

START = datetime(2026, 12, 11, tzinfo=UTC)
END = datetime(2026, 12, 18, tzinfo=UTC)
PATH = ".github/workflows/pr-maintenance.yml"
HOURLY_RUNS = 250
MIN_FAILURES = 3
WINDOW_FAILURES_ON_PAGE_TWO = 68
TIMEOUTS = 60
USERNAME = "someone"
HUB_START, HUB_END = "2026-12-11 00:00:00", "2026-12-18 00:00:00"


class Completed(NamedTuple):
    returncode: int
    stdout: str
    stderr: str = ""


def _stamp(moment: datetime) -> str:
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def _hourly(conclusions: dict[int, str]) -> list[RunRow]:
    # Newest-first hourly runs of one workflow. Index 0 was created an hour before END.
    runs: list[RunRow] = []
    for index in range(HOURLY_RUNS):
        created = END - timedelta(hours=index + 1)
        runs.append(
            {
                "id": index,
                "name": "PR Maintenance",
                "workflow": "PR Maintenance",
                "workflow_path": PATH,
                "event": "schedule",
                "conclusion": conclusions.get(index, "success"),
                "created_at": _stamp(created),
                "updated_at": _stamp(created + timedelta(minutes=5)),
            }
        )
    return runs


class FakeRuns:
    """Answer ``get_workflow_runs.py`` calls from a newest-first run list, page by page."""

    def __init__(self, runs: list[RunRow]) -> None:
        self.runs = runs
        self.calls: list[list[str]] = []

    def __call__(self, argv: Sequence[str]) -> Completed:
        args = list(argv)
        self.calls.append(args)
        status = args[args.index("--status") + 1]
        limit = int(args[args.index("--limit") + 1])
        page = int(args[args.index("--page") + 1]) if "--page" in args else 1
        matching = [r for r in self.runs if status in {"completed", r["conclusion"]}]
        rows = matching[(page - 1) * limit : page * limit]
        return Completed(0, json.dumps({"Success": True, "Error": None, "Data": {"runs": rows}}))


def _failed_counts(runs: list[RunRow]) -> tuple[list[float], FakeRuns]:
    fake = FakeRuns(runs)
    result = sources.read_actions(CONFIG, GitHub("o", "r", cast("Runner", fake)), START, END)
    expect_equal(result.state, "ok")
    return [f.counts["failed_runs"] for f in result.findings], fake


def _marked(indexes: range, conclusion: str) -> dict[int, str]:
    return dict(zip(indexes, itertools.repeat(conclusion), strict=False))


def test_failures_beyond_the_first_page_of_history_still_count() -> None:
    # Runs 100 to 167 hours old are inside the window, on page 2 of the history.
    counts, fake = _failed_counts(_hourly(_marked(range(100, 170), "failure")))
    expect_equal(counts, [WINDOW_FAILURES_ON_PAGE_TWO])
    expect(len(fake.calls) <= 2 * actions.MAX_RUN_PAGES, f"{len(fake.calls)} calls")


def test_timeouts_alone_reach_the_rate_calculation() -> None:
    counts, _ = _failed_counts(_hourly(_marked(range(60), "timed_out")))
    expect_equal(counts, [TIMEOUTS])


def test_failures_and_timeouts_are_discovered_together() -> None:
    # Two failures are under the minimum alone. The timeouts bring the workflow over it.
    conclusions = _marked(range(2), "failure") | _marked(range(2, 60), "timed_out")
    counts, _ = _failed_counts(_hourly(conclusions))
    expect_equal(counts, [TIMEOUTS])


def test_paging_stops_at_the_page_cap() -> None:
    pages: list[int] = []

    def fetch(page: int) -> list[RunRow]:
        pages.append(page)
        return _hourly({})[: actions.RUN_PAGE_SIZE]

    history = actions.fetch_runs_since(fetch, START)
    expect_equal(pages, list(range(1, actions.MAX_RUN_PAGES + 1)))
    expect(history.capped, "a read stopped by the page cap is reported as capped")


def test_paging_reads_one_page_past_the_start_for_late_finishers() -> None:
    full = _hourly({})
    size = actions.RUN_PAGE_SIZE
    pages: list[int] = []

    def fetch(page: int) -> list[RunRow]:
        pages.append(page)
        return full[(page - 1) * size : page * size]

    # Page 2 ends 200 hours back, 32 hours before the window start: past the one day slack.
    history = actions.fetch_runs_since(fetch, START)
    expect_equal(pages, [1, 2])
    expect_equal(len(history.runs), 2 * actions.RUN_PAGE_SIZE)
    expect(not history.capped, "a read that reached the horizon is complete")


def test_a_run_on_two_pages_counts_once() -> None:
    full = _hourly({})
    size = actions.RUN_PAGE_SIZE

    def fetch(page: int) -> list[RunRow]:
        # One run ended after the read of page 1, so each later page starts one row early.
        first = (page - 1) * size - (page > 1)
        return full[first : first + size]

    ids = [run["id"] for run in actions.fetch_runs_since(fetch, START).runs]
    expect_equal(ids, [run["id"] for run in full[: 2 * size - 1]])


def test_a_short_page_ends_the_history_only_before_an_empty_page() -> None:
    pages: list[int] = []

    def fetch(page: int) -> list[RunRow]:
        pages.append(page)
        return _hourly({})[:7] if page == 1 else []

    history = actions.fetch_runs_since(fetch, START)
    expect_equal(len(history.runs), 7)
    expect_equal(pages, [1, 2])
    expect(history.steady and not history.capped, "an empty page ends a complete read")


def test_runs_after_a_short_page_show_that_the_page_lacked_runs() -> None:
    size = actions.RUN_PAGE_SIZE
    full = _hourly({})
    pages = {1: full[: size - 1], 2: full[size : 2 * size]}
    history = actions.fetch_runs_since(lambda page: pages[page], START)
    expect_equal(len(history.runs), 2 * size - 1)
    expect(not history.steady, "a read with a gap is not complete")


def test_a_read_with_a_gap_goes_on_to_the_horizon() -> None:
    size = actions.RUN_PAGE_SIZE
    full = _hourly({})
    # Page 1 lacks a run and page 2 ends inside the window, so page 3 has runs that count.
    pages = {1: full[: size - 1], 2: full[size : size + 50], 3: full[size + 50 : 2 * size + 50]}
    history = actions.fetch_runs_since(lambda page: pages[page], START)
    expect_equal(len(history.runs), 2 * size + 49)
    expect(not history.steady, "the read keeps the mark of its gap")


def test_a_read_with_a_gap_at_the_page_cap_is_capped_and_not_steady() -> None:
    recent = _hourly({})[:7]
    history = actions.fetch_runs_since(lambda _page: recent, START)
    expect(history.capped and not history.steady, "both facts are in the answer")


def test_a_short_page_past_the_horizon_does_not_end_the_read() -> None:
    size = actions.RUN_PAGE_SIZE
    full = _hourly({})
    # Page 1 has every third run of the first 240 hours: 80 runs, back past the one day slack.
    pages = {1: full[:240:3], 2: full[240 : 240 + size]}
    history = actions.fetch_runs_since(lambda page: pages[page], START)
    expect(not history.steady, "runs behind a short page show that the page lacked runs")


def test_a_history_that_ends_past_the_horizon_is_complete() -> None:
    full = _hourly({})[:240:3]
    read = actions.fetch_runs_since(lambda page: full if page == 1 else [], START)
    expect_equal(len(read.runs), len(full))
    expect(read.steady and not read.capped, "the empty page after it ends a complete read")


def test_capped_history_is_not_rated_and_the_state_says_so() -> None:
    # Runs every 5 minutes: 1,100 runs stay inside the window, past the page cap.
    dense = [
        {
            **run,
            "created_at": _stamp(END - timedelta(minutes=5 * (n + 1))),
            "updated_at": _stamp(END - timedelta(minutes=5 * n + 1)),
        }
        for n, run in enumerate(_hourly(_marked(range(60), "failure")) * 5)
    ][:1100]
    fake = FakeRuns(cast("list[RunRow]", dense))
    result = sources.read_actions(CONFIG, GitHub("o", "r", cast("Runner", fake)), START, END)
    expect_equal(result.findings, [])
    expect_equal(result.state, f"ok (incomplete history: {PATH} (page cap))")


def test_a_workflow_with_a_run_open_over_the_slack_is_not_rated() -> None:
    runs = _hourly(_marked(range(60), "failure"))
    runs[70] = {**runs[70], "created_at": _stamp(START - timedelta(days=3))}
    fake = FakeRuns(runs)
    result = sources.read_actions(CONFIG, GitHub("o", "r", cast("Runner", fake)), START, END)
    expect_equal(result.findings, [])
    expect_equal(result.state, f"ok (incomplete history: {PATH} (a run stayed open over one day))")


def _run(created: str, finished: str, conclusion: str, number: int) -> RunRow:
    return {
        "id": number,
        "name": "CI",
        "workflow": "CI",
        "workflow_path": ".github/workflows/ci.yml",
        "event": "push",
        "conclusion": conclusion,
        "created_at": created,
        "updated_at": finished,
    }


def _failed_in(runs: list[RunRow], start: datetime, end: datetime) -> int:
    found = actions.red_workflow_findings(runs, start, end, 1, 0.0)
    return int(found[0].counts["failed_runs"]) if found else 0


def test_run_finishing_after_the_window_end_counts_in_the_next_cycle_only() -> None:
    late = _run("2026-12-17T23:50:00Z", "2026-12-18T00:20:00Z", "failure", 1)
    next_end = END + timedelta(days=7)
    expect_equal(_failed_in([late], START, END), 0)
    expect_equal(_failed_in([late], END, next_end), 1)


def test_run_created_before_the_window_start_counts_when_it_finishes_inside() -> None:
    early = _run("2026-12-10T23:50:00Z", "2026-12-11T00:20:00Z", "failure", 2)
    expect_equal(_failed_in([early], START, END), 1)
    expect_equal(_failed_in([early], START - timedelta(days=7), START), 0)


def test_discovery_counts_failures_by_completion_time() -> None:
    late = [_run("2026-12-17T23:50:00Z", "2026-12-18T00:20:00Z", "failure", n) for n in range(3)]
    asked: list[str] = []

    def history(path: str) -> list[RunRow]:
        asked.append(path)
        return []

    actions.runs_for_failing_workflows(late, history, START, END, MIN_FAILURES)
    expect_equal(asked, [])


def _call_and_result(call_at: str, result_at: str, error: str, session: str) -> list[JsonObject]:
    use_id = f"u-{session}"
    return [
        {
            "type": "assistant",
            "timestamp": call_at,
            "message": {
                "id": f"m-{session}",
                "usage": {"input_tokens": 1, "output_tokens": 1},
                "content": [
                    {"type": "tool_use", "id": use_id, "name": "Read", "input": {"file_path": "x"}}
                ],
            },
        },
        {
            "type": "user",
            "timestamp": result_at,
            "message": {
                "content": [
                    {
                        "type": "tool_result",
                        "tool_use_id": use_id,
                        "is_error": True,
                        "content": error,
                    }
                ]
            },
        },
    ]


def _session(root: Path, name: str, records: list[JsonObject]) -> Path:
    path = root / f"{name}.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in records) + "\n", encoding="utf-8")
    return path


def test_call_before_the_window_pairs_with_a_failure_inside_it(tmp_path: Path) -> None:
    files = [
        _session(
            tmp_path,
            f"s{n}",
            _call_and_result(
                "2026-12-10T23:59:50.000Z", "2026-12-11T00:00:10.000Z", "boom happened", str(n)
            ),
        )
        for n in range(MIN_FAILURES)
    ]
    findings, sessions = transcripts.tool_failure_findings(
        files, "2026-12-11T00:00:00", "2026-12-18T00:00:00", MIN_FAILURES, MIN_FAILURES
    )
    expect_equal(sessions, MIN_FAILURES)
    expect_equal([f.counts["failed_tool_calls"] for f in findings], [MIN_FAILURES])


def test_failure_after_the_window_end_does_not_count(tmp_path: Path) -> None:
    files = [
        _session(
            tmp_path,
            f"s{n}",
            _call_and_result(
                "2026-12-17T23:59:50.000Z", "2026-12-18T00:00:10.000Z", "boom happened", str(n)
            )
            + _call_and_result(
                "2026-12-12T00:00:00.000Z", "2026-12-12T00:00:01.000Z", "fine now", f"in{n}"
            )[:1],
        )
        for n in range(MIN_FAILURES)
    ]
    findings, _ = transcripts.tool_failure_findings(
        files, "2026-12-11T00:00:00", "2026-12-18T00:00:00", 1, 1
    )
    expect_equal(findings, [])


TOTALS = {"codex": 100}


def _error_row(msg_class: str, provider: str = "codex") -> HubRow:
    return {
        "client_status": 500,
        "statuses": [500],
        "provider": provider,
        "msg_class": msg_class,
        "sample": "",
        "n": 9,
        "sessions": 1,
        "never_sent": 0,
        "first": HUB_START,
        "last": HUB_END,
        "ids": [],
        "models": [],
    }


class _Rows:
    def __init__(self, rows: list[HubRow]) -> None:
        self.rows = rows

    def __call__(self, _sql: str) -> list[HubRow]:
        return self.rows


def test_error_class_with_a_home_path_keeps_the_username_out_of_the_key() -> None:
    row = _error_row(f"cannot read /home/{USERNAME}/src/app/config.json")
    [finding] = hub.error_findings(hub.error_rows(_Rows([row]), HUB_START, HUB_END, 5), TOTALS)
    expect(USERNAME not in finding.key, f"the key leaked a username: {finding.key}")
    expect(USERNAME not in json.dumps(finding.to_dict()), "the finding leaked a username")


def test_windows_home_path_in_an_error_class_is_scrubbed_from_the_key() -> None:
    row = _error_row(f"missing C:\\Users\\{USERNAME}\\app\\x.json")
    [finding] = hub.error_findings(hub.error_rows(_Rows([row]), HUB_START, HUB_END, 5), TOTALS)
    expect(USERNAME not in finding.key, f"the key leaked a username: {finding.key}")


def test_provider_with_a_home_path_is_scrubbed_from_failover_and_error_keys() -> None:
    provider = f"/home/{USERNAME}/bin/proxy"
    [errored] = hub.error_findings(
        hub.error_rows(_Rows([_error_row("boom", provider)]), HUB_START, HUB_END, 5),
        {**TOTALS, provider: 50},
    )
    failover_row = cast(
        "HubRow",
        {
            "provider": provider,
            "n": 4,
            "retries": 9,
            "sessions": 2,
            "first": HUB_START,
            "last": HUB_END,
            "ids": [],
        },
    )
    [failed_over] = hub.failover_findings(
        hub.failover_rows(_Rows([failover_row]), HUB_START, HUB_END, 5), {**TOTALS, provider: 50}
    )
    for finding in (errored, failed_over):
        expect(USERNAME not in finding.key, f"the key leaked a username: {finding.key}")
        expect(USERNAME not in json.dumps(finding.to_dict()), "the finding leaked a username")


def test_user_agent_with_a_home_path_is_scrubbed_from_the_spend_key() -> None:
    ua = f"C:\\Users\\{USERNAME}\\agent/1.0"
    median = cast("HubRow", {"m": 10, "n": 5})
    outlier = cast(
        "HubRow",
        {
            "session_id": "s1",
            "ua": ua,
            "req": 3,
            "t": 9_000_000,
            "first": HUB_START,
            "last": HUB_END,
        },
    )
    sessions = cast("HubRow", {"ua": ua, "sessions": 5, "anomalous": 1})
    answers = iter([[median], [outlier], [sessions]])

    def query(_sql: str) -> list[HubRow]:
        return next(answers)

    [finding] = spend_findings_for(query, HUB_START, HUB_END, 3.0, 1000)
    expect(USERNAME not in finding.key, f"the key leaked a username: {finding.key}")
    expect(USERNAME not in json.dumps(finding.to_dict()), "the finding leaked a username")


def test_a_rerun_or_cancelled_run_is_not_a_long_run() -> None:
    long_open = _run("2026-12-10T00:00:00Z", "2026-12-12T00:00:00Z", "success", 7)
    rerun: RunRow = {**long_open, "run_attempt": 2}
    cancelled: RunRow = {**long_open, "conclusion": "cancelled"}
    expect(actions.outlasts_slack([long_open]), "a first-attempt run open two days is long")
    expect(not actions.outlasts_slack([rerun, cancelled]), "a re-run or cancel counted as long")
