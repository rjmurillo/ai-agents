"""Tests for building a one-shot case (issue #8331)."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from scripts.oneshot_cases import build, grade, plan, rules
from tests.eval.oneshot_cases_support import (
    COPY,
    FIXED,
    HIDDEN,
    ONE_HIDDEN,
    SEEN,
    SOURCE,
    TESTS,
    built,
    commit,
    make_repo,
    pull_request,
    run_plain,
)
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from pathlib import Path

LEAK = "return value / 2 if value else 0"
FAILED = "assert 0"


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(grade, "run_tests", run_plain)
    return make_repo(tmp_path)


def test_a_fair_case_is_ready_with_a_frozen_grader(repo: Path, tmp_path: Path) -> None:
    case = pull_request(repo)
    row = built(repo, case, tmp_path)
    expect_equal(row["status"], "ready")
    expect_equal([key.split("::")[1] for key in row["hidden"]], ["test_empty", "test_none"])
    expect_equal((row["regression"], row["excused"], row["split"]), (1, [], "heldout"))
    expect_equal(built(repo, case, tmp_path), row)


@pytest.mark.parametrize(
    ("change", "status"),
    [
        ({"tests": ONE_HIDDEN}, "too-few-fair-tests"),
        ({"tests": SEEN}, "no-source-or-test-change"),
        ({"told": f"feat: halve\n\n{LEAK}"}, "solution-in-task-text"),
        ({"base": {"other.txt": f"  {LEAK}\n"}}, "solution-in-tree"),
    ],
)
def test_each_screen_names_what_it_drops(
    repo: Path, tmp_path: Path, change: rules.Record, status: str
) -> None:
    case = pull_request(repo, **change)
    expect_equal(built(repo, case, tmp_path)["status"], status)


def test_tests_that_came_with_an_earlier_fix_do_not_make_a_case(repo: Path, tmp_path: Path) -> None:
    case = pull_request(repo)
    later = commit(repo, {SOURCE: FIXED + "\n", TESTS: HIDDEN + "\n"}, "fix: another finding")
    row = built(repo, case._replace(fix=later), tmp_path)
    expect_equal(row["status"], "tests-of-an-earlier-fix")


def test_a_change_too_large_for_one_session_is_screened(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(build, "MAX_SOURCE_LINES", 1)
    row = built(repo, pull_request(repo), tmp_path)
    expect_equal((row["status"], row["source_lines"]), ("change-too-large", 2))


def test_a_missing_commit_is_named_not_raised(repo: Path, tmp_path: Path) -> None:
    row = built(repo, pull_request(repo)._replace(fix="0" * 40), tmp_path)
    expect_equal(row["status"], "build-error")
    expect("SandboxError" in row["error"], row["error"])


def test_a_test_that_flips_on_the_second_run_does_not_count() -> None:
    chosen = rules.Selection(["a", "b", "c"], ["d", "e"], {})
    gold = {"a": "pass", "b": "pass", "c": FAILED, "d": "pass", "e": FAILED}
    kept = build.settle(chosen, gold, {"a": FAILED, "b": rules.PASSED, "c": FAILED})
    expect_equal((kept.hidden, kept.regression), (["a"], ["d"]))
    expect_equal(dict(kept.dropped), {"unstable": 2})


@pytest.mark.parametrize(
    ("gold", "reviewed", "status"),
    [({"a": FAILED}, {}, "fix-does-not-pass"), ({"a": "pass"}, {}, "reviewed-does-not-run")],
)
def test_a_control_that_does_not_run_is_named(
    gold: dict[str, str], reviewed: dict[str, str], status: str
) -> None:
    shown = rules.Shown("", {}, frozenset(), "")
    expect_equal(build.judge_controls(shown, {}, gold, reviewed)[0], status)


def test_prompt_names_one_copy_and_never_the_fix(repo: Path) -> None:
    made = plan.make_plan(repo, pull_request(repo))
    if made is None:
        pytest.fail("the case has no plan")
    expect_equal(made.source, {SOURCE: (COPY,)})
    prompt = plan.render_prompt(repo, made)
    expect("feat: halve a value" in prompt and f"- {SOURCE}" in prompt, prompt)
    expect(COPY not in prompt and "empty values" not in prompt, prompt)


def test_candidates_group_by_fix_and_need_a_merged_source_finding() -> None:
    row = {"pr": 1, "commit": "c", "merge_base": "b", "merged": True, "path": SOURCE}
    rows = [
        {**row, "id": "R2", "fix": "f", "defect_class": "security"},
        {**row, "id": "R1", "fix": "f", "defect_class": None},
        {**row, "id": "R3", "fix": "g", "merged": False},
        {**row, "id": "R4", "fix": "h", "path": TESTS},
    ]
    only = plan.Candidate(1, "c", "b", "f", ("R1", "R2"), ("security",))
    expect_equal(plan.load_candidates(rows), [only])
