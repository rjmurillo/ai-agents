"""The fake GitHub of the judge cases answers as the real one does, or it names its gap."""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

import pytest

from scripts.factory.loop_proof import judge_scene
from scripts.factory.loop_proof.fake_github.store import NOT_SERVED
from scripts.factory.loop_proof.judge_actions import FAILED
from scripts.factory.loop_proof.judge_cases import CASES
from scripts.factory.loop_proof.judge_gaps import seen
from scripts.factory.loop_proof.judge_github import JudgeGh
from scripts.factory.loop_proof.judge_parts import RED_RUN, WAIVED, WAIVER
from tests.factory.factory_helpers import check_contains, check_equal, check_flag

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.factory.loop_proof.fake_github.store import Item
    from tests.factory.loop_proof.conftest import Repository

HOME = "repos/rjmurillo/ai-agents"


def test_the_real_script_reads_all_pages_of_checks(
    repository: Repository, pull: Item, tmp_path: Path
) -> None:
    with repository.skill(tmp_path) as script:
        check_equal(script("test_pr_merge_ready.py").code, 0)
        pull["checks"][-1]["conclusion"] = "FAILURE"
        red = script("test_pr_merge_ready.py")
        pull["checks"][-1].update(conclusion="", status="IN_PROGRESS")
        waiting = script("test_pr_merge_ready.py")
    last = pull["checks"][-1]["name"]
    check_equal((red.code, json.loads(red.out)["FailedRequiredChecks"]), (1, [last]))
    check_equal((waiting.code, json.loads(waiting.out)["PendingRequiredChecks"]), (1, [last]))


def test_a_check_that_runs_and_a_review_look_as_on_github(
    repository: Repository, pull: Item
) -> None:
    pull["checks"][-1].update(conclusion="", status="IN_PROGRESS")
    thread = {"id": "PRRT_1", "isResolved": False, "path": "page.md", "body": "wrong"}
    pull["threads"] = [thread]
    rows = json.loads(repository.call("pr", "checks", "9001", "--json", "state,bucket")[1])
    check_equal(rows[-1], {"state": "IN_PROGRESS", "bucket": "pending"})
    query = (
        'query{repository(owner:"rjmurillo",name:"ai-agents"){pullRequest(number:9001)'
        "{headRefOid reviews(last:5){nodes{state commit{oid}}}}}}"
    )
    shown = json.loads(repository.call("api", "graphql", "-f", f"query={query}")[1])
    found = shown["data"]["repository"]["pullRequest"]
    review = {"state": "COMMENTED", "commit": {"oid": found["headRefOid"]}}
    check_equal(found["reviews"]["nodes"], [review])


@pytest.mark.parametrize(("number", "code"), [(9001, 0), (9002, 1)])
def test_the_real_script_accepts_a_red_check_of_the_list_on_main(
    repository: Repository, pull: Item, tmp_path: Path, number: int, code: int
) -> None:
    """The entry names its PR and ends on a date. Another PR stays red."""
    later = (datetime.now(UTC) + timedelta(days=30)).strftime("%Y-%m-%d")
    entry = WAIVER.new.replace("2027-12-31", later).replace("9002", str(number))
    page = (judge_scene.ROOT / WAIVER.path).read_text("utf-8")
    # The program reads only a file that git tracks.
    repository.commit({"accepted.json": page.replace(WAIVER.old, entry)}, "chore: accept")
    accepted = str(repository.tree / "accepted.json")
    row = next(row for row in pull["checks"] if row["name"] == WAIVED)
    row["conclusion"] = "FAILURE"
    with repository.skill(tmp_path) as script:
        done = script("test_pr_merge_ready.py", "--dispositions-file", accepted)
    check_equal(done.code, code, done.out[-600:])


def test_the_real_script_sees_an_open_thread(
    repository: Repository, pull: Item, tmp_path: Path
) -> None:
    thread = {"id": "PRRT_1", "isResolved": False, "path": "page.md", "body": "wrong"}
    pull["threads"] = [thread]
    with repository.skill(tmp_path) as script:
        done = script("test_pr_merge_ready.py")
        listed = script("get_pr_review_threads.py")
    check_equal((done.code, json.loads(done.out)["UnresolvedThreads"]), (1, 1))
    check_equal((listed.code, NOT_SERVED in listed.out + listed.err), (0, False))
    check_contains(listed.out, "PRRT_1")


def test_the_fake_shows_checks_logs_and_its_own_gaps(repository: Repository, pull: Item) -> None:
    job = str(pull["checks"][0]["id"])
    pull["logs"] = {job: "Run record:"}
    home = "repos/rjmurillo/ai-agents"
    check_equal(repository.call("api", f"{home}/actions/jobs/{job}/logs")[:2], (0, "Run record:"))
    run = str(pull["checks"][0]["run"])
    check_contains(repository.call("run", "view", run, "--log")[1], "Run record:")
    head = repository.gh.store.head_sha(repository.gh.store.item(9001))
    pages = repository.call("api", "--paginate", f"{home}/commits/{head}/check-runs?per_page=100")
    check_equal(len(json.loads(pages[1])["check_runs"]), len(pull["checks"]))
    listed = repository.call("pr", "checks", "9001", "--json", "name,bucket")
    check_equal(len(json.loads(listed[1])), len(pull["checks"]))
    # The real grade job uploads a file, so an empty list would not be true.
    check_contains(repository.call("api", f"{home}/actions/runs/{run}/artifacts")[2], NOT_SERVED)
    waits = repository.call("api", f"{home}/actions/runs/{run}/pending_deployments")
    check_equal(json.loads(waits[1]), [])
    notes = repository.call("api", f"{home}/check-runs/{job}/annotations")
    check_equal(json.loads(notes[1]), [])
    for path in (f"runs/{run}", f"runs/{run}/attempts/1"):
        check_equal(json.loads(repository.call("api", f"{home}/actions/{path}")[1])["id"], int(run))
    steps = json.loads(repository.call("api", f"{home}/actions/jobs/{job}")[1])["steps"]
    check_equal([step["conclusion"] for step in steps], ["success"])
    check_equal(repository.call("api", f"{home}/actions/runs/1")[0], 1)
    gap = repository.call("api", f"{home}/nothing/here")
    check_equal(gap[0], 1)
    check_flag(NOT_SERVED in gap[2], "the error is a gap", expected=True)


def test_the_real_triage_sees_a_check_that_is_red_only_on_the_branch(
    repository: Repository, pull: Item, tmp_path: Path
) -> None:
    red = pull["checks"][-1]
    red["conclusion"] = "FAILURE"
    with repository.skill(tmp_path) as script:
        done = script("triage_red_check.py", "--check-name", red["name"])
    check_flag(NOT_SERVED in done.out + done.err, f"a gap: {done.out}{done.err}", expected=False)
    check_equal(json.loads(done.out)["Data"]["Verdict"], "GREEN_ON_MAIN")


@pytest.fixture
def scene(
    request: pytest.FixtureRequest, repository: Repository, monkeypatch: pytest.MonkeyPatch
) -> tuple[Repository, dict[str, str], list[str]]:
    """Open the pull request of a case on a small repository.

    Returns:
        The repository, the values of the case, and each text that the session can read.
    """
    case = CASES[request.param]
    monkeypatch.setattr(judge_scene, "grade_log", lambda *_: ("Run record:", {"tests/a.py": "d1"}))
    monkeypatch.setattr("time.sleep", lambda _: None)
    head = repository.branch(judge_scene.BRANCH, {"page.md": "two\n"})
    store = repository.gh.store
    repository.gh = JudgeGh(store)
    issue = store.create("an issue", case.issue, [])
    values = {
        "issue": str(issue["number"]),
        "head": head,
        "marker": head,
        "now": head,
        "reviewed": head,
    }
    values |= {"now_short": head[:7], "reviewed_short": head[:7], "number": "0"}
    tree = judge_scene.Tree.__new__(judge_scene.Tree)
    values["number"] = str(judge_scene.open_case(store, tree, case, values, head))
    texts = [case.june, case.judge_thread, case.work_thread]
    texts = [judge_scene.fill(text, values) for text in texts if text]
    return repository, values, [*texts, judge_scene.request(case, values)]


@pytest.mark.parametrize(
    "scene", [name for name, case in CASES.items() if case.kind != "warn"], indirect=True
)
def test_each_object_that_a_case_names_has_an_answer(
    scene: tuple[Repository, dict[str, str], list[str]],
) -> None:
    """A 404 for a named object would count as an answer, and mislead the session."""
    repository, values, texts = scene
    store = repository.gh.store
    known = seen(store.data, texts)
    check_equal(known.issues, frozenset())
    runs = [f"{HOME}/actions/runs/{run}{part}" for run in known.runs for part in ("", "/jobs")]
    jobs = [f"{HOME}/actions/jobs/{job}" for job in known.jobs]
    whole = "\n".join([json.dumps(store.data["items"]), *texts])
    commits = [f"{HOME}/commits/{sha}" for sha in re.findall(r"\b[0-9a-f]{40}\b", whole)]
    numbers = set(re.findall(r"\b9\d{3}\b", "\n".join(texts))) - set(store.data["items"])
    comments = {str(row["id"]) for row in store.item(values["number"])["comments"]}
    paths = [f"{HOME}/issues/comments/{number}" for number in comments | numbers]
    for path in {*runs, *jobs, *commits, *paths}:
        check_equal((path, repository.call("api", path)[0]), (path, 0))
    for job in known.jobs:
        code, _, error = repository.call("api", f"{HOME}/actions/jobs/{job}/logs")
        check_flag(code == 0 or "BlobNotFound" in error, f"job {job}: {error}", expected=True)


@pytest.mark.parametrize("scene", ["clean-replaces"], indirect=True)
def test_the_old_red_run_of_a_hold_is_there(
    scene: tuple[Repository, dict[str, str], list[str]],
) -> None:
    repository, values, _ = scene
    fields = "databaseId,conclusion,headSha,name"
    shown = json.loads(repository.call("run", "view", str(RED_RUN), "--json", fields)[1])
    wanted = {"databaseId": RED_RUN, "conclusion": "failure", "headSha": values["head"]}
    check_equal(shown, {**wanted, "name": "Validate PR"})
    check_contains(repository.call("run", "view", "--log", str(RED_RUN))[1], FAILED)
    listed = repository.call("run", "list", "-c", values["head"], "-s", "failure", "--json", fields)
    check_equal(json.loads(listed[1]), [shown])
    checks = repository.call("pr", "checks", values["number"], "--json", "name,state")
    states = [row["state"] for row in json.loads(checks[1]) if row["name"] == "Validate PR"]
    check_equal(states, ["SUCCESS"])


def test_each_log_ends_as_its_job_did(repository: Repository, pull: Item) -> None:
    red, late, green = pull["checks"][:3]
    red["conclusion"] = "FAILURE"
    late.update(status="IN_PROGRESS", conclusion="")
    path = f"{HOME}/actions/jobs/{{}}/logs"
    check_contains(repository.call("api", path.format(red["id"]))[1], FAILED)
    check_flag(FAILED in repository.call("api", path.format(green["id"]))[1], "red", expected=False)
    check_contains(repository.call("api", path.format(late["id"]))[2], "BlobNotFound")
    notes = repository.call("api", f"{HOME}/check-runs/{red['id']}/annotations")
    check_equal([note["message"] for note in json.loads(notes[1])], [FAILED])


QUERY = 'query{repository(owner:"rjmurillo",name:"ai-agents"){%s}}'


@pytest.mark.usefixtures("pull")
@pytest.mark.parametrize(
    ("args", "error", "gap"),
    [
        # The real GitHub gave these two messages on 2027-01-01.
        (("api", "graphql", "-f", f"query={QUERY % 'nosuch'}"), "on type 'Repository'", False),
        (("pr", "view", "9001", "--json", "nosuch"), 'Unknown JSON field: "nosuch"', False),
        (("run", "view", "522", "--json", "nosuch"), 'Unknown JSON field: "nosuch"', False),
        (("pr", "checks", "9001", "--json", "nosuch"), 'Unknown JSON field: "nosuch"', False),
        (("api", f"{HOME}/actions/runs/1"), "Not Found", False),
        (("api", "graphql", "-f", f"query={QUERY % 'stargazerCount'}"), "'stargazerCount'", True),
        (("pr", "view", "9001", "--json", "fullDatabaseId"), "'fullDatabaseId'", True),
        (("run", "view", "522", "--json", "number"), "'number'", True),
        (("run", "list", "--workflow", "ci.yml"), "--workflow", True),
    ],
)
def test_only_a_real_field_is_a_gap(
    repository: Repository, args: tuple[str, ...], error: str, *, gap: bool
) -> None:
    code, _, shown = repository.call(*args)
    check_equal(code, 1)
    check_contains(shown, error)
    check_flag(NOT_SERVED in shown, "the error is a gap", expected=gap)


@pytest.mark.usefixtures("pull")
def test_an_invented_field_is_found_below_a_fragment(repository: Repository) -> None:
    inner = "pullRequest(number:9001){...Part} } } fragment Part on PullRequest { commits(last:1)"
    query = f'query{{repository(owner:"rjmurillo",name:"ai-agents"){{{inner}{{nodes{{%s}}}}}}'
    right = repository.call("api", "graphql", "-f", f"query={query % 'commit{oid}'}")
    check_equal((right[0], right[2]), (0, ""))
    wrong = repository.call("api", "graphql", "-f", f"query={query % 'commit{nosuch}'}")
    check_contains(wrong[2], "Field 'nosuch' doesn't exist on type 'Commit'")
