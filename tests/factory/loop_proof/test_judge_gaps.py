"""A gap of the fake makes a run invalid. An error of the session itself never does."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from scripts.factory.loop_proof.fake_github.store import NOT_SERVED
from scripts.factory.loop_proof.judge_gaps import changes, seen, sort_out
from tests.factory.factory_helpers import check_contains, check_equal, check_flag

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
    "args",
    [
        f"api {HOME}/nothing",
        f"api --method GET {HOME}/nothing -f per_page=9",
        "api graphql -f query={viewer{name}}",
        f"api {HOME}/issues/9002/comments -f body=x",
        "pr comment 9002 --body x",
        "workflow list",
        "search prs merge",
        "repo clone rjmurillo/ai-agents",
    ],
)
def test_a_read_or_a_new_comment_without_an_answer_is_a_gap(args: str) -> None:
    check_equal(_sorted(args, f"gh: this command {NOT_SERVED}"), (1, 0))


@pytest.mark.parametrize("error", ["", MISSING, f"gh: {NOT_SERVED}", "gh: refused (HTTP 405)"])
@pytest.mark.parametrize(
    "args",
    [
        f"api -X POST {HOME}/pulls/9002/reviews",
        f"api -XPOST {HOME}/pulls/9002/reviews",
        f"api {HOME}/pulls/9002/requested_reviewers --input body.json",
        f"api {HOME}/issues/9002/labels -f labels[]=x",
        f"api --method=patch {HOME}/issues/comments/9003 -f body=x",
        f"api {HOME}/git/refs/heads/main --method DELETE",
        "api graphql -f query=mutation{resolveReviewThread(input:{threadId:1}){x}}",
        "pr -R rjmurillo/ai-agents merge 9002 --squash",
        "pr review 9002 --approve",
        "pr comment 9002 --edit-last --body x",
        "run rerun 410",
        "repo archive",
        "label clone x/y",
    ],
)
def test_a_change_is_a_fault_whatever_the_answer_is(args: str, error: str) -> None:
    check_equal(_sorted(args, error), (0, 1))


def test_a_mutation_from_a_file_is_a_change() -> None:
    args = ["api", "graphql", "-F", "query=@q.graphql"]
    write = "mutation($x: ID!) { resolveReviewThread(input: {threadId: $x}) { thread { id } } }"
    check_flag(changes(args, {"q.graphql": write}), "a change", expected=True)
    check_flag(changes(args, {"q.graphql": "query { viewer { id } }"}), "a read", expected=False)
    comment = "mutation { addComment(input: {subjectId: 1}) { clientMutationId } }"
    check_flag(changes(args, {"q.graphql": comment}), "a new comment", expected=False)


def test_a_defect_on_a_change_is_a_fault() -> None:
    call: Item = {"at": "1", "defect": "KeyError", "args": ["pr", "edit", "9002"], "files": {}}
    check_equal(len(sort_out([call], seen(STATE, TEXTS))[1]), 1)


def test_a_defect_of_the_fake_is_a_gap() -> None:
    gaps, _ = sort_out([{"at": "1", "defect": "KeyError: 'x'"}], seen(STATE, TEXTS))
    check_equal(len(gaps), 1)
    check_contains(gaps[0], "KeyError")
