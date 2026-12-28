"""Attempts per merged pull request: the ledger read, the count, and the health line field."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest

from scripts.friction_judge import __main__ as cli
from scripts.friction_judge import cycle, queue_health
from scripts.friction_judge.attempts import count, finished_entries, read_attempts
from scripts.friction_judge.github_io import GitHub
from tests.friction_judge.test_queue_health import Completed, FakeQueue
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from collections.abc import Sequence

    from scripts.friction_judge.attempts import AttemptCounts, Attempts
    from scripts.friction_judge.github_io import Runner
    from scripts.friction_judge.schema import CommentRow, DispatcherLedger, JsonObject, JsonValue

ROOT = Path(__file__).resolve().parents[2]
NOW = datetime(2026, 12, 28, 12, 0, tzinfo=UTC)
IN_WEEK = "2026-12-27T00:00:00Z"
LEDGER: DispatcherLedger = {"issue": 8236, "state_comment": 1, "author": "owner"}
POSTED = "2026-12-26T00:00:00Z"
FENCE = "```"


def runs(*kinds: str, prefix: str = "r") -> list[JsonValue]:
    return [{"run": f"{prefix}{i}", "kind": kind} for i, kind in enumerate(kinds)]


def entry(issue: int, outcome: str = "merged", **fields: JsonValue) -> JsonObject:
    base: JsonObject = {"issue": issue, "outcome": outcome, "finished_at": IN_WEEK}
    return base | fields


def fenced(value: JsonValue) -> str:
    return f"{FENCE}json\n{json.dumps(value, indent=2)}\n{FENCE}\n"


def state(finished: JsonValue, **fields: JsonValue) -> CommentRow:
    record: JsonObject = {
        "schema": "factory-dispatcher-state/v1",
        "mode": "live",
        "finished": finished,
    }
    return comment(1, "Current state.\n\n" + fenced(record | fields))


def comment(number: int, body: str, author: str = "owner", edited: str = POSTED) -> CommentRow:
    return {
        "id": number,
        "body": body,
        "author": author,
        "createdAt": POSTED,
        "updatedAt": edited,
    }


def archive(number: int, rows: JsonValue) -> CommentRow:
    return comment(number, f"## Factory dispatcher finished history\n\n{fenced(rows)}")


def counted(*entries: JsonObject) -> AttemptCounts:
    return count(entries, NOW)


def read(comments: list[CommentRow], exit_code: int = 0) -> Attempts:
    def runner(_argv: Sequence[str]) -> Completed:
        envelope = {"Success": not exit_code, "Data": {"comments": comments}, "Error": "api down"}
        return Completed(exit_code, json.dumps(envelope))

    return read_attempts(GitHub("o", "r", cast("Runner", runner)), NOW, LEDGER)


# the count


def test_nudges_relaunches_and_abandoned_attempts_all_count() -> None:
    result = counted(
        entry(1, pr=11, attempts=runs("launch", "nudge", prefix="a")),
        entry(2, "stalled", attempts=runs("launch", "nudge", prefix="b")),
        entry(2, pr=12, attempts=runs("relaunch", prefix="c")),
        entry(3, "abandoned", attempts=runs("launch", prefix="d")),
    )
    expect_equal(result["attempts"], 6)
    expect_equal(result["merged"], 2)
    expect_equal(result["ratio"], 3.0)
    expect_equal(result["by_kind"], {"launch": 3, "nudge": 2, "relaunch": 1})
    expect_equal(result["by_issue"], {"1": 2, "2": 3, "3": 1})
    expect(not result["lower_bound"], "a fully recorded week was marked a lower bound")


def test_a_run_recorded_twice_counts_once() -> None:
    twice: list[JsonValue] = [{"run": "a", "kind": "launch"}, {"run": "a", "kind": "launch"}]
    expect_equal(counted(entry(1, attempts=twice))["attempts"], 1)


@pytest.mark.parametrize("fields", [{}, {"attempts": None}, {"attempts": []}])
def test_an_entry_without_attempts_counts_one_and_marks_a_lower_bound(
    fields: JsonObject,
) -> None:
    unrecorded = entry(1, pr=11) | fields
    result = counted(unrecorded, entry(2, pr=12, attempts=runs("launch", "nudge")))
    expect_equal(result["attempts"], 3)
    expect(result["lower_bound"], "an unrecorded entry did not mark the lower bound")


def test_a_list_without_a_first_run_marks_a_lower_bound() -> None:
    result = counted(entry(1, pr=11, attempts=runs("nudge")))
    expect_equal((result["attempts"], result["lower_bound"]), (1, True))
    for first in ("launch", "relaunch"):
        whole = counted(entry(1, pr=11, attempts=runs(first, "nudge")))
        expect_equal((whole["attempts"], whole["lower_bound"]), (2, False))


def test_two_issues_on_one_pull_request_are_one_merge() -> None:
    first = entry(1, pr=11, attempts=runs("launch", prefix="a"))
    second = entry(2, pr=11, attempts=runs("launch", prefix="b"))
    expect_equal(counted(first, second)["merged"], 1)


def test_merges_without_a_pull_request_number_count_per_issue() -> None:
    result = counted(entry(1, attempts=runs("launch")), entry(2, attempts=runs("launch")))
    expect_equal((result["merged"], result["lower_bound"]), (2, True))


def test_one_merge_without_a_pull_request_number_marks_a_lower_bound() -> None:
    known = entry(1, pr=11, attempts=runs("launch", prefix="a"))
    unknown = entry(2, attempts=runs("launch", prefix="b"))
    expect(counted(unknown, known)["lower_bound"], "the later merge cleared the marker")
    expect(counted(known, unknown)["lower_bound"], "the merge without a number is not marked")


@pytest.mark.parametrize(
    ("moment", "attempts"),
    [
        ("2026-12-21T12:00:00Z", 1),
        ("2026-12-21T11:59:59Z", 0),
        ("2026-12-28T12:00:00Z", 1),
        ("2026-12-28T12:00:01Z", 0),
        ("2026-12-27T00:00:00", 1),
    ],
)
def test_only_the_last_seven_days_count(moment: str, attempts: int) -> None:
    result = counted(entry(1, finished_at=moment, attempts=runs("launch")))
    expect_equal(result["attempts"], attempts)


def test_an_old_abandon_uses_its_abandon_time() -> None:
    old: JsonObject = {"issue": 1, "outcome": "abandoned", "abandoned_at": IN_WEEK}
    expect_equal(counted(old)["by_issue"], {"1": 1})


def test_an_entry_with_no_end_time_is_reported_and_not_counted() -> None:
    result = counted({"issue": 1, "outcome": "merged"})
    expect_equal((result["undated"], result["attempts"], result["merged"]), (1, 0, 0))


# the field


def test_the_field_prints_the_ratio_and_both_counts() -> None:
    kinds = runs("launch", "nudge", "nudge")
    result = read([state([entry(1, pr=11, attempts=kinds), entry(2, pr=12, attempts=kinds[:2])])])
    expect_equal(result.text, "attempts_per_merged_pr=2.5(5/2)")
    expect_equal(result.error, None)


def test_the_field_marks_a_lower_bound() -> None:
    expect_equal(read([state([entry(1, pr=11)])]).text, "attempts_per_merged_pr=>=1.0(>=1/1)")


def test_a_week_with_no_merge_has_no_ratio() -> None:
    rows: JsonValue = [entry(1, "abandoned", attempts=runs("launch", "nudge"))]
    expect_equal(read([state(rows)]).text, "attempts_per_merged_pr=n/a(2/0)")


def test_the_field_shows_the_entries_that_no_week_counts() -> None:
    legacy: JsonObject = {"issue": 1, "outcome": "merged"}
    expect_equal(read([state([legacy])]).text, "attempts_per_merged_pr=n/a(0/0,undated=1)")
    rows: JsonValue = [legacy, legacy | {"issue": 2}, entry(3, pr=13, attempts=runs("launch"))]
    expect_equal(read([state(rows)]).text, "attempts_per_merged_pr=1.0(1/1,undated=2)")


# the ledger


def test_archived_entries_count_and_a_repeated_copy_counts_once() -> None:
    moved = entry(1, pr=11, attempts=runs("launch"))
    comments = [state([moved]), archive(2, [moved, entry(2, pr=12)]), archive(3, [entry(3)])]
    expect_equal([row["issue"] for row in finished_entries(comments, LEDGER)], [1, 2, 3])


def test_an_edited_state_comment_with_the_archive_heading_is_no_archive() -> None:
    current = state([entry(1, pr=11, attempts=runs("launch"))])
    current["body"] = f"## Factory dispatcher finished history\n\n{current['body']}"
    current["updatedAt"] = IN_WEEK
    expect_equal(read([current]).text, "attempts_per_merged_pr=1.0(1/1)")


def test_a_comment_that_is_no_archive_is_ignored() -> None:
    near_miss = "I checked the Factory dispatcher finished history today."
    comments = [state([]), comment(2, "Cutover note.", author="someone"), comment(3, near_miss)]
    expect_equal(finished_entries(comments, LEDGER), [])


def test_windows_line_ends_parse() -> None:
    row = state([entry(1, pr=11, attempts=runs("launch"))])
    row["body"] = row["body"].replace("\n", "\r\n")
    expect_equal(read([row]).text, "attempts_per_merged_pr=1.0(1/1)")


@pytest.mark.parametrize(
    ("comments", "cause"),
    [
        ([], "state comment 1 is missing"),
        ([state([], mode="observe-only")], "is observe-only"),
        ([state([], schema="other/v1")], "does not hold factory-dispatcher-state/v1"),
        ([state("none")], "is not a list of objects"),
        ([state([7])], "is not a list of objects"),
        ([state([], mode="live") | {"author": "someone"}], "was not written by owner"),
        ([comment(1, "no block")], "has no fenced json block"),
        ([comment(1, f"{FENCE}json\n{{oops\n{FENCE}\n")], "holds invalid JSON"),
        ([comment(1, fenced([]))], "does not hold factory-dispatcher-state/v1"),
        ([state([entry(1, finished_at="soon")])], "has the end time 'soon'"),
        ([state([entry(1, finished_at=5)])], "has the end time 5"),
        ([state([{"outcome": "merged", "finished_at": IN_WEEK}])], "needs an issue number"),
        ([state([{"issue": "1", "outcome": "merged"}])], "needs an issue number"),
        ([state([{"issue": 1, "finished_at": IN_WEEK}])], "needs an issue number"),
        ([state([{}])], "needs an issue number"),
        ([state([entry(1, "done")])], "needs an issue number"),
        ([state([entry(1, pr="#11")])], "needs an issue number"),
        ([state([]), archive(2, [entry(1, "done")])], "needs an issue number"),
        ([state([entry(1, attempts=3)])], "is not a list of objects"),
        ([state([entry(1, attempts=[{"kind": "nudge"}])])], "without a run and a kind"),
        ([state([entry(1, attempts=[{"run": "", "kind": "nudge"}])])], "without a run and a kind"),
        ([state([entry(1, attempts=[{"run": "a", "kind": "grant"}])])], "without a run and a kind"),
        ([state([entry(1, attempts=[{"run": "a", "kind": []}])])], "without a run and a kind"),
        ([state([]), archive(2, []) | {"author": "someone"}], "comment 2 was not written by"),
        ([state([]), archive(2, []) | {"updatedAt": IN_WEEK}], "comment 2 was edited"),
        ([state([]), archive(2, {"issue": 1})], "comment 2 is not a list of objects"),
    ],
)
def test_a_ledger_that_cannot_be_used_is_unavailable_and_never_zero(
    comments: list[CommentRow], cause: str
) -> None:
    result = read(comments)
    expect_equal(result.text, "attempts_per_merged_pr=unavailable")
    expect_equal(result.counts, None)
    expect(cause in str(result.error), f"the error misses {cause!r}: {result.error}")


def test_a_failed_ledger_read_is_unavailable() -> None:
    result = read([], exit_code=3)
    expect_equal(result.text, "attempts_per_merged_pr=unavailable")
    expect("api down" in str(result.error), str(result.error))


def test_a_config_without_a_ledger_is_unavailable() -> None:
    result = read_attempts(FakeQueue().github(), NOW, None)
    expect_equal(result.text, "attempts_per_merged_pr=unavailable")
    expect("dispatcher_ledger" in str(result.error), str(result.error))


# the report and the definition


def test_the_health_line_ends_with_the_field_and_the_json_holds_the_counts() -> None:
    queue = FakeQueue()
    queue.comments = [state([entry(1, pr=11, attempts=runs("launch", "nudge"))])]
    result = queue_health.report(queue.github(), NOW, dispatcher_ledger=LEDGER)
    line = result["health_line"]
    expect(line.endswith(" attempts_per_merged_pr=2.0(2/1)"), line)
    expect_equal(result["attempts"]["by_issue"] if result["attempts"] else None, {"1": 2})
    expect_equal(result["attempts_error"], None)


def test_the_queue_command_reads_the_configured_ledger(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    ledger = cycle.load_config(cycle.DEFAULT_CONFIG)["dispatcher_ledger"]
    ended = datetime.now(UTC).isoformat()
    row = state([entry(1, pr=11, finished_at=ended, attempts=runs("launch", "nudge"))])
    queue = FakeQueue()
    queue.comments = [row | {"id": ledger["state_comment"], "author": ledger["author"]}]
    monkeypatch.setattr(cli, "GitHub", lambda _owner, _repo, **_kw: queue.github())
    expect_equal(cli.main(["queue"]), 0)
    line = json.loads(capsys.readouterr().out)["health_line"]
    expect(line.endswith(" attempts_per_merged_pr=2.0(2/1)"), line)
    [asked] = [call for call in queue.calls if call[1].endswith("get_issue_comments.py")]
    expect_equal(asked[asked.index("--issue") + 1], str(ledger["issue"]))


@pytest.mark.parametrize(
    "ledger", [{"issue": 8236}, [], "x", {"issue": "1", "state_comment": 2, "author": "a"}]
)
def test_a_partial_ledger_config_is_a_config_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], ledger: JsonValue
) -> None:
    config = json.loads(cycle.DEFAULT_CONFIG.read_text(encoding="utf-8"))
    path = tmp_path / "config.json"
    path.write_text(json.dumps(config | {"dispatcher_ledger": ledger}), encoding="utf-8")
    expect_equal(cli.main(["--config", str(path), "queue"]), 2)
    expect("dispatcher_ledger needs" in capsys.readouterr().err, "stderr misses the config key")


def test_the_config_names_the_ledger_that_the_dispatcher_writes() -> None:
    ledger = cycle.load_config(cycle.DEFAULT_CONFIG).get("dispatcher_ledger")
    readme = (ROOT / ".project-toolkit/factory/dispatcher/README.md").read_text(encoding="utf-8")
    expect(ledger is not None, "config.json names no dispatcher_ledger")
    if ledger:
        expect(f"State comment `{ledger['state_comment']}`" in readme, "another state comment")
        expect(f"/issues/{ledger['issue']})" in readme, "another ledger issue")
        expect(f"Require `{ledger['author']}` as author" in readme, "another ledger author")


def test_the_finished_entry_in_the_dispatcher_contract_is_counted() -> None:
    """The documented entry and this reader use the same field names."""
    path = ROOT / ".project-toolkit/factory/dispatcher/dispatcher.md"
    text = path.read_text(encoding="utf-8")
    example = text.split("A finished entry, with the fields", 1)[1].split("```json\n", 1)[1]
    documented = cast("JsonObject", json.loads(example.split("```", 1)[0]))
    rows = cast("list[JsonObject]", documented["attempts"])
    documented["attempts"] = [row | {"run": f"r{i}"} for i, row in enumerate(rows)]
    result = counted(documented)
    expect_equal((result["attempts"], result["merged"], result["undated"]), (2, 1, 0))
    expect(not result["lower_bound"], "the documented entry reads as unrecorded")


def test_the_dispatcher_defines_every_kind_and_copies_the_list() -> None:
    path = ROOT / ".project-toolkit/factory/dispatcher/dispatcher.md"
    text = path.read_text(encoding="utf-8")
    section = text.split("## Attempts per merged PR\n", 1)[1].split("\n## ", 1)[0]
    flat = " ".join(section.split())
    for phrase in (
        "- `launch`: the first started run",
        "- `relaunch`: the first started run",
        "- `nudge`: each later started run",
        "A never-started run is not an attempt.",
        "Add each run ID once",
        "A [merge train](#merge-train) grant is not an attempt",
        "first add each missing run that counts as an attempt, so never a grant.",
        "Then copy its `attempts` unchanged",
        "abandoned and stalled ones included",
        "A list with no `launch` or `relaunch` is incomplete",
    ):
        expect(phrase in flat, f"the attempt rule lost {phrase!r}")
    steps = text.split("Each cycle:\n", 1)[1].split("\n## ", 1)[0]
    expect("(#attempts-per-merged-pr)" in steps, "no cycle step applies the attempt rule")
