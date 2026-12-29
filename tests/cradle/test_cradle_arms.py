"""Tests for the comparison of two arms by the cost of an accepted result (issue #8209)."""

from __future__ import annotations

import json
import sys
from typing import TYPE_CHECKING

import pytest

from scripts.cradle import __main__ as cli
from scripts.cradle.arms import Arm, Cost, Graded, Report, compare_arms, grade_runs
from scripts.cradle.grade import Grade
from scripts.cradle.record import STORE, dump, load
from scripts.cradle.sandbox import CradleError
from scripts.oneshot_cases.sandbox import SandboxError
from tests.cradle.cradle_helpers import make_record
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.cradle.record import Record
    from scripts.friction_judge.schema import JsonValue

YES = Grade(accepted=True, reason="all tests passed", outcomes={}, issues={7: True})
NO = Grade(accepted=False, reason="1 of 1 tests failed", outcomes={}, issues={7: False})
UNKNOWN = Grade(None, "the tests give no results on this host", {})
SMALL: dict[str, JsonValue] = {"CLAUDE_CODE_AUTO_COMPACT_WINDOW": "120000"}
FIXTURE = "issue-8171-ignored-validators"


def a_run(arm: str = "baseline", attempt: int = 1, **changes: JsonValue) -> Record:
    """
    Returns:
        A run of 0.1 USD, 7 fresh tokens, 3 tokens from the cache, and 1.5 seconds.
    """
    settings = {} if arm == "baseline" else SMALL
    return make_record(
        run_id=f"one-{arm}-{attempt}",
        subject=make_record()["subject"] | {"settings": settings},
        experiment={"arm": arm, "attempt": attempt},
        **changes,
    )


def with_part(record: Record, part: str, **changes: JsonValue) -> Record:
    return record | {part: record[part] | changes}


def baseline(report: Report) -> Arm:
    return report["arms"]["baseline"]


def cost_of(arm: Arm, metric: str) -> Cost:
    spend = arm["total"]["spend"]
    return spend[metric]


def both_arms() -> list[Graded]:
    return [Graded(a_run(arm, n), YES) for arm in ("baseline", "small") for n in (1, 2, 3)]


def compare_with(changed: Record, grade: Grade = YES) -> Report:
    """Put one changed run in the place of the first one.

    Returns:
        The report on it and the five others.
    """
    return compare_arms([Graded(changed, grade), *both_arms()[1:]])


def test_a_complete_comparison_divides_the_spend_by_the_accepted_results() -> None:
    runs = both_arms()
    runs[0] = Graded(with_part(a_run(), "usage", cost_usd=0.4), NO)
    report = compare_arms(runs)
    expect_equal((report["complete"], report["incomplete"], report["notes"]), (True, [], []))
    total = baseline(report)["total"]
    expect_equal((total["runs"], total["accepted"]), (3, 2))
    # 0.4 + 0.1 + 0.1 USD and 3 * (1 + 2 + 4) fresh tokens, for 2 accepted results.
    expect_equal(
        {name: (cost["total"], cost["per_accepted"]) for name, cost in total["spend"].items()},
        {
            "cost_usd": (0.6, 0.3),
            "fresh_tokens": (21, 10.5),
            "cache_read_tokens": (9, 4.5),
            "wall_seconds": (4.5, 2.25),
        },
    )
    expect_equal(report["arms"]["small"]["settings"], SMALL)


def test_each_accepted_issue_of_a_queue_is_a_result() -> None:
    two_of_three = Grade(None, "", {}, {7: True, 8: False, 9: True})
    runs = both_arms()
    runs[0] = Graded(a_run(), two_of_three._replace(accepted=False))
    runs[1] = Graded(a_run(attempt=2, status="timed_out", status_detail="why"), two_of_three)
    arm = baseline(compare_arms(runs))
    # Two issues of the first run, none of the run that did not complete, one of the third.
    expect_equal((arm["total"]["runs"], arm["total"]["accepted"]), (3, 3))
    expect_equal([run["issues"] for run in arm["runs"]][0], {"7": True, "8": False, "9": True})
    expect_equal(arm["runs"][1]["issues"], {})
    expect_equal(cost_of(arm, "cost_usd")["per_accepted"], 0.1)


@pytest.mark.parametrize(
    "status", ["failed", "timed_out", "budget_exhausted", "infrastructure_error"]
)
def test_a_run_that_did_not_complete_is_paid_for_and_not_accepted(status: str) -> None:
    report = compare_with(a_run(status=status, status_detail="why"))
    arm = baseline(report)
    expect_equal((arm["total"]["runs"], arm["total"]["accepted"]), (3, 2))
    expect_equal(cost_of(arm, "cost_usd")["per_accepted"], 0.15)
    expect_equal((arm["runs"][0]["outcome"], report["complete"]), ("not completed", True))


@pytest.mark.parametrize("status", ["timed_out", "budget_exhausted"])
def test_a_run_that_met_a_limit_gets_a_note(status: str) -> None:
    notes = compare_with(a_run(status=status, status_detail="why"))["notes"]
    expect_equal(notes, [f"one-baseline-1: {status}, and a record does not hold its limits"])


def test_an_arm_with_no_accepted_result_has_no_ratio() -> None:
    report = compare_arms([Graded(run.record, NO) for run in both_arms()])
    cost = cost_of(report["arms"]["small"], "cost_usd")
    expect_equal((cost["total"], cost["per_accepted"], report["complete"]), (0.3, None, True))


def test_a_cost_that_is_not_measured_is_not_0() -> None:
    report = compare_with(with_part(a_run(), "usage", cost_usd=None))
    expect_equal(
        cost_of(baseline(report), "cost_usd"),
        {"total": None, "per_accepted": None, "at_least": 0.2, "runs_not_measured": 1},
    )
    expect_equal(cost_of(baseline(report), "fresh_tokens")["total"], 21)
    expect_equal(report["incomplete"], ["one-baseline-1: cost_usd is not measured"])


def test_a_time_that_is_not_measured_is_not_0() -> None:
    report = compare_with(with_part(a_run(), "usage", wall_seconds=None))
    wall = cost_of(baseline(report), "wall_seconds")
    expect_equal((wall["total"], wall["at_least"]), (None, 3))


def test_tokens_that_are_partly_measured_are_a_lower_limit() -> None:
    row = a_run()["requests"][0]
    run = a_run(requests=[row, row | {"index": 1, "input_tokens": None, "cache_read_tokens": 90}])
    report = compare_with(with_part(run, "usage", input_tokens=None))
    fresh = cost_of(baseline(report), "fresh_tokens")
    # The other two runs have 7 each. This one has 7, and 6 of an unknown sum.
    expect_equal((fresh["total"], fresh["at_least"], fresh["runs_not_measured"]), (None, 27, 1))
    expect_equal(baseline(report)["runs"][0]["peak_context_tokens"], None)
    expect_equal(report["incomplete"], ["one-baseline-1: fresh_tokens is not measured"])


@pytest.mark.parametrize(
    ("run", "grade", "problem"),
    [
        (a_run(), UNKNOWN, f"not graded: {UNKNOWN.reason}"),
        (
            with_part(a_run(), "subject", harness_version=None),
            YES,
            "the harness version is unknown",
        ),
    ],
    ids=["grade", "version"],
)
def test_a_run_with_a_gap_makes_the_report_incomplete(
    run: Record, grade: Grade, problem: str
) -> None:
    report = compare_with(run, grade)
    expect_equal(report["incomplete"], [f"one-baseline-1: {problem}"])


@pytest.mark.parametrize(
    ("keep", "problems"),
    [
        (slice(0, 3), ["1 arm, and 2 are needed"]),
        (
            slice(0, 5),
            [
                "one in the arm small: 2 of 3 runs",
                "one: the arms have different numbers of runs",
            ],
        ),
    ],
    ids=["one-arm", "two-runs"],
)
def test_too_few_runs_make_the_report_incomplete(keep: slice, problems: list[str]) -> None:
    expect_equal(compare_arms(both_arms()[keep])["incomplete"], problems)


def test_a_scenario_that_one_arm_lacks_is_named() -> None:
    other = [Graded(a_run("baseline", n) | {"scenario_id": "two"}, YES) for n in (1, 2, 3)]
    other = [
        run._replace(record=run.record | {"run_id": f"two-{n}"}) for n, run in enumerate(other)
    ]
    report = compare_arms([*both_arms(), *other])
    expect_equal(
        report["incomplete"],
        ["two in the arm small: 0 of 3 runs", "two: the arms have different numbers of runs"],
    )
    scenarios = baseline(report)["scenarios"]
    expect_equal({name: part["runs"] for name, part in scenarios.items()}, {"one": 3, "two": 3})


@pytest.mark.parametrize(
    ("attempt", "problems"),
    [
        (
            20_261_228,
            [
                "one in the arm baseline: attempt 1 is not here",
                "one in the arm baseline: no attempts 4 to 20261227",
            ],
        ),
        (
            2,
            [
                "one in the arm baseline: attempt 1 is not here",
                "one in the arm baseline: two runs say attempt 2",
            ],
        ),
    ],
)
def test_a_lost_or_repeated_attempt_is_named(attempt: int, problems: list[str]) -> None:
    changed = a_run() | {"experiment": {"arm": "baseline", "attempt": attempt}}
    report = compare_with(changed | {"run_id": "other"})
    # Attempts 2 and 3 are the other two runs, so only attempt 1 is lost.
    expect_equal(report["incomplete"], problems)


@pytest.mark.parametrize(
    ("changes", "fresh", "note"),
    [
        ({"model": "claude-haiku-5-5"}, 28, "it called claude-haiku-5-5 too"),
        (
            {"http_status": 529, "input_tokens": None},
            21,
            "1 requests got no good answer, and their tokens are not counted",
        ),
    ],
    ids=["second-model", "no-answer"],
)
def test_a_request_that_can_change_the_cost_gets_a_note(
    changes: dict[str, JsonValue], fresh: int, note: str
) -> None:
    row = a_run()["requests"][0]
    report = compare_with(a_run(requests=[row, row | {"index": 1} | changes]))
    expect_equal((report["notes"], report["complete"]), ([f"one-baseline-1: {note}"], True))
    expect_equal(cost_of(baseline(report), "fresh_tokens")["total"], fresh)
    expect_equal(baseline(report)["runs"][0]["peak_context_tokens"], 8)


@pytest.mark.parametrize("status", [None, 502, 504])
def test_a_call_that_broke_off_leaves_the_tokens_unknown(status: int | None) -> None:
    row = a_run()["requests"][0]
    lost = row | {"index": 1, "http_status": status}
    report = compare_with(a_run(requests=[row, lost]))
    names = ("fresh_tokens", "cache_read_tokens")
    expect_equal(
        report["incomplete"], [f"one-baseline-1: {name} is not measured" for name in names]
    )
    expect_equal(cost_of(baseline(report), "fresh_tokens")["at_least"], 21)
    expect_equal(baseline(report)["runs"][0]["peak_context_tokens"], None)
    note = "1 requests broke off, and their tokens are unknown"
    expect_equal(report["notes"], [f"one-baseline-1: {note}"])


def test_a_run_with_no_answer_did_not_use_0_tokens() -> None:
    report = compare_with(a_run(requests=[], status="failed", status_detail="why"))
    expect_equal(cost_of(baseline(report), "fresh_tokens")["total"], None)
    expect_equal(baseline(report)["runs"][0]["peak_context_tokens"], None)


@pytest.mark.parametrize("name", ["tools", "skills"])
@pytest.mark.parametrize(("found", "count"), [(None, 0), (["Other"], 1)])
def test_runs_with_other_equipment_get_a_note(
    name: str, found: list[JsonValue] | None, count: int
) -> None:
    changes: dict[str, JsonValue] = {name: found}
    report = compare_with(with_part(a_run(), "inputs", **changes))
    expect_equal(report["notes"], [f"one: the runs differ in {name}"] * count)


def test_the_order_of_the_tools_is_not_a_difference() -> None:
    orders: list[list[JsonValue]] = [["Bash", "Read"], ["Read", "Bash"]]
    runs = [
        Graded(with_part(run.record, "inputs", tools=tools), run.grade)
        for run, tools in zip(both_arms(), orders * 3, strict=True)
    ]
    expect_equal(compare_arms(runs)["notes"], [])


def test_a_compaction_is_in_the_row_of_its_run() -> None:
    sizes: list[JsonValue] = [
        {"before_action": 0, "trigger": "auto", "tokens_before": size} for size in (87_000, None)
    ]
    report = compare_with(a_run(compactions=sizes))
    row = baseline(report)["runs"][0]
    # The context of a request is its input with both cache fields: 1 + 3 + 4.
    expect_equal(
        (row["tokens_before_compactions"], row["peak_context_tokens"]), ([87_000, None], 8)
    )
    expect_equal(report["notes"], ["one-baseline-1: the size before a compaction is unknown"])


def test_two_arms_with_the_same_settings_get_a_note() -> None:
    runs = [
        run._replace(record=with_part(run.record, "subject", settings={})) for run in both_arms()
    ]
    expect_equal(
        compare_arms(runs)["notes"],
        [f"the arm {arm} is not the only one with its settings" for arm in ("baseline", "small")],
    )


@pytest.mark.parametrize(
    ("changed", "problem"),
    [
        (a_run("baseline", 2), "a run is in the list twice"),
        (with_part(a_run(), "subject", settings=SMALL), "the settings of the arm baseline"),
        (with_part(a_run(), "subject", model="claude-sonnet-5-6"), "differ in model"),
        (with_part(a_run(), "subject", effort="low"), "differ in effort"),
        (with_part(a_run(), "subject", harness="other"), "differ in harness"),
        (with_part(a_run(), "subject", harness_version="2.1.1"), "differ in harness_version"),
        (with_part(a_run(), "subject", transport="api"), "differ in transport"),
        (with_part(a_run(), "subject", base_sha="b" * 40), "differ in the base of one"),
        (with_part(a_run(), "inputs", brief="Do more."), "differ in the brief of one"),
    ],
    ids=lambda value: value.split()[-1] if isinstance(value, str) else "",
)
def test_records_that_differ_in_more_than_the_settings_are_refused(
    changed: Record, problem: str
) -> None:
    with pytest.raises(CradleError, match=problem):
        compare_with(changed)


@pytest.mark.parametrize("error", [CradleError, SandboxError, OSError])
def test_a_run_that_cannot_be_graded_does_not_stop_the_others(error: type[Exception]) -> None:
    asked: list[str] = []

    def grader(record: Record) -> Grade:
        asked.append(record["run_id"])
        if record["run_id"].endswith("1"):
            message = "a bad diff"
            raise error(message)
        return YES

    records = [a_run(), a_run(attempt=2), a_run(attempt=3, status="failed", status_detail="why")]
    grades = [run.grade for run in grade_runs(records, grader)]
    expect_equal(asked, ["one-baseline-1", "one-baseline-2"])
    expect_equal(grades, [Grade(None, "a bad diff", {}), YES, Grade(None, "why", {})])


def write_all(folder: Path, records: list[Record]) -> list[str]:
    paths = [folder / f"{number}.json" for number in range(len(records))]
    for path, record in zip(paths, records, strict=True):
        dump(record, path)
    return [str(path) for path in paths]


@pytest.mark.parametrize(("count", "code"), [(6, 0), (5, 1)])
def test_the_command_prints_json_and_says_if_it_is_complete(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    count: int,
    code: int,
) -> None:
    real = load(STORE / "fixtures" / f"{FIXTURE}.json")
    records = [
        real
        | {"run_id": run.record["run_id"], "experiment": run.record["experiment"]}
        | {"subject": real["subject"] | {"settings": run.record["subject"]["settings"]}}
        for run in both_arms()[:count]
    ]
    monkeypatch.setattr(cli, "grade_record", lambda *_: YES)
    argv = ["compare-arms", "--venv", sys.prefix, *write_all(tmp_path, records)]
    expect_equal(cli.main(argv), code)
    printed = capsys.readouterr()
    expect_equal(json.loads(printed.out)["complete"], code == 0)
    expect_equal(printed.err.count("grading one-"), count)


def test_the_command_refuses_a_mix_before_it_grades(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(cli, "grade_record", lambda *_: pytest.fail("a record was graded"))
    paths = write_all(tmp_path, [a_run(), with_part(a_run("small"), "subject", effort="low")])
    expect_equal(cli.main(["compare-arms", *paths]), 2)
    printed = capsys.readouterr()
    expect_equal((printed.out, "grading" in printed.err), ("", False))
    expect("differ in effort" in printed.err, "the error does not name the difference")


def test_a_folder_with_no_python_is_refused_before_the_grading(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(cli, "grade_record", lambda *_: pytest.fail("a record was graded"))
    paths = write_all(tmp_path, [a_run()])
    expect_equal(cli.main(["compare-arms", "--venv", str(tmp_path), *paths]), 2)
    expect("has no bin/python" in capsys.readouterr().err, "the error does not name the problem")
