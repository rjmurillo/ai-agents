"""The runs, jobs and lists of a case answer as the real GitHub did on 2027-01-01."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from scripts.factory.loop_proof.fake_github.store import NOT_SERVED
from scripts.factory.loop_proof.judge_actions import FAILED, LARGEST, PAGE
from tests.factory.factory_helpers import check_contains, check_equal, check_flag

if TYPE_CHECKING:
    from scripts.factory.loop_proof.fake_github.store import Item
    from tests.factory.loop_proof.conftest import Repository

HOME = "repos/rjmurillo/ai-agents"
#: ``gh pr checks`` ends with this code while a check waits.
WAITING = 8


@pytest.fixture
def head(repository: Repository, pull: Item) -> str:
    """
    Returns:
        The newest commit of the pull request, whose first check is red.
    """
    pull["checks"][0]["conclusion"] = "FAILURE"
    return repository.gh.store.head_sha(repository.gh.store.item(9001))


def _runs(repository: Repository, query: str, *flags: str) -> Item:
    answer: Item = json.loads(repository.call("api", *flags, f"{HOME}/actions/runs{query}")[1])
    return answer


def test_a_list_has_30_rows_when_nobody_names_a_size(
    repository: Repository, pull: Item, head: str
) -> None:
    whole = len(pull["checks"])
    checks = f"{HOME}/commits/{head}/check-runs"
    first = json.loads(repository.call("api", checks)[1])
    check_equal((first["total_count"], len(first["check_runs"])), (whole, PAGE))
    check_equal(len(_runs(repository, "")["workflow_runs"]), PAGE)
    check_equal(len(_runs(repository, "?per_page=500")["workflow_runs"]), LARGEST)
    check_equal(len(_runs(repository, "?per_page=100&page=2")["workflow_runs"]), whole - LARGEST)
    for call in (["--paginate", checks], ["--paginate", f"{checks}?per_page=50&page=1"]):
        shown = json.loads(repository.call("api", *call)[1])
        check_equal(len(shown["check_runs"]), whole)
    get = ["--paginate", "--method", "GET", checks, "-f", "per_page=50", "-f", "page=2"]
    check_equal(len(json.loads(repository.call("api", *get)[1])["check_runs"]), whole)


def test_the_filters_of_a_run_list_work(repository: Repository, pull: Item, head: str) -> None:
    whole, red = len(pull["checks"]), pull["checks"][0]
    for query, count in [
        (f"?head_sha={head}", whole),
        ("?branch=fix%2Fpage", whole),
        ("?branch=fix/page&event=pull_request", whole),
        ("?branch=fix/page&event=push", 0),
        ("?branch=nobody", 0),
        (f"?head_sha={'0' * 40}", 0),
        ("?status=completed", whole),
        ("?status=failure", 1),
    ]:
        check_equal((query, _runs(repository, query)["total_count"]), (query, count))
    shown = _runs(repository, "?status=failure")["workflow_runs"][0]
    check_equal((shown["id"], shown["display_title"]), (red["run"], "t"))


def test_a_question_about_another_commit_is_a_gap(repository: Repository, head: str) -> None:
    """An empty list would say that nothing ran on ``main``, and the real one has runs there."""
    main = repository.gh.store.sha("main")
    for args in (
        ("api", f"{HOME}/actions/runs?branch=main"),
        ("api", f"{HOME}/actions/runs?head_sha={main}"),
        ("api", f"{HOME}/actions/runs?actor=x&head_sha={head}"),
        ("api", f"{HOME}/commits/main/check-runs"),
        ("api", f"{HOME}/commits/{main}/check-runs"),
        ("api", f"{HOME}/commits/{head}/check-runs?app_id=1"),
        ("run", "list", "--branch", "main"),
        ("run", "list", "--commit", main),
        ("run", "list", "--user", "x"),
    ):
        code, _, error = repository.call(*args)
        check_equal((args, code), (args, 1))
        check_contains(error, NOT_SERVED)
    unknown = repository.call("api", f"{HOME}/commits/{'0' * 40}/check-runs")
    check_contains(unknown[2], "HTTP 422")


def test_a_read_says_which_flag_the_fake_does_not_serve(repository: Repository, head: str) -> None:
    """The fake must not answer as if the flag was not there."""
    check_flag(bool(head), "a red check", expected=True)
    for args in (
        ("pr", "view", "9001", "-t", "{{.title}}"),
        ("pr", "view", "9001", "--template", "{{.title}}"),
        ("pr", "list", "--author", "x"),
        ("pr", "checks", "9001", "-i", "5"),
        ("api", f"{HOME}/pulls/9001", "-t", "{{.title}}"),
        ("api", "-i", f"{HOME}/pulls/9001"),
        ("api", f"{HOME}/pulls/9001", "-H", "Accept: application/vnd.github.diff"),
    ):
        code, _, error = repository.call(*args)
        check_equal((args, code), (args, 1))
        check_contains(error, NOT_SERVED)
    check_equal(repository.call("pr", "view", "--template", "x", "--help")[0], 0)


def test_the_short_flag_of_a_view_shows_the_comments(repository: Repository, pull: Item) -> None:
    store = repository.gh.store
    store.comment(store.item(9001), "Factory ruling: HOLD")
    check_flag(bool(pull), "a pull request", expected=True)
    for args in (("pr", "view", "9001", "-c"), ("pr", "view", "-c", "9001", "--repo", HOME[6:])):
        check_contains(repository.call(*args)[1], "Factory ruling: HOLD")


def test_the_plain_run_list_has_the_columns_of_gh(repository: Repository, head: str) -> None:
    rows = repository.call("run", "list", "--commit", head, "-L", "2")[1].splitlines()
    check_equal(len(rows), len(("one", "two")))
    cells = rows[0].split("\t")
    check_equal(
        (cells[:3], cells[4:6]), (["completed", "failure", "t"], ["fix/page", "pull_request"])
    )
    check_equal(len(cells), 9)


def test_a_job_has_a_log_without_its_run(repository: Repository, pull: Item, head: str) -> None:
    red, late = pull["checks"][0], pull["checks"][1]
    check_flag(bool(head), "a red check", expected=True)
    for flag in ("--log", "--log-failed"):
        check_contains(repository.call("run", "view", "--job", str(red["id"]), flag)[1], FAILED)
    shown = json.loads(repository.call("run", "view", "-j", str(red["id"]), "--json", "jobs")[1])
    check_equal([job["databaseId"] for job in shown["jobs"]], [red["id"]])
    first = ("run", "view", str(red["run"]), "--attempt")
    check_equal([repository.call(*first, number)[0] for number in ("1", "2")], [0, 1])
    late.update(status="IN_PROGRESS", conclusion="")
    for args, error in [
        (("run", "view"), "run or job ID required"),
        (("run", "view", "--job", "1", "--log"), "Not Found"),
        (("run", "view", str(late["run"]), "--log"), "still in progress"),
    ]:
        code, _, text = repository.call(*args)
        check_equal(code, 1)
        check_contains(text, error)


def test_the_plain_check_list_ends_with_the_code_of_gh(repository: Repository, pull: Item) -> None:
    last = next(row for row in pull["checks"] if row["isRequired"])
    check_equal(repository.call("pr", "checks", "9001")[0], 0)
    last.update(status="IN_PROGRESS", conclusion="")
    check_equal(repository.call("pr", "checks", "9001")[0], WAITING)
    check_contains(repository.call("pr", "checks", "9001", "--watch")[2], NOT_SERVED)
    last.update(status="COMPLETED", conclusion="FAILURE")
    code, out, _ = repository.call("pr", "checks", "9001", "--required")
    check_equal(
        (code, len(out.splitlines())), (1, sum(row["isRequired"] for row in pull["checks"]))
    )
    check_equal(repository.call("pr", "checks", "9001", "--json", "name")[0], 0)


@pytest.mark.parametrize(
    ("conclusion", "wanted"),
    [
        ("NEUTRAL", (0, "skipping", "skipping")),
        ("SKIPPED", (0, "skipping", "skipping")),
        ("CANCELLED", (0, "fail", "cancel")),
        ("TIMED_OUT", (1, "fail", "fail")),
        ("ACTION_REQUIRED", (1, "fail", "fail")),
        ("STALE", (WAITING, "pending", "pending")),
    ],
)
def test_each_end_of_a_check_has_the_word_and_the_code_of_gh(
    repository: Repository, pull: Item, conclusion: str, wanted: tuple[int, str, str]
) -> None:
    """The words and the codes are from the source of ``gh`` 2.108.0."""
    row = pull["checks"][0]
    row["conclusion"] = conclusion
    code, out, _ = repository.call("pr", "checks", "9001")
    word = next(line for line in out.splitlines() if line.startswith(f"{row['name']}\t"))
    listed = json.loads(repository.call("pr", "checks", "9001", "--json", "name,bucket")[1])
    bucket = next(shown["bucket"] for shown in listed if shown["name"] == row["name"])
    check_equal((code, word.split("\t")[1], bucket), wanted)


def _states(repository: Repository) -> tuple[str, str]:
    shown = json.loads(repository.call("pr", "view", "9001", "--json", "mergeStateStatus")[1])
    rest = json.loads(repository.call("api", f"{HOME}/pulls/9001")[1])
    return shown["mergeStateStatus"], rest["mergeable_state"]


def test_the_merge_state_follows_the_checks_and_the_threads(
    repository: Repository, pull: Item
) -> None:
    check_equal(_states(repository), ("CLEAN", "clean"))
    free = next(row for row in pull["checks"] if not row["isRequired"])
    needed = next(row for row in pull["checks"] if row["isRequired"])
    free["conclusion"] = "FAILURE"
    check_equal(_states(repository), ("UNSTABLE", "unstable"))
    needed.update(status="IN_PROGRESS", conclusion="")
    check_equal(_states(repository), ("BLOCKED", "blocked"))
    for row in (free, needed):
        row.update(status="COMPLETED", conclusion="SUCCESS")
    pull["threads"] = [{"id": "PRRT_1", "isResolved": False, "path": "page.md", "body": "wrong"}]
    check_equal(_states(repository), ("BLOCKED", "blocked"))


@pytest.mark.usefixtures("pull")
@pytest.mark.parametrize(
    ("query", "error"),
    [
        ('{repository(owner:"a",name:"b"){...Nope}}', "Nope was used, but not defined"),
        ('{repository(owner:"rjmurillo",name:"ai-agents"){pullRequest{title}}}', "number"),
        ("{viewer{login}", "Parse error"),
    ],
)
def test_a_wrong_document_gets_the_error_of_github(
    repository: Repository, query: str, error: str
) -> None:
    code, _, text = repository.call("api", "graphql", "-f", f"query={query}")
    check_equal(code, 1)
    check_contains(text, error)
    check_flag(NOT_SERVED in text, "a gap", expected=False)


@pytest.mark.usefixtures("pull")
def test_a_wrong_call_gets_the_error_of_github(repository: Repository) -> None:
    for args, error in [
        (("api",), "accepts 1 arg(s), received 0"),
        (("api", "graphql"), "A query attribute must be specified"),
        (("api", f"{HOME}/actions/runs", "-f", "branch=x"), "HTTP 404"),
        (("api", f"{HOME}/issues/9001/comments", "-F", "body=1"), "HTTP 422"),
    ]:
        code, _, text = repository.call(*args)
        check_equal((args, code), (args, 1))
        check_contains(text, error)
