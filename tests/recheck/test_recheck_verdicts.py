"""What a merge gets when its checks disagree, or when a check changed after it."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from scripts.ci import post_merge_recheck as command
from scripts.recheck import check
from scripts.recheck.steps import StepResult
from tests.lib.expectations import expect, expect_equal
from tests.recheck.small_repo import COUNTER, LOSSY, RESTART, judged, suite

if TYPE_CHECKING:
    from scripts.recheck.rows import RawDefinition
    from tests.recheck.small_repo import Repo

#: The restart check without the step that shows a lost count.
SOFT: RawDefinition = RESTART | {"steps": RESTART["steps"][:1]}


def test_a_break_does_not_hide_the_other_failures() -> None:
    names = {"a": "SyntaxError", "b": "No module named 'x'", "c": "exit 1"}
    first, second, third = (StepResult(name, (text,), 0.0) for name, text in names.items())
    found = check.judge(
        [first, second, third],
        {"a": False, "b": False},
        lambda: [first, second, third],
        "0" * 40,
        (),
    )
    expect_equal(found["verdict"], "fail")
    expect(all(text in found["evidence"] for text in names.values()), repr(found["evidence"]))


class TestOldCheck:
    @staticmethod
    @pytest.mark.parametrize(
        ("code", "verdicts", "verdict", "exit_code"),
        [
            (LOSSY, ["pass", "fail"], "needs-person", command.EXIT_FAILED),
            (COUNTER + "#\n", ["pass", "pass"], "pass", command.EXIT_OK),
        ],
    )
    def test_a_check_that_a_later_merge_softened_still_runs(
        repo: Repo, code: str, verdicts: list[str], verdict: str, exit_code: int
    ) -> None:
        merge = repo.commit({"app/job.py": code})
        repo.commit(suite(SOFT))
        row = judged(repo, merge)
        expect_equal([item["verdict"] for item in row["checks"]], verdicts)
        expect_equal([item["id"] for item in row["checks"]], ["restart", "restart (old)"])
        expect("changed after the merge" in row["checks"][1]["evidence"], repr(row["checks"]))
        expect_equal((row["verdict"], command.code_of(row)), (verdict, exit_code))

    @staticmethod
    def test_a_check_that_is_gone_still_runs(repo: Repo) -> None:
        merge = repo.commit({"app/job.py": LOSSY})
        repo.commit(suite(RESTART | {"touches": ["other/*.py"]}))
        row = judged(repo, merge)
        expect_equal([item["id"] for item in row["checks"]], ["restart (old)"])
        expect_equal((row["verdict"], command.code_of(row)), ("needs-person", command.EXIT_FAILED))

    @staticmethod
    def test_a_corrected_check_counts_beside_the_old_one(repo: Repo) -> None:
        repo.commit(suite(SOFT))
        merge = repo.commit({"app/job.py": LOSSY})
        repo.commit(suite(RESTART))
        row = judged(repo, merge)
        expect_equal([item["verdict"] for item in row["checks"]], ["fail", "pass"])
        expect_equal(row["verdict"], "fail")
