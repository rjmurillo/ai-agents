"""A resumed session file repeats the calls of the session it continues: count each call once."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from scripts.friction_judge import transcripts
from tests.lib.expectations import expect_equal

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.friction_judge.findings import Finding
    from scripts.friction_judge.schema import JsonObject

START, END = "2026-12-11T00:00:00", "2026-12-18T00:00:00"
BOOM = "boom happened"


def _call(use_id: str, stamp: str, error: str | None = BOOM) -> list[JsonObject]:
    call: JsonObject = {
        "type": "tool_use",
        "id": use_id,
        "name": "Read",
        "input": {"file_path": "x"},
    }
    result: JsonObject = {
        "type": "tool_result",
        "tool_use_id": use_id,
        "is_error": error is not None,
        "content": error or "ok",
    }
    return [
        {
            "type": "assistant",
            "timestamp": stamp,
            "message": {"id": f"m-{use_id}", "content": [call]},
        },
        {"type": "user", "timestamp": stamp, "message": {"content": [result]}},
    ]


def _write(root: Path, name: str, *calls: list[JsonObject]) -> Path:
    path = root / f"{name}.jsonl"
    lines = [json.dumps(record) for call in calls for record in call]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def _findings(files: list[Path], min_sessions: int = 1) -> tuple[list[Finding], int]:
    return transcripts.tool_failure_findings(files, START, END, min_sessions, 1)


def _counts(finding: Finding) -> tuple[float, float, float]:
    counts = finding.counts
    return counts["failed_runs"], counts["failed_tool_calls"], counts["total_runs"]


def _copy(call: list[JsonObject], source: str, stamp: str | None = None) -> list[JsonObject]:
    """The records a resumed session writes for a call that session ``source`` made."""
    copied: list[JsonObject] = [
        {**record, "forkedFrom": {"sessionId": source, "messageUuid": "x"}} for record in call
    ]
    return [{**record, "timestamp": stamp} for record in copied] if stamp else copied


def test_one_failed_call_copied_into_resumed_files_counts_once(tmp_path: Path) -> None:
    failed = _call("u1", "2026-12-12T00:00:00.000Z")
    files = [_write(tmp_path, "s0", failed)]
    files += [
        _write(
            tmp_path,
            f"s{n}",
            _copy(failed, "s0"),
            _call(f"ok{n}", f"2026-12-12T0{n}:30:00.000Z", None),
        )
        for n in range(1, 4)
    ]
    [finding], read = _findings(files)
    expect_equal(read, 4)
    expect_equal(_counts(finding), (1, 1, 4))
    expect_equal(finding.ids, ["s0"])


def test_a_copied_failure_does_not_reach_the_session_minimum(tmp_path: Path) -> None:
    failed = _call("u1", "2026-12-12T00:00:00.000Z")
    files = [_write(tmp_path, "s0", failed)]
    files += [_write(tmp_path, f"s{n}", _copy(failed, "s0")) for n in range(1, 4)]
    expect_equal(_findings(files, min_sessions=2)[0], [])


@pytest.mark.parametrize(("original", "resumed"), [("a", "z"), ("z", "a")])
def test_each_session_keeps_the_failure_it_made(
    tmp_path: Path, original: str, resumed: str
) -> None:
    first = _call("u1", "2026-12-12T00:00:00.000Z")
    second = _call("u2", "2026-12-12T01:00:00.000Z")
    files = sorted(
        [
            _write(tmp_path, original, first),
            _write(tmp_path, resumed, _copy(first, original), second),
        ]
    )
    [finding], _ = _findings(files)
    expect_equal(_counts(finding), (2, 2, 2))
    expect_equal(sorted(finding.ids), sorted([original, resumed]))


def test_forks_that_end_before_their_source_take_no_credit(tmp_path: Path) -> None:
    calls = [_call(f"u{n}", f"2026-12-12T0{n}:00:00.000Z") for n in range(5)]
    files = [
        _write(tmp_path, "fork1", _copy(calls[0], "source")),
        _write(tmp_path, "fork2", *[_copy(call, "source") for call in calls[:2]]),
        _write(tmp_path, "source", *calls),
    ]
    [finding], _ = _findings(files)
    expect_equal(_counts(finding), (1, 5, 1))
    expect_equal(finding.ids, ["source"])


def test_a_file_with_only_copied_records_is_not_a_run(tmp_path: Path) -> None:
    failed = _call("u1", "2026-12-12T00:00:00.000Z")
    files = [_write(tmp_path, "s0", failed), _write(tmp_path, "s1", _copy(failed, "s0"))]
    [finding], read = _findings(files)
    expect_equal(read, 1)
    expect_equal(_counts(finding), (1, 1, 1))


def test_a_copy_with_a_later_stamp_does_not_move_an_old_failure_into_the_window(
    tmp_path: Path,
) -> None:
    old = _call("u1", "2026-12-10T23:50:00.000Z")
    files = [
        _write(tmp_path, "old", old),
        _write(tmp_path, "resumed", _copy(old, "old", "2026-12-11T00:10:00.000Z")),
    ]
    expect_equal(_findings(files), ([], 0))


def test_a_copied_call_pairs_with_the_result_the_resumed_session_got(tmp_path: Path) -> None:
    call, result = _call("u1", "2026-12-12T00:00:00.000Z")
    files = [
        _write(tmp_path, "s0", [call]),
        _write(tmp_path, "s1", _copy([call], "s0"), [result]),
    ]
    [finding], _ = _findings(files)
    expect_equal(_counts(finding), (1, 1, 2))
    expect_equal(finding.ids, ["s1"])


def test_distinct_calls_with_the_same_error_all_count(tmp_path: Path) -> None:
    files = [
        _write(tmp_path, f"s{n}", _call(f"u{n}", f"2026-12-12T0{n}:00:00.000Z")) for n in range(3)
    ]
    [finding], _ = _findings(files)
    expect_equal(_counts(finding), (3, 3, 3))
