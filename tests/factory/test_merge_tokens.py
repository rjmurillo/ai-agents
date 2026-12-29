"""Tokens per merged PR count only the merges whose whole traffic was measured."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, cast

import pytest

from scripts.factory.merge_tokens import main, report
from scripts.factory.router_hub import QUERY

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.factory.router_types import Attempt, Capture, HubRow, Run

SINCE = "2026-12-22T00:00:00.000Z"
BEFORE = "2026-12-29T00:00:00.000Z"
MERGED = "2026-12-23T12:00:00.000Z"


def _run(name: str, *prs: int, **changes: object) -> Run:
    links = [
        {"number": pr, "source": "created", "linkedAt": MERGED, "snapshot": {"mergedAt": MERGED}}
        for pr in prs
    ]
    run = {"thread_id": name, "run_id": f"run-{name}", "task_class": "worker", "links": links}
    return cast("Run", {**run, **changes})


def _attempt(name: str, first: int = 1, last: int = 2, **changes: object) -> Attempt:
    attempt = {
        "run_id": f"run-{name}",
        "attempt_id": f"attempt-{name}",
        "provider": "claudeAgent",
        "session": f"session-{name}",
        "started": f"2026-12-23T{first:02}:00:00.000Z",
        "ended": f"2026-12-23T{last:02}:00:00.000Z",
        "overlaps": False,
    }
    return cast("Attempt", {**attempt, **changes})


def _capture(runs: list[Run], attempts: list[Attempt], earlier: tuple[str, ...] = ()) -> Capture:
    timings = [{"thread_id": name, "run_id": f"old-{name}"} for name in earlier]
    capture = {"since": SINCE, "before": BEFORE, "project_id": "example", "runs": runs}
    return cast("Capture", {**capture, "attempts": attempts, "earlier_runs": timings})


def _row(index: int, *, files: int = 2) -> HubRow:
    return (index, 2, files, 100, 50, 3000, 200, 40, 0, ["example"], ["high"])


def test_a_full_window_divides_every_token_by_every_merge() -> None:
    capture = _capture(
        [_run("a", 1, 2), _run("b", 3), _run("idle"), _run("judge", 9, task_class="judge")],
        [_attempt("a"), _attempt("b"), _attempt("idle"), _attempt("judge")],
    )
    result = report(capture, [_row(0), _row(1)])
    assert (result["merged_prs"], result["measured_prs"]) == (3, 3)
    assert result["tokens"] == 6700, "reasoning tokens are part of the output tokens"
    assert result["cache_read_tokens"] == 6000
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
    ("capture", "usage", "reason"),
    [
        ({}, [_row(0)], "the hub has no request for a session"),
        ({}, [_row(0), _row(1, files=1)], "the hub holds a request twice"),
        ({"earlier": ("b",)}, [_row(0), _row(1)], "it has runs before the window"),
        (
            {"changes": {"overlaps": True}},
            [_row(0)],
            "a session has no window that can join to the hub",
        ),
        (
            {"changes": {"session": None}},
            [_row(0)],
            "a session has no window that can join to the hub",
        ),
    ],
)
def test_a_merge_without_full_metering_leaves_the_ratio_unknown(
    capture: dict[str, object], usage: list[HubRow], reason: str
) -> None:
    changes = cast("dict[str, object]", capture.get("changes", {}))
    earlier = cast("tuple[str, ...]", capture.get("earlier", ()))
    second = cast("Attempt", {**_attempt("b"), **changes})
    data = _capture([_run("a", 1), _run("b", 2, 3)], [_attempt("a"), second], earlier)
    result = report(data, usage)
    assert (result["merged_prs"], result["measured_prs"]) == (3, 1)
    assert result["tokens_per_merged_pr"] is None
    assert (result["tokens"], result["tokens_per_measured_pr"]) == (3350, 3350)
    assert result["unmeasured"] == [reason]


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


def test_an_open_attempt_ends_at_the_cutoff(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "capture.json"
    capture = _capture([_run("a", 1)], [_attempt("a", ended=None)])
    path.write_text(json.dumps(capture), encoding="utf-8")
    assert main(["calls", str(path)]) == 0
    assert json.loads(capsys.readouterr().out)["params"]["ends"] == [BEFORE]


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
