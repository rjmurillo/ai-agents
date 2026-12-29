"""Tokens per merged PR count only the merges whose whole traffic was measured."""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from typing import TYPE_CHECKING, cast

import pytest

from scripts.factory.merge_tokens import main, merged_spans, report
from scripts.factory.router_capture import attempt_windows
from scripts.factory.router_hub import QUERY

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.factory.router_types import Attempt, Capture, HubRow, Run

SINCE = "2026-12-22T00:00:00.000Z"
BEFORE = "2026-12-29T00:00:00.000Z"
MERGED = "2026-12-23T12:00:00.000Z"
NO_WINDOW = "a session has no window that can join to the hub"


def _run(name: str, *prs: int, **changes: object) -> Run:
    links = [
        {"number": pr, "source": "created", "linkedAt": MERGED, "snapshot": {"mergedAt": MERGED}}
        for pr in prs
    ]
    run = {"thread_id": name, "run_id": f"run-{name}", "ordinal": 1, "task_class": "worker"}
    return cast("Run", {**run, "links": links, **changes})


def _attempt(name: str, first: int = 1, last: int = 2, **changes: object) -> Attempt:
    attempt = {
        "run_id": f"run-{name}",
        "attempt_id": f"attempt-{name}",
        "provider": "claudeAgent",
        "session": f"session-{name}",
        "started": f"2026-12-23T{first:02}:00:00.000Z",
        "ended": f"2026-12-23T{last:02}:00:00.000Z",
        "overlaps": False,
        "shared": False,
    }
    return cast("Attempt", {**attempt, **changes})


def _capture(runs: list[Run], attempts: list[Attempt]) -> Capture:
    capture = {"since": SINCE, "before": BEFORE, "project_id": "example", "runs": runs}
    return cast("Capture", {**capture, "attempts": attempts, "earlier_runs": []})


def _row(index: int, *, files: int = 2) -> HubRow:
    return (index, 2, files, 100, 50, 3000, 200, 40, 0, ["example"], ["high"])


NO_TOKENS: HubRow = (1, 2, 2, 0, 0, 0, 0, 0, 0, ["example"], ["high"])


def test_a_full_window_divides_every_token_by_every_merge() -> None:
    capture = _capture(
        [_run("a", 1, 2), _run("b", 3), _run("idle"), _run("judge", 9, task_class="judge")],
        [_attempt("a"), _attempt("b"), _attempt("idle"), _attempt("judge")],
    )
    failed: HubRow = (1, 2, 2, 100, 50, 3000, 200, 40, 1, ["example"], ["high"])
    result = report(capture, [_row(0), failed])
    assert (result["merged_prs"], result["measured_prs"]) == (3, 3)
    assert result["tokens"] == 6700, "reasoning tokens are part of the output tokens"
    assert result["cache_read_tokens"] == 6000
    assert result["failed_requests"] == 1
    assert result["tokens_per_merged_pr"] == result["tokens_per_measured_pr"] == 2233
    assert result["unmeasured"] == []


def test_a_pr_that_two_threads_share_counts_once() -> None:
    capture = _capture(
        [_run("a", 1), _run("b", 2), _run("c", 1, 2)],
        [_attempt("a"), _attempt("b"), _attempt("c")],
    )
    result = report(capture, [_row(0), _row(1), _row(2)])
    assert (result["merged_prs"], result["tokens"]) == (2, 10050)


@pytest.mark.parametrize(
    ("run", "attempt", "usage", "reason"),
    [
        ({}, {}, [_row(0)], "the hub has no request for a session"),
        ({}, {}, [_row(0), _row(1, files=1)], "the hub holds a request twice"),
        ({}, {}, [_row(0), NO_TOKENS], "the hub holds no tokens for a session"),
        ({"ordinal": 2}, {}, [_row(0), _row(1)], "a thread has runs before the window"),
        ({}, {"overlaps": True}, [_row(0)], NO_WINDOW),
        ({}, {"shared": True}, [_row(0)], NO_WINDOW),
        ({}, {"session": None}, [_row(0)], NO_WINDOW),
        ({}, {"started": "2026-11-14T23:00:00.000Z"}, [_row(0), _row(1)], NO_WINDOW),
    ],
)
def test_a_merge_without_full_metering_leaves_the_ratio_unknown(
    run: dict[str, object], attempt: dict[str, object], usage: list[HubRow], reason: str
) -> None:
    second = cast("Attempt", {**_attempt("b"), **attempt})
    data = _capture([_run("a", 1), _run("b", 2, 3, **run)], [_attempt("a"), second])
    result = report(data, usage)
    assert (result["merged_prs"], result["measured_prs"]) == (3, 1)
    assert result["tokens_per_merged_pr"] is None
    assert (result["tokens"], result["tokens_per_measured_pr"]) == (3350, 3350)
    assert result["unmeasured"] == [reason]


def test_a_pr_that_another_task_class_shares_is_not_measured() -> None:
    capture = _capture(
        [_run("a", 1), _run("b", 2), _run("loop", 2, task_class="loop")],
        [_attempt("a"), _attempt("b"), _attempt("loop")],
    )
    result = report(capture, [_row(0), _row(1)])
    assert (result["merged_prs"], result["measured_prs"], result["tokens"]) == (2, 1, 3350)
    assert result["unmeasured"] == ["a thread of another task class shares the PR"]


def test_a_thread_without_an_attempt_is_not_measured() -> None:
    result = report(_capture([_run("a", 1)], []), [])
    assert (result["merged_prs"], result["measured_prs"], result["tokens"]) == (1, 0, 0)
    assert result["tokens_per_measured_pr"] is None
    assert result["unmeasured"] == ["a thread has no attempt that started"]


@pytest.mark.parametrize("merged", [None, "2026-12-21T23:59:59.999Z", BEFORE])
def test_a_pr_that_did_not_merge_in_the_window_does_not_count(merged: str | None) -> None:
    run = _run("a", 1)
    run["links"][0]["snapshot"]["mergedAt"] = merged
    assert report(_capture([run], [_attempt("a")]), [])["merged_prs"] == 0


def test_a_background_link_is_not_a_delivery() -> None:
    run = _run("a", 1)
    run["links"][0]["source"] = "user"
    assert report(_capture([run], [_attempt("a")]), [])["merged_prs"] == 0


@pytest.mark.parametrize("usage", [[_row(0), _row(0)], [_row(1)], [_row(-1)]])
def test_rows_of_another_capture_are_an_error(usage: list[HubRow]) -> None:
    with pytest.raises(ValueError, match="do not belong to this capture"):
        report(_capture([_run("a", 1)], [_attempt("a")]), usage)


def test_calls_ask_for_one_window_per_thread_and_session(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    second = _run("a", run_id="run-a2")
    capture = _capture(
        [_run("a", 1), second],
        [_attempt("a", 5, 6, run_id="run-a2"), _attempt("a", 1, 2), _attempt("a", started=None)],
    )
    path = tmp_path / "capture.json"
    path.write_text(json.dumps(capture), encoding="utf-8")
    assert main(["calls", str(path)]) == 0
    call = json.loads(capsys.readouterr().out)
    assert call["query"] == QUERY
    assert call["params"]["sessions"] == ["session-a"]
    assert call["params"]["starts"] == ["2026-12-23T01:00:00.000Z"]
    assert call["params"]["ends"] == ["2026-12-23T06:00:00.000Z"]


@pytest.mark.parametrize("ended", [None, "2026-12-29T01:00:00.000Z"])
def test_a_window_ends_at_the_cutoff_when_the_work_went_on(
    ended: str | None, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "capture.json"
    late = _attempt("a", session="late", started=BEFORE, ended=None)
    capture = _capture([_run("a", 1)], [_attempt("a", ended=ended), late])
    path.write_text(json.dumps(capture), encoding="utf-8")
    assert main(["calls", str(path)]) == 0
    assert json.loads(capsys.readouterr().out)["params"]["ends"] == [BEFORE]
    result = report(capture, [_row(0)])
    assert (result["measured_prs"], result["unmeasured"]) == (1, [])


def test_one_window_per_hub_provider() -> None:
    first = _attempt("a", 1, 2)
    same = _attempt("a", 5, 6, provider="claudeAgent_2")
    other = _attempt("a", 5, 6, provider="codex")
    assert len(merged_spans(_capture([_run("a", 1)], [first, same]))) == 1
    assert len(merged_spans(_capture([_run("a", 1)], [first, other]))) == 2


def test_a_shared_pr_needs_every_thread_and_every_attempt() -> None:
    runs = [_run("a", 1), _run("b", 1, ordinal=2)]
    result = report(_capture(runs, [_attempt("a"), _attempt("b")]), [_row(0), _row(1)])
    assert (result["merged_prs"], result["measured_prs"]) == (1, 0)
    attempts = [_attempt("a", 1, 2, overlaps=True), _attempt("a", 5, 6)]
    result = report(_capture([_run("a", 1)], attempts), [])
    assert (result["measured_prs"], result["unmeasured"]) == (0, [NO_WINDOW])


def test_a_later_run_and_an_agent_link_are_part_of_a_delivery() -> None:
    first, later = _run("a", 1), _run("a", run_id="run-a2", ordinal=2)
    first["links"][0]["source"] = "agent"
    attempts = [_attempt("a", 1, 2), _attempt("a", 5, 6, run_id="run-a2")]
    result = report(_capture([first, later], attempts), [_row(0)])
    assert (result["merged_prs"], result["measured_prs"]) == (1, 1)


def test_report_prints_no_private_id(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    capture, usage = tmp_path / "capture.json", tmp_path / "usage.json"
    capture.write_text(json.dumps(_capture([_run("a", 1)], [_attempt("a")])), encoding="utf-8")
    usage.write_text(json.dumps([_row(0)]), encoding="utf-8")
    assert main(["report", str(capture), str(usage)]) == 0
    printed = capsys.readouterr().out
    assert json.loads(printed)["tokens_per_merged_pr"] == 3350
    assert "session-a" not in printed
    assert "run-a" not in printed


@pytest.mark.parametrize("content", [None, "not json", "[]", '{"runs": []}'])
def test_an_unusable_input_file_exits_2(
    content: str | None, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "capture.json"
    if content is not None:
        path.write_text(content, encoding="utf-8")
    assert main(["report", str(path), str(path)]) == 2
    assert "cannot use the input" in capsys.readouterr().err


def test_the_capture_flags_a_session_that_two_threads_used() -> None:
    with closing(sqlite3.connect(":memory:")) as database:
        database.row_factory = sqlite3.Row
        database.execute("CREATE TABLE orchestration_v2_projection_runs (run_id, thread_id)")
        database.execute(
            "CREATE TABLE orchestration_v2_projection_run_attempts "
            "(run_id, attempt_id, provider, payload_json)"
        )
        rows: list[tuple[str, str, str | None, int]] = [
            ("a1", "a", "both", 1),
            ("a2", "a", "both", 5),
            ("b1", "b", "both", 3),
            ("c1", "c", "own", 1),
            ("c2", "c", "own", 5),
            ("d1", "d", None, 1),
            ("e1", "e", None, 1),
            ("f1", "f", "own", 1000),
        ]
        for run, thread, session, hour in rows:
            start = BEFORE if hour > 23 else f"2026-12-23T{hour:02}:00:00.000Z"
            payload = {"nativeThreadId": session, "startedAt": start}
            payload["completedAt"] = None if hour > 23 else f"2026-12-23T{hour + 1:02}:00:00.000Z"
            database.execute(
                "INSERT INTO orchestration_v2_projection_runs VALUES (?, ?)", (run, thread)
            )
            database.execute(
                "INSERT INTO orchestration_v2_projection_run_attempts VALUES (?, ?, ?, ?)",
                (run, f"attempt-{run}", "claudeAgent", json.dumps(payload)),
            )
        attempts = attempt_windows(database, {"a1", "a2", "c1", "c2", "d1"}, BEFORE)
    assert [row["run_id"] for row in attempts if row["shared"]] == ["a1", "a2"]
    assert not any(row["overlaps"] for row in attempts)
    assert "thread_id" not in attempts[0]
