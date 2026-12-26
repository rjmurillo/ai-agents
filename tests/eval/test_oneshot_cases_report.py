"""Tests for the selection and the report of one-shot cases (issue #8331)."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from scripts.oneshot_cases import report, rules
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from scripts.oneshot_cases.rules import Record


def corpus_row(case_id: str, pr: int, **extra: str) -> Record:
    row = {"id": case_id, "pr": pr, "status": "ready", "split": rules.split_of(pr)}
    return {**row, "grader": "g", "defect_class": "logic-error", "hidden": {}, **extra}


def run_row(case_id: str, verdict: str, **extra: str | None) -> Record:
    row = {"id": case_id, "model": report.ADMITTING_MODEL, "attempt": 1, "grader": "g"}
    return {**row, "verdict": verdict, "cost_usd": 2.0, "wall_seconds": 10, **extra}


CORPUS = [
    corpus_row("a", 1),
    corpus_row("b", 1),
    corpus_row("c", 8000, defect_class="security"),
    corpus_row("d", 8001, status="too-few-fair-tests"),
]


@pytest.mark.parametrize(("per_pr", "expected"), [(1, [1, 8000]), (2, [1, 1, 8000])])
def test_selection_caps_cases_per_pull_request(per_pr: int, expected: list[int]) -> None:
    picked = report.select_cases(CORPUS, None, per_pr)
    expect_equal(sorted(row["pr"] for row in picked), expected)


def test_selection_by_split_and_by_id() -> None:
    expect_equal([r["id"] for r in report.select_cases(CORPUS, "heldout", 1)], ["c"])
    expect_equal([r["id"] for r in report.select_cases(CORPUS, None, 1, ["a", "d"])], ["a"])


def test_only_a_miss_by_the_admitting_model_counts() -> None:
    runs = {
        "x": [run_row("a", rules.SAME_DEFECT), run_row("c", rules.ONE_SHOT)],
        "y": [run_row("c", rules.SAME_DEFECT, model="other")],
    }
    got = report.summarize(CORPUS, runs, {})
    expect_equal((got["admitted"], got["discarded"]), (["a"], {rules.ONE_SHOT: ["c"]}))
    expect_equal(got["ready_not_run"], 1)
    expect_equal(got["screens"], {"ready": 3, "too-few-fair-tests": 1})


def test_every_kind_of_failure_is_counted_apart_from_the_admitted() -> None:
    corpus = [*CORPUS, corpus_row("e", 2)]
    rows = [run_row("a", rules.SAME_DEFECT), run_row("b", rules.OTHER_FAILURE)]
    rows += [run_row("e", rules.UNRELATED)]
    got = report.summarize(corpus, {"x": [*rows, run_row("c", rules.NO_RESULT)]}, {})
    expect_equal((got["admitted_count"], got["failed_in_any_way"]), (1, len(rows)))


def test_a_case_that_rests_on_a_shared_failure_line_is_named() -> None:
    lines = [["x"], ["x"], ["x", "own"], ["two"], ["two", "two"]]
    rows = [
        {**corpus_row(f"c{pr}", pr), "hidden": dict(enumerate(digests))}
        for pr, digests in enumerate(lines)
    ]
    runs = {"x": [run_row(row["id"], rules.SAME_DEFECT) for row in rows]}
    expect_equal(report.summarize(rows, runs, {})["admitted_on_a_shared_line"], ["c0", "c1"])


MISS, NONE, SOLVED = rules.SAME_DEFECT, rules.NO_RESULT, rules.ONE_SHOT


@pytest.mark.parametrize(
    ("ran", "told"),
    [
        ([(1, MISS, "g"), (2, SOLVED, "g")], {SOLVED: 1}),
        ([(1, MISS, "h"), (2, SOLVED, "h")], {}),
        ([(1, MISS, "g"), (2, NONE, "g"), (1, MISS, "g"), (2, SOLVED, "g")], {NONE: 1}),
        ([(1, NONE, "g"), (1, MISS, "g"), (2, SOLVED, "g")], {SOLVED: 1}),
        ([(2, SOLVED, "g")], {}),
    ],
)
def test_a_second_attempt_counts_only_after_the_first_one_the_report_took(
    ran: list[tuple[int, str, str]], told: dict[str, int]
) -> None:
    rows = [run_row("a", name, grader=grader) | {"attempt": n} for n, name, grader in ran]
    expect_equal(report.second_attempts(rows, {"a"}, {"a": "g"})["verdicts"], told)


def test_a_run_on_another_grader_is_ignored() -> None:
    runs = {"x": [run_row("a", rules.SAME_DEFECT, grader="old")]}
    expect_equal(report.summarize(CORPUS, runs, {})["admitted"], [])


def test_a_rerun_replaces_only_a_run_with_no_result() -> None:
    rows = [run_row("a", name) for name in (rules.NO_RESULT, rules.ONE_SHOT, rules.SAME_DEFECT)]
    expect_equal(report.one_per_case(rows, {"a": "g"})["a"]["verdict"], rules.ONE_SHOT)


def test_tables_say_no_data_for_a_class_with_no_reviewer_rate() -> None:
    runs = {"x": [run_row("a", rules.SAME_DEFECT), run_row("c", rules.ONE_SHOT)]}
    rates = {"logic-error": {"hits": 1, "n": 9, "ci95": [0.02, 0.44]}}
    text = report.render_tables(report.summarize(CORPUS, runs, rates))
    never, always = "0/1 (0%, CI 0% to 79%)", "1/1 (100%, CI 21% to 100%)"
    expect(f"| logic-error | {never} | {always} | 1/9" in text, text)
    expect(f"| security | {always} | {never} | no data |" in text, text)


def test_cost_names_runs_that_reported_none() -> None:
    cost = report.run_cost([run_row("a", rules.ONE_SHOT), run_row("b", "x", cost_usd=None)])
    told = (cost["unmeasured"], cost["cost_usd"], cost["wall_seconds_per_run"])
    expect_equal(told, (1, 2.0, 10.0))
