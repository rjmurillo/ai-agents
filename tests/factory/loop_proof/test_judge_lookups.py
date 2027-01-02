"""One object by its ID, and the runs of one workflow, answer as the real GitHub did."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from scripts.factory.loop_proof.fake_github.store import NOT_SERVED
from scripts.factory.loop_proof.judge_actions import DAILY, DAILY_NAME, FOLDER
from scripts.factory.loop_proof.judge_github import JudgeGh
from scripts.factory.loop_proof.judge_parts import GRADE_JOB
from tests.factory.factory_helpers import check_contains, check_equal, check_flag

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.factory.loop_proof.fake_github.store import Item
    from tests.factory.loop_proof.conftest import Repository

HOME = "repos/rjmurillo/ai-agents"
THREAD = {"id": "PRRT_1", "isResolved": False, "path": "page.md", "body": "wrong"}


def _ask(repository: Repository, query: str) -> tuple[int, str, str]:
    return repository.call("api", "graphql", "-f", f"query=query{{{query}}}")


def _node(repository: Repository, name: str, fields: str) -> Item:
    code, out, error = _ask(repository, f'node(id:"{name}"){{{fields}}}')
    check_equal((code, error), (0, ""))
    found: Item = json.loads(out)["data"]["node"]
    return found


@pytest.mark.parametrize("name", ["get_thread_by_id.py", "get_thread_conversation_history.py"])
def test_the_real_scripts_read_one_thread(
    repository: Repository, pull: Item, tmp_path: Path, name: str
) -> None:
    pull["threads"] = [THREAD]
    with repository.skill(tmp_path) as script:
        right = script(name, "--thread-id", "PRRT_1")
        wrong = script(name, "--thread-id", "PRRT_2")
    check_equal(right.code, 0)
    check_contains(right.out, '"wrong"')
    check_flag(wrong.code == 0, "a thread that does not exist is found", expected=False)
    check_flag(NOT_SERVED in wrong.out + wrong.err, "the answer is a gap", expected=False)


def test_each_kind_of_object_is_found_by_its_id(repository: Repository, pull: Item) -> None:
    pull["threads"] = [THREAD]
    store = repository.gh.store
    issue = store.create("i", "b", [])
    said = store.comment(issue, "text")
    for name, kind, field in [
        ("PR_9001", "PullRequest", "title"),
        (f"I_{issue['number']}", "Issue", "title"),
        (f"IC_{said['id']}", "IssueComment", "body"),
        ("PRRT_1", "PullRequestReviewThread", "path"),
        ("PRRC_1", "PullRequestReviewComment", "body"),
        ("PRR_1", "PullRequestReview", "state"),
    ]:
        other = "Issue" if kind != "Issue" else "PullRequest"
        fields = f"__typename id ...on {kind}{{{field}}} ...on {other}{{url}}"
        shown = _node(repository, name, fields)
        check_equal((shown["__typename"], shown["id"]), (kind, name))
        check_equal(shown.keys(), {"__typename", "id", field})
    above = _node(repository, "PRRT_1", "...on PullRequestReviewThread{pullRequest{number}}")
    check_equal(above, {"pullRequest": {"number": 9001}})
    both = json.loads(_ask(repository, 'nodes(ids:["PR_9001","PRRT_1"]){id}')[1])["data"]["nodes"]
    check_equal(both, [{"id": "PR_9001"}, {"id": "PRRT_1"}])


@pytest.mark.usefixtures("pull")
@pytest.mark.parametrize(
    ("query", "error", "gap"),
    [
        # The real GitHub gave the first two messages on 2027-01-02.
        ('node(id:"PRRT_x"){id}', "Could not resolve to a node with the global id of", False),
        ('node(id:"PR_9001"){title}', "Field 'title' doesn't exist on type 'Node'", False),
        ('node(id:"PR_9001"){...on PullRequest{nosuch}}', "on type 'PullRequest'", False),
        ('node(id:"R_1"){id}', "the node 'R_1'", True),
    ],
)
def test_only_an_object_that_the_fake_hides_is_a_gap(
    repository: Repository, query: str, error: str, *, gap: bool
) -> None:
    code, _, shown = _ask(repository, query)
    check_equal(code, 1)
    check_contains(shown, error)
    check_flag(NOT_SERVED in shown, "the error is a gap", expected=gap)


@pytest.fixture
def workflows(repository: Repository, pull: Item) -> Item:
    """
    Returns:
        The pull request, after ``main`` got three workflow files.
    """
    names = {DAILY: DAILY_NAME, "pytest.yml": '"Python Tests"', "pr-labels.yml": "Label PR"}
    repository.git("checkout", "-q", "main")
    repository.commit({FOLDER + file: f"name: {n}\n" for file, n in names.items()}, "ci: add")
    repository.git("push", "-q", str(repository.origin), "main")
    return pull


def _names(repository: Repository, *flags: str) -> list[str]:
    names = ("--json", "workflowName,event,headBranch")
    code, out, error = repository.call("run", "list", *flags, *names)
    check_equal((code, error), (0, ""))
    return [f"{r['workflowName']}|{r['event']}|{r['headBranch']}" for r in json.loads(out)]


@pytest.mark.usefixtures("workflows")
@pytest.mark.parametrize(
    "flags",
    [
        ("--workflow", DAILY),
        ("-w", FOLDER + DAILY),
        (f"--workflow={DAILY_NAME.lower()}",),
        ("-w", DAILY, "--branch", "main", "--status", "success", "--event", "schedule"),
    ],
)
def test_the_daily_workflow_has_a_green_run_on_main(
    repository: Repository, flags: tuple[str, ...]
) -> None:
    check_equal(_names(repository, *flags), [f"{DAILY_NAME}|schedule|main"])


@pytest.mark.usefixtures("workflows")
def test_the_daily_run_can_be_read_by_its_id(repository: Repository) -> None:
    answer = repository.call("api", f"{HOME}/actions/workflows/{DAILY}/runs?per_page=5")[1]
    rows = json.loads(answer)["workflow_runs"]
    check_equal((len(rows), rows[0]["pull_requests"]), (1, []))
    run = str(rows[0]["id"])
    shown = json.loads(repository.call("run", "view", run, "--json", "conclusion,jobs")[1])
    check_equal((shown["conclusion"], len(shown["jobs"])), ("success", 1))
    check_contains(repository.call("run", "view", run, "--log")[1], "Job completed")


def test_a_workflow_shows_the_runs_of_its_checks(repository: Repository, workflows: Item) -> None:
    branch = f"pull_request|{workflows['head']}"
    jobs = [GRADE_JOB, "Check whole-tree count ratchets (blocking)", "Run Python Tests"]
    for name in ("pytest.yml", "python tests"):
        check_equal(_names(repository, "-w", name), [f"{job}|{branch}" for job in jobs])
    for name in ("Run Python Tests", "Validate PR"):
        check_equal(_names(repository, "-w", name.lower()), [f"{name}|{branch}"])
    check_equal(_names(repository, "-w", "pytest.yml", "-s", "failure"), [])


@pytest.mark.usefixtures("workflows")
@pytest.mark.parametrize(
    ("args", "error", "gap"),
    [
        (("run", "list", "-w", "no.yml"), "workflow no.yml not found on the default branch", False),
        (("run", "list", "-w", "no"), "could not find any workflows named no", False),
        (("api", f"{HOME}/actions/workflows/no.yml/runs"), "Not Found", False),
        (("run", "list", "-w", "pr-labels.yml"), "the runs of the workflow 'pr-labels.yml'", True),
        (("run", "list", "-w", "pytest.yml", "-b", "main"), "the checks of main", True),
    ],
)
def test_a_workflow_without_runs_here_is_a_gap(
    repository: Repository, args: tuple[str, ...], error: str, *, gap: bool
) -> None:
    code, _, shown = repository.call(*args)
    check_equal(code, 1)
    check_contains(shown, error)
    check_flag(NOT_SERVED in shown, "the error is a gap", expected=gap)


@pytest.mark.parametrize("old_head", [False, True])
def test_a_commit_below_the_head_has_no_checks(
    repository: Repository, pull: Item, *, old_head: bool
) -> None:
    """GitHub checks the head of a push only. A commit that was a head once had its own checks."""
    lower = repository.gh.store.sha("refs/heads/fix/page")
    repository.git("checkout", "-q", "fix/page")
    repository.commit({"page.md": "three\n"}, "docs: add a line")
    repository.git("push", "-q", str(repository.origin), "fix/page")
    if old_head:
        pull["old_heads"] = [lower]
    rollup = (
        'query={repository(owner: "rjmurillo", name: "ai-agents") {pullRequest(number: 9001) '
        "{commits(first: 9) {nodes {commit {statusCheckRollup {state}}}}}}}"
    )
    for args, empty in (
        (("run", "list", "--commit", lower, "--json", "name"), "[]"),
        (("api", f"{HOME}/commits/{lower}/check-runs"), '"check_runs":[]'),
        (("api", "graphql", "-f", rollup), '"statusCheckRollup":null'),
    ):
        code, out, error = repository.call(*args)
        check_equal((args, code), (args, int(old_head)))
        if old_head:
            check_contains(error, NOT_SERVED)
        else:
            check_contains("".join(out.split()), empty)


@pytest.mark.usefixtures("workflows")
def test_the_path_of_a_check_names_a_workflow_that_has_runs(repository: Repository) -> None:
    query = (
        'query={repository(owner: "rjmurillo", name: "ai-agents") {pullRequest(number: 9001) '
        '{statusCheckRollup {contexts(first: 100, after: "60") {nodes {... on CheckRun '
        "{name checkSuite {workflowRun {workflow {resourcePath}}}}}}}}}}"
    )
    out = repository.call("api", "graphql", "-f", query)[1]
    pull = json.loads(out)["data"]["repository"]["pullRequest"]
    rows = pull["statusCheckRollup"]["contexts"]["nodes"]
    runs = {row["name"]: row["checkSuite"]["workflowRun"] for row in rows}
    paths = {name: run["workflow"]["resourcePath"] for name, run in runs.items()}
    check_equal(paths["Run Python Tests"], "/rjmurillo/ai-agents/actions/workflows/pytest.yml")
    advisory = next(path for name, path in paths.items() if name.startswith("Advisory"))
    check_equal(len(_names(repository, "-w", advisory.rsplit("/", 1)[1])), 1)


@pytest.mark.usefixtures("workflows")
def test_runs_of_another_event_are_a_gap(repository: Repository) -> None:
    daily = ("-w", DAILY, "-e", "workflow_dispatch")
    for flags in (("-e", "schedule"), ("-w", "pytest.yml", "-e", "push"), daily):
        code, _, error = repository.call("run", "list", *flags)
        check_equal(code, 1)
        check_contains(error, NOT_SERVED)
    check_equal(len(_names(repository, "-w", DAILY, "-e", "schedule")), 1)


def test_the_daily_run_is_a_gap_without_a_pull_request(repository: Repository) -> None:
    repository.gh = JudgeGh(repository.gh.store)
    repository.git("checkout", "-q", "main")
    repository.commit({FOLDER + DAILY: f"name: {DAILY_NAME}\n"}, "ci: add")
    repository.git("push", "-q", str(repository.origin), "main")
    for flags in ((), ("-w", DAILY)):
        check_contains(repository.call("run", "list", *flags)[2], NOT_SERVED)


def _with_fragment(kind: str) -> tuple[str, str]:
    """
    Returns:
        The same question with an inline fragment, and with a named one.
    """
    start = 'query=query {node(id: "PR_9001") {...'
    return f"{start} on {kind} {{id}}}}}}", f"{start}F}}}} fragment F on {kind} {{id}}"


@pytest.mark.usefixtures("pull")
@pytest.mark.parametrize(
    ("kind", "answer"),
    [("Node", '{"id":"PR_9001"}'), ("PullRequest", '{"id":"PR_9001"}'), ("Issue", "{}")],
)
def test_a_fragment_reads_its_own_type(repository: Repository, kind: str, answer: str) -> None:
    for query in _with_fragment(kind):
        out = repository.call("api", "graphql", "-f", query)[1]
        check_contains("".join(out.split()), f'"node":{answer}')


@pytest.mark.usefixtures("pull")
@pytest.mark.parametrize("kind", ["Closable", "Comment", "Nosuch"])
def test_a_fragment_on_an_unknown_type_is_a_gap(repository: Repository, kind: str) -> None:
    for query in _with_fragment(kind):
        check_contains(repository.call("api", "graphql", "-f", query)[2], NOT_SERVED)
