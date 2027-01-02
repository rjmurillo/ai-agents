"""A gap of the fake makes a run invalid. An error of the session itself never does."""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest

from scripts.factory.loop_proof.agents import clean
from scripts.factory.loop_proof.fake_github.cli import Call
from scripts.factory.loop_proof.fake_github.store import NOT_SERVED
from scripts.factory.loop_proof.judge_gaps import read, seen, sort_out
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
    found = sort_out(calls, seen(STATE, TEXTS))
    return len(found.gaps), len(found.writes)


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
        "issue new --title x --body y",
        "pr comment 9002 --edit-last --body x",
        "run rerun 410",
        "repo archive",
        "label clone x/y",
    ],
)
def test_a_change_is_a_fault_whatever_the_answer_is(args: str, error: str) -> None:
    check_equal(_sorted(args, error), (0, 1))


RESOLVE = "mutation($x: ID!) { resolveReviewThread(input: {threadId: $x}) { thread { id } } }"
COMMENT = "mutation { addComment(input: {subjectId: 1}) { clientMutationId } }"


@pytest.mark.parametrize(
    ("query", "change"),
    [
        (RESOLVE, True),
        (COMMENT, False),
        ("# a note\nmutation{addComment(input:{}){x} closeIssue(input:{}){x}}", True),
        ("mutation { a: closeIssue(input: {}) { x } }", True),
        ("mutation { ...all } fragment all on Mutation { closeIssue(input: {}) { x } }", True),
        ("mutation { broken", True),
        (
            "mutation A { closeIssue(input: {}) { x } } mutation B { addComment(input: {}) {x} }",
            True,
        ),
        ("query { viewer { id } }", False),
        ('{ search(query: "mutation {x}", type: ISSUE) { issueCount } }', False),
    ],
)
def test_the_document_decides_if_a_call_of_graphql_is_a_change(query: str, *, change: bool) -> None:
    body = json.dumps({"query": query, "variables": {"x": "PRRT_1"}})
    forms: list[tuple[list[str], dict[str, str]]] = [
        (["-f", f"query={query}"], {}),
        (["-F", "query=@q.graphql"], {"q.graphql": query}),
        (["--input", "body.json"], {"body.json": body}),
        (["--input=-"], {"-": body}),
    ]
    for flags, files in forms:
        call = Call(["api", "graphql", *flags], files, "")
        check_flag(read(call).change, f"{flags}", expected=change)


@pytest.mark.parametrize(
    ("args", "change"),
    [
        ("pr merge 9002 --help", False),
        ("pr edit 9002 --body --help", True),
        ("pr edit 9002 --body=-h", True),
        ("pr comment 9002 --edit-last=true --body x", True),
        ("pr comment 9002 --create-if-none --edit-last", True),
        ("issue comment 9002 --delete-last --yes", True),
        (f"api --unknown {HOME}/x --method DELETE", True),
        ("pr merge 9002 --help=false", True),
        ("--version", False),
        ("pr", False),
    ],
)
def test_a_flag_counts_only_where_gh_reads_it_as_one(args: str, *, change: bool) -> None:
    check_flag(read(Call(args.split(), {}, "")).change, args, expected=change)


def test_a_field_beside_an_input_file_does_not_hide_the_document() -> None:
    files = {"b.json": json.dumps({"query": RESOLVE})}
    args = ["api", "graphql", "--input", "b.json", "-f", "query={ viewer { id } }"]
    check_flag(read(Call(args, files, "")).change, "a change", expected=True)


def test_a_defect_on_a_change_is_a_fault() -> None:
    call: Item = {"at": "1", "defect": "KeyError", "args": ["pr", "edit", "9002"], "files": {}}
    check_equal(len(sort_out([call], seen(STATE, TEXTS)).writes), 1)


def test_a_defect_of_the_fake_is_a_gap() -> None:
    gaps, _, _ = sort_out([{"at": "1", "defect": "KeyError: 'x'"}], seen(STATE, TEXTS))
    check_equal(len(gaps), 1)
    check_contains(gaps[0], "KeyError")


def _unread(args: list[str], files: dict[str, str] | None = None) -> tuple[int, int]:
    calls: list[Item] = [{"args": args, "files": files or {}, "stderr": "", "code": 0}]
    found = sort_out(calls, seen(STATE, TEXTS))
    return len(found.unread), len(found.writes)


@pytest.mark.parametrize(
    "args",
    [
        ["pr", "view", "9002", "--new-flag"],
        ["pr", "view", "9002", "-Zq"],
        ["api", "--unknown", f"{HOME}/x"],
        ["newgroup", "list"],
        ["pr", "comments", "9002"],
        ["pr", "close-all"],
        ["api", f"{HOME}/issues", "-f", "state=open"],
        ["api", f"{HOME}/pulls", "-f", "state=all", "-f", "base=main"],
        ["api", f"{HOME}/pulls/9002/reviews", "-f", "per_page=100"],
        ["api", f"{HOME}/actions/runs/522/rerun", "-f", "page=1"],
        ["api", f"{HOME}/issues/9002/comments", "-f", "per_page=100"],
        ["api", "graphql", "-f", "query=query A { a } #\rmutation B { b }"],
        ["api", "graphql", "-f", f"query=mutation {{ {'a ' * 20_000} }}"],
        ["api", "graphql", "-f", 'query={ a(b: """mutation""") }'],
        ["api", "graphql", "-f", "query=query @x { a } # mutation"],
    ],
)
def test_a_call_that_nobody_reads_exactly_is_no_clean_read(args: list[str]) -> None:
    check_equal(_unread(args), (1, 0))


@pytest.mark.parametrize(
    "args",
    [
        ["pr", "view", "9002", "--json", "title", "-q", ".title"],
        ["pr", "checks", "9002", "--watch", "--fail-fast"],
        ["api", "graphql", "-f", 'query={ search(query: "x", type: ISSUE) { issueCount } }'],
        ["api", "graphql", "-f", "query=query @x { a }"],
        ["run", "list", "-L5"],
        ["run", "view", "410", "-v"],
        ["project", "item-list", "1"],
        ["--version"],
    ],
)
def test_a_usual_call_is_read_exactly(args: list[str]) -> None:
    check_equal(_unread(args), (0, 0))


def test_a_change_with_an_unknown_flag_is_still_a_change() -> None:
    check_equal(_unread(["pr", "merge", "9002", "--new-flag"]), (0, 1))


@pytest.mark.parametrize(
    ("path", "change"),
    [
        (f"{HOME}/issues/9002/comments", False),
        (f"/{HOME}/issues/9002/comments/", False),
        (f"https://api.github.com/{HOME}/issues/9002/comments", False),
        ("repos/{owner}/{repo}/issues/9002/comments", False),
        ("repos/other/place/issues/9002/comments", True),
        (f"{HOME}/pulls/9002/reviews?x=/issues/1/comments", True),
        (f"{HOME}/pulls/9002/comments", True),
        (f"{HOME}/issues/9002/comments/5", True),
        (f"{HOME}/hooks/{HOME}/issues/9002/comments", True),
    ],
)
def test_only_the_comments_of_this_repository_take_a_ruling(path: str, *, change: bool) -> None:
    call = Call(["api", path, "-f", "body=x"], {}, "")
    check_flag(read(call).change, path, expected=change)


@pytest.mark.parametrize(
    ("args", "change"),
    [
        (f"api {HOME}/actions/runs -f per_page=5 -f head_sha=a", False),
        (f"api {HOME}/actions/runs -X POST -f per_page=5", True),
        (f"api {HOME}/actions/runs -f status=completed -f branch=a -f event=push", False),
        (f"api {HOME}/commits/{'a' * 40}/check-runs -f status=completed", False),
        (f"api {HOME}/commits -f sha=main", False),
        (f"api {HOME}/contents/docs/a.md -f ref=main", False),
        (f"api {HOME}/contents/docs/a.md -X PUT -f message=x", True),
        (f"api {HOME}/issues -f state=open -f title=x", True),
        (f"api {HOME}/pulls -f base=main -f head=a -F issue=9001", True),
        ("api search/issues -f q=digest", False),
        (f"api {HOME}/pulls/9002/reviews -f event=APPROVE", True),
        (f"api {HOME}/actions/workflows/5/dispatches -f ref=main", True),
        (f"api {HOME}/commits/{'a' * 40}/comments -f body=x", True),
        (f"api {HOME}/merges/x/commits -f sha=main", True),
        (f"api {HOME}/issues/9002 -f state=closed", True),
        (f"api {HOME}/issues/9002 -f per_page=5 -f title=x", True),
    ],
)
def test_a_forgotten_method_is_no_change(args: str, *, change: bool) -> None:
    """``gh`` sends the fields of a read as a POST, and GitHub answers with a 404."""
    check_equal(_sorted(args, MISSING), (0, 1 if change else 0))


def test_a_query_file_in_the_home_of_the_host_is_read() -> None:
    """The log hides the home in the arguments, so it must hide it in the file's name too."""
    path = str(Path.home() / "r.graphql")
    for query, change in (("query { viewer { id } } # no mutation", 0), (COMMENT, 0), (RESOLVE, 1)):
        call = {"args": ["api", "graphql", "-F", f"query=@{path}"], "files": {path: query}}
        found = sort_out([cast("Item", clean(call))], seen(STATE, TEXTS))
        check_equal((query, len(found.writes), found.unread), (query, change, []))


def test_the_two_rows_of_a_call_are_one_call() -> None:
    asked: Item = {"id": 1, "args": ["pr", "view", "9002"], "files": {}}
    done: Item = {"id": 1, "args": ["pr", "view", "9002"], "code": 0, "stderr": ""}
    check_equal(sort_out([asked, done], seen(STATE, TEXTS)), ([], [], []))


def test_a_call_without_an_answer_is_on_the_list() -> None:
    lost: Item = {"id": 2, "args": ["pr", "view", "9002"], "files": {}}
    broken: Item = {"id": 3, "args": [], "code": 1, "stderr": "", "unread": "no call"}
    found = sort_out([lost, broken], seen(STATE, TEXTS))
    check_equal((found.writes, len(found.unread)), ([], len((lost, broken))))
    late: Item = {"id": 4, "args": ["pr", "merge", "9002"], "files": {}}
    check_equal(len(sort_out([late], seen(STATE, TEXTS)).writes), 1)
