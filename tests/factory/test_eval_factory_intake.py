"""The factory-intake eval runner on its committed snapshot."""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest

from scripts.eval import eval_factory_intake as runner
from tests.factory.factory_helpers import CONFIG, check_equal, check_flag, issue

if TYPE_CHECKING:
    from scripts.factory.loop_core import Json, JsonObject

SNAPSHOT = (
    Path(__file__).resolve().parents[2] / "evals/factory-intake/fixtures/snapshot-2026-12-18.json"
)
NEEDS_FORMAT_FIELDS = [
    "## Evidence: failed_runs (or sessions, scored_sessions)",
    "## Measured cost: a line with a known unit",
]
AFTER_COUNTS = {
    "untrusted": 0,
    "shipped": 0,
    "attempted": 0,
    "blocked": 0,
    "unmeasured": 0,
    "needs_format": 9,
    "below_threshold": 4,
    "outside_cause": 0,
    "ready": 5,
    "total": 18,
}


def _result(capsys: pytest.CaptureFixture[str]) -> JsonObject:
    check_equal(runner.main(["--snapshot", str(SNAPSHOT), "--format", "json"]), 0, "exit code")
    return cast("JsonObject", json.loads(capsys.readouterr().out))


def _row(result: JsonObject, number: int) -> JsonObject:
    return cast("JsonObject", cast("JsonObject", result["issues"])[str(number)])


def test_the_counts_after_the_change(capsys: pytest.CaptureFixture[str]) -> None:
    check_equal(_result(capsys)["counts"], AFTER_COUNTS, "counts")


def test_no_status_comes_from_a_comment(capsys: pytest.CaptureFixture[str]) -> None:
    check_equal(_result(capsys)["comment_derived_states"], 0, "comment derived")


def test_8186_is_ready_by_rate_at_seven_of_seven(capsys: pytest.CaptureFixture[str]) -> None:
    row = _row(_result(capsys), 8186)
    check_equal(
        [row["status"], row["gate_path"], row["failed_runs"], row["total_runs"]],
        ["ready", "rate", 7, 7],
        "8186",
    )


def test_8189_stays_below_threshold_with_no_total(capsys: pytest.CaptureFixture[str]) -> None:
    row = _row(_result(capsys), 8189)
    check_equal(
        [row["status"], row["failed_runs"], row["total_runs"], row["gate_path"]],
        ["below_threshold", 7, None, None],
        "8189",
    )


@pytest.mark.parametrize("number", [8181, 8182, 8183, 8187])
def test_the_comment_attempted_issues_fall_back_to_their_body_status(
    capsys: pytest.CaptureFixture[str], number: int
) -> None:
    row = _row(_result(capsys), number)
    check_equal([row["status"], row["gate_path"]], ["ready", "count"], str(number))


@pytest.mark.parametrize("number", [8198, *range(8200, 8208)])
def test_the_malformed_issues_need_format_with_named_fields(
    capsys: pytest.CaptureFixture[str], number: int
) -> None:
    row = _row(_result(capsys), number)
    check_equal(
        [row["status"], row["missing_fields"]], ["needs_format", NEEDS_FORMAT_FIELDS], "row"
    )


def test_the_human_format_lists_every_issue(capsys: pytest.CaptureFixture[str]) -> None:
    check_equal(runner.main(["--snapshot", str(SNAPSHOT)]), 0, "exit code")
    lines = capsys.readouterr().out.splitlines()
    check_equal(len(lines), 1 + 18 + 1, "lines")
    check_equal(lines[-1], "comment_derived_states: 0", "last line")


def test_an_unreadable_snapshot_exits_two(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    check_equal(runner.main(["--snapshot", str(tmp_path / "missing.json")]), 2, "missing")
    broken = tmp_path / "broken.json"
    broken.write_text("{", encoding="utf-8")
    check_equal(runner.main(["--snapshot", str(broken)]), 2, "broken")
    check_flag("cannot read the snapshot" in capsys.readouterr().err, "message", expected=True)


def _snapshot_with_label(name: str) -> JsonObject:
    labels = cast("Json", [{"name": name}])
    labeled = issue(1, "Failed runs: 20\nRetries: 1", labels=labels)
    return cast("JsonObject", {"issues": [labeled], "comments_by_issue": {}})


def _status_of_one(result: JsonObject) -> Json:
    rows = cast("dict[str, JsonObject]", result["issues"])
    return rows["1"]["status"]


def _config_with_attempted(label: str) -> JsonObject:
    config = dict(CONFIG)
    config["state_labels"] = {**CONFIG["state_labels"], "attempted": label}
    return cast("JsonObject", config)


def test_the_attempted_label_comes_from_the_config() -> None:
    config = _config_with_attempted("loop:tried")
    snapshot = _snapshot_with_label("loop:tried")
    result = runner.summarize(snapshot, config)
    check_equal(result["comment_derived_states"], 0, "label from the config is not derived")
    check_equal(_status_of_one(result), "attempted", "status")


def test_the_default_label_is_not_attempted_when_the_config_renames_it() -> None:
    config = _config_with_attempted("loop:tried")
    result = runner.summarize(_snapshot_with_label(CONFIG["state_labels"]["attempted"]), config)
    check_equal(_status_of_one(result), "ready", "status")
