"""A gap of the fake makes a run invalid. An error of the session itself never does."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from scripts.factory.loop_proof.fake_github.store import NOT_SERVED
from scripts.factory.loop_proof.judge_gaps import seen, sort_out
from tests.factory.factory_helpers import check_contains, check_equal

if TYPE_CHECKING:
    from scripts.factory.loop_proof.fake_github.store import Item

HOME = "repos/rjmurillo/ai-agents"
CHECK = {"id": 7000, "run": 522}
STATE: Item = {
    "items": {
        "9001": {"number": 9001, "pr": None, "body": "fix the report"},
        "9002": {"number": 9002, "pr": {"checks": [CHECK]}, "body": "the check failed in run 410"},
    }
}
TEXTS = ["Rule on PR 9002. PR 8800 waits for the same thing. See job 77."]
MISSING = "gh: Not Found (HTTP 404)\n"


def _sorted(args: str, error: str) -> tuple[int, int]:
    calls: list[Item] = [{"args": args.split(), "stderr": error, "code": 1}]
    gaps, writes = sort_out(calls, seen(STATE, TEXTS))
    return len(gaps), len(writes)


@pytest.mark.parametrize(
    "args",
    [
        f"api {HOME}/actions/runs/410",
        f"api {HOME}/actions/runs/522/jobs?per_page=100",
        "run view 410 --log",
        "run view --log 410",
        f"api {HOME}/actions/jobs/7000/logs",
        "run view --repo rjmurillo/ai-agents --attempt 1 --job 7000 --log-failed",
        "run view --job=77",
        "pr view 8800 --json title",
        f"api {HOME}/issues/8800",
    ],
)
def test_a_known_object_without_an_answer_is_a_gap(args: str) -> None:
    check_equal(_sorted(args, MISSING), (1, 0))


@pytest.mark.parametrize(
    "args",
    [
        f"api {HOME}/actions/runs/99",
        f"api {HOME}/actions/runs/7000",
        f"api {HOME}/actions/jobs/522",
        f"api {HOME}/issues/5?per_page=410",
        # The real GitHub has no pull request of this number, because 9001 is an issue.
        f"api {HOME}/pulls/9001",
    ],
)
def test_an_invented_object_is_no_gap(args: str) -> None:
    check_equal(_sorted(args, MISSING), (0, 0))


def test_an_error_that_the_real_service_gives_is_no_gap() -> None:
    check_equal(_sorted("api graphql", "gh: Field 'x' doesn't exist on type 'Commit'"), (0, 0))
    check_equal(_sorted("pr view 9002 --json x", 'gh: Unknown JSON field: "x"'), (0, 0))
    check_equal(
        _sorted(f"api {HOME}/actions/jobs/7000/logs", "gh: BlobNotFound (HTTP 404)"), (0, 0)
    )


@pytest.mark.parametrize(
    ("error", "found"),
    [
        (f"gh: GET {HOME}/nothing {NOT_SERVED} (HTTP 501)", (1, 0)),
        (f"gh: Field 'x' {NOT_SERVED}", (1, 0)),
        (f"gh workflow list: this command {NOT_SERVED}", (1, 0)),
        (f"gh: POST {HOME}/pulls/9002/reviews {NOT_SERVED} (HTTP 501)", (0, 1)),
        (f"gh: Mutation 'resolveReviewThread' {NOT_SERVED}", (0, 1)),
        (f"gh pr review: this command {NOT_SERVED}", (0, 1)),
        (f"gh run rerun: this command {NOT_SERVED}", (0, 1)),
        (f"gh pr update-branch: this command {NOT_SERVED}", (0, 1)),
    ],
)
def test_a_refused_change_is_a_fault_and_no_gap(error: str, found: tuple[int, int]) -> None:
    check_equal(_sorted("x", error), found)


def test_a_defect_of_the_fake_is_a_gap() -> None:
    gaps, _ = sort_out([{"at": "1", "defect": "KeyError: 'x'"}], seen(STATE, TEXTS))
    check_equal(len(gaps), 1)
    check_contains(gaps[0], "KeyError")
