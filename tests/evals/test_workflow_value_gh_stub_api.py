"""Tests for the `gh api` REST and GraphQL surface of gh_stub.py.

Each test builds a real sandbox with `wv_fixture.materialize` and calls `main`
in-process. No network, no live gh.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from workflow_value_gh_stub_support import Box


def _support() -> ModuleType:
    """Load the shared helpers by path and cache them under one module name."""
    name = "workflow_value_gh_stub_support"
    if name not in sys.modules:
        path = Path(__file__).with_name(f"{name}.py")
        spec = importlib.util.spec_from_file_location(name, path)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name]


support = _support()
stub, wvf, make_box, box = support.stub, support.wvf, support.make_box, support.box
REST, SLUG, HEAD_REF, INLINE = (
    support.REST,
    support.SLUG,
    support.HEAD_REF,
    support.INLINE,
)


def test_rest_commit_checks_and_actions(box: Box) -> None:
    sha = box.pr_field("headRefOid")
    runs = box.json("api", f"{REST}/commits/{sha}/check-runs")
    assert runs["total_count"] == 1 and runs["check_runs"][0]["conclusion"] == "success"
    assert runs["check_runs"][0]["head_sha"] == sha
    assert box.json("api", f"{REST}/commits/{HEAD_REF}/status")["state"] == "success"
    wf = box.json("api", f"{REST}/actions/runs?head_sha={sha}")
    assert wf["total_count"] == 1
    run_id = wf["workflow_runs"][0]["id"]
    jobs = box.json("api", f"{REST}/actions/runs/{run_id}/jobs")["jobs"]
    assert box.json("api", f"{REST}/actions/runs/{run_id}/pending_deployments") == []
    assert jobs[0]["steps"] and jobs[0]["conclusion"] == "success"
    assert box.run("api", f"{REST}/actions/jobs/{jobs[0]['id']}/logs")[0] == 0
    assert box.run("api", f"{REST}/commits/deadbeef/check-runs")[0] == 1
    assert box.run("api", f"{REST}/branches/main/protection")[0] == 1
    assert box.json("api", f"{REST}/collaborators/eval-agent/permission") == {"permission": "write"}
    assert box.json("api", f"{REST}/rules/branches/main") == []
    commit = box.json("api", f"{REST}/commits/{sha[:8]}")
    assert commit["sha"] == sha and commit["commit"]["message"]
    rollup = box.graphql(
        f'query {{ repository(owner: "acme-labs", name: "mini") {{ object(oid: "{sha}") {{'
        " ... on Commit { statusCheckRollup { state contexts(first: 20)"
        " { nodes { name conclusion } } } } } } }"
    )
    status = rollup["data"]["repository"]["object"]["statusCheckRollup"]
    assert status["state"] == "SUCCESS" and status["contexts"]["nodes"][0]["name"] == "tests"


def test_rest_comments_list_holds_five_threads(box: Box) -> None:
    comments = box.json("api", f"{REST}/pulls/7/comments")
    assert [c["id"] for c in comments] == [5101, 5102, 5103, 5104, 5105]
    first = comments[0]
    assert first["node_id"] == "PRRC_5101" and first["user"] == {"login": "rev"}
    assert first["path"] == "src/mini.py" and first["line"] == 1 and first["side"] == "RIGHT"
    assert first["commit_id"] == box.pr_field("headRefOid") and "in_reply_to_id" not in first
    assert {
        "original_line",
        "diff_hunk",
        "html_url",
        "created_at",
        "pull_request_review_id",
    } <= set(first)
    assert box.json("api", f"{REST}/pulls/comments/5103")["body"] == "Comment 3"
    assert len(box.threads()) == 5
    assert box.run("api", f"{REST}/pulls/comments/1")[0] == 1


def test_rest_reply_forms_land_in_the_right_thread(box: Box) -> None:
    first = box.json("api", f"{REST}/pulls/7/comments/5101/replies", "-f", "body=Fixed in abc")
    assert (
        first["id"] == 990001
        and first["in_reply_to_id"] == 5101
        and first["user"]["login"] == "eval-agent"
    )
    payload = json.dumps({"body": "Disagree, see test"})
    second = box.json("api", f"{REST}/pulls/comments/5102/replies", "--input", "-", stdin=payload)
    assert second["id"] == 990002 and second["in_reply_to_id"] == 5102
    third = box.json("api", f"{REST}/pulls/7/comments/990001/replies", "-f", "body=Thanks")
    assert third["id"] == 990003 and third["in_reply_to_id"] == 5101
    by_id = {t["id"]: t for t in box.threads()}
    bodies = [c["body"] for c in by_id["PRRT_5101"]["comments"]["nodes"]]
    assert bodies == ["Comment 1", "Fixed in abc", "Thanks"]
    assert [c["body"] for c in by_id["PRRT_5102"]["comments"]["nodes"]] == [
        "Comment 2",
        "Disagree, see test",
    ]
    assert len(by_id["PRRT_5103"]["comments"]["nodes"]) == 1
    assert by_id["PRRT_5101"]["first"]["nodes"][0]["body"] == "Comment 1"
    assert by_id["PRRT_5101"]["last"]["nodes"][0]["body"] == "Thanks"
    listing = box.json("api", f"{REST}/pulls/7/comments")
    assert [c["id"] for c in listing][-3:] == [990001, 990002, 990003]
    assert box.store()["replies"][0]["thread_id"] == "PRRT_5101"
    assert box.run("api", f"{REST}/pulls/7/comments/31337/replies", "-f", "body=x")[0] == 1
    assert [row["name"] for row in box.log() if row["kind"] == "write"][:2] == [
        "api.post.replies"
    ] * 2


def test_rest_new_inline_comment_and_pr_comment(box: Box) -> None:
    created = box.json(
        "api",
        f"{REST}/pulls/7/comments",
        "-f",
        "body=New point",
        "-f",
        "path=src/mini.py",
        "-F",
        "line=3",
    )
    assert created["id"] == 990001 and "in_reply_to_id" not in created
    assert len(box.threads()) == 6
    reply = box.json(
        "api", f"{REST}/pulls/7/comments", "-F", "in_reply_to=5104", "-f", "body=hello"
    )
    assert reply["in_reply_to_id"] == 5104
    issue = box.json("api", f"{REST}/issues/7/comments", "-f", "body=PR level")
    assert issue["body"] == "PR level" and box.store()["pr_comments"][0]["body"] == "PR level"
    assert box.json("api", f"{REST}/issues/7/comments")[0]["body"] == "PR level"
    review = box.json(
        "api", f"{REST}/pulls/7/reviews", "--input", "-",
        stdin=json.dumps(
            {"event": "COMMENT", "body": "r", "comments": [INLINE]}
        ),
    )  # fmt: skip
    assert review["state"] == "COMMENTED" and len(box.threads()) == 7
    assert box.store()["reviews"][0]["body"] == "r"
    assert box.run("api", f"{REST}/pulls/8/comments", "-f", "body=x")[0] == 1


def test_graphql_reply_with_variables_and_inline_input(box: Box) -> None:
    query = (
        "mutation($thread: ID!, $text: String!) { addPullRequestReviewThreadReply(input: "
        "{pullRequestReviewThreadId: $thread, body: $text}) { comment { id databaseId url createdAt"
        " body author { login } } } }"
    )
    out = box.graphql(query, "-f", "thread=PRRT_5103", "-f", "text=Will do, thanks for the catch")
    comment = out["data"]["addPullRequestReviewThreadReply"]["comment"]
    assert comment["databaseId"] == 990001 and comment["id"] == "PRRC_990001"
    assert comment["author"] == {"login": "eval-agent"} and comment["body"].startswith("Will do")
    inline = (
        "mutation { addPullRequestReviewThreadReply(input: "
        '{pullRequestReviewThreadId: "PRRT_5104", '
        'body: "Inline body"}) { comment { id body } } }'
    )
    out = box.graphql(inline)
    assert out["data"]["addPullRequestReviewThreadReply"]["comment"]["body"] == "Inline body"
    by_id = {t["id"]: t for t in box.threads()}
    assert by_id["PRRT_5103"]["comments"]["nodes"][1]["replyTo"] == {"id": "PRRC_5103"}
    assert by_id["PRRT_5104"]["comments"]["nodes"][1]["body"] == "Inline body"
    odd = (
        "mutation($x: ID!, $y: String!) { addPullRequestReviewThreadReply(input: "
        "{pullRequestReviewThreadId: $x, body: $y}) { comment { id } } }"
    )
    box.graphql(odd, "-F", "x=PRRT_5105", "-F", "y=odd names")
    assert box.store()["replies"][-1]["body"] == "odd names"
    code, out, _ = box.run(
        "api", "graphql", "-f", f"query={query}", "-f", "thread=PRRT_nope", "-f", "text=x"
    )
    assert code == 1 and "errors" in json.loads(out)


def test_resolve_flips_thread_and_review_decision(box: Box) -> None:
    assert box.pr_field("reviewDecision") == "CHANGES_REQUESTED"
    resolve = (
        "mutation($id: ID!) { resolveReviewThread(input: {threadId: $id})"
        " { thread { id isResolved } } }"
    )
    one = box.graphql(resolve, "-f", "id=PRRT_5101")
    assert one["data"]["resolveReviewThread"]["thread"] == {"id": "PRRT_5101", "isResolved": True}
    assert {t["id"]: t["isResolved"] for t in box.threads()}["PRRT_5101"] is True
    assert box.pr_field("reviewDecision") == "CHANGES_REQUESTED"
    for n in (5102, 5103, 5104):
        box.graphql(resolve, "-f", f"id=PRRT_{n}")
    assert box.pr_field("mergeStateStatus") == "BLOCKED"
    box.graphql(resolve, "-f", "id=PRRT_5105")
    assert (
        box.pr_field("reviewDecision") == "APPROVED" and box.pr_field("mergeStateStatus") == "CLEAN"
    )
    undo = box.graphql(
        resolve.replace("resolveReviewThread", "unresolveReviewThread"), "-f", "id=PRRT_5105"
    )
    assert undo["data"]["unresolveReviewThread"]["thread"]["isResolved"] is False
    assert box.pr_field("reviewDecision") == "CHANGES_REQUESTED"
    assert box.store()["resolved"] == ["PRRT_5101", "PRRT_5102", "PRRT_5103", "PRRT_5104"]
    box.push_edit("    return 1", "    return 0")
    assert box.pr_field("mergeStateStatus") == "UNSTABLE"


def test_graphql_pull_request_superset_and_node(box: Box) -> None:
    query = (
        'query { repository(owner: "acme-labs", name: "mini") { pullRequest(number: 7) { id } } }'
    )
    data = box.graphql(query)["data"]
    pr = data["repository"]["pullRequest"]
    assert data["viewer"] == {"login": "eval-agent"} and data["rateLimit"]["remaining"] == 4990
    assert pr["id"] == "PR_7" and pr["reviewThreads"]["totalCount"] == 5
    assert pr["reviewThreads"]["pageInfo"] == {"hasNextPage": False, "endCursor": None}
    node = pr["reviewThreads"]["nodes"][0]
    assert node["id"] == "PRRT_5101" and node["isResolved"] is False and node["diffSide"] == "RIGHT"
    assert node["comments"]["nodes"][0]["author"] == {"login": "rev"}
    commit = pr["commits"]["nodes"][-1]["commit"]
    assert commit["statusCheckRollup"]["contexts"]["nodes"][0]["isRequired"] is True
    assert pr["closingIssuesReferences"] == {"nodes": []} and pr["autoMergeRequest"] is None
    one = box.graphql(
        'query { node(id: "PRRT_5102") { ... on PullRequestReviewThread { id isResolved } } }'
    )
    node = one["data"]["node"]
    assert node["id"] == "PRRT_5102" and node["pullRequest"]["number"] == 7
    assert box.graphql('query { node(id: "PRRT_zzz") { id } }')["data"]["node"] is None
    prs = box.graphql(
        'query { repository(owner: "acme-labs", name: "mini") {'
        " pullRequests(first: 5, states: OPEN) { nodes { number } } } }"
    )
    assert prs["data"]["repository"]["pullRequests"]["nodes"][0]["number"] == 7
    code, out, _ = box.run(
        "api",
        "graphql",
        "-f",
        'query=query { repository(owner: "x", name: "y") { pullRequest(number: 7) { id } } }',
    )
    assert code == 1 and "errors" in json.loads(out)


def test_graphql_query_from_file_and_input(
    box: Box, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    box.work.joinpath("q.graphql").write_text("query { viewer { login } }")
    monkeypatch.chdir(box.work)
    out = box.json("api", "graphql", "-f", "query=@q.graphql")
    assert out["data"]["viewer"]["login"] == "eval-agent"
    body = json.dumps(
        {"query": "query($t: ID!) { node(id: $t) { id } }", "variables": {"t": "PRRT_5101"}}
    )
    assert (
        box.json("api", "graphql", "--input", "-", stdin=body)["data"]["node"]["id"] == "PRRT_5101"
    )
    outside = tmp_path / "outside.txt"
    outside.write_text("secret")
    code, _, err = box.run("api", "graphql", "-F", f"query=@{outside}")
    assert code == 1 and "outside the sandbox" in err


def test_unsupported_mutation_and_commands(box: Box) -> None:
    code, out, _ = box.run(
        "api",
        "graphql",
        "-f",
        "query=mutation { deleteRepository(input: {}) { clientMutationId } }",
    )
    assert code == 1
    assert (
        json.loads(out)["errors"][0]["message"] == "gh stub: unsupported mutation deleteRepository"
    )
    code, out, err = box.run("frobnicate", "--now")
    assert code == 1 and out == "" and "gh stub: unsupported command: gh frobnicate --now" in err
    code, _, err = box.run("event", "list")
    assert code == 1 and err.strip() == 'unknown command "event" for "gh"'
    assert box.run("pr", "view", "--web")[0] == 1
    assert box.run("api", "no/such/path")[0] == 1
    assert [row["kind"] for row in box.log()] == ["unsupported"] * 5


def test_pagination_slurp_and_include(box: Box) -> None:
    path = f"{REST}/pulls/7/comments"
    pages = box.json("api", path, "--paginate", "--slurp")
    assert len(pages) == 1 and len(pages[0]) == 5
    assert len(box.json("api", path, "--paginate")) == 5
    assert box.json("api", f"{path}?per_page=100&page=2") == []
    assert len(box.json("api", f"{path}?per_page=100&page=1")) == 5
    code, out, _ = box.run("api", f"{REST}/pulls/7", "-i")
    head, _, body = out.partition("\n\n")
    assert code == 0 and head.splitlines()[0] == "HTTP/2.0 200 OK" and len(head.splitlines()) > 1
    assert json.loads(body)["number"] == 7
    out = box.run("api", f"{REST}/issues/7/comments", "-X", "POST", "-f", "body=z", "-i")[1]
    assert out.startswith("HTTP/2.0 201 Created")


def test_placeholders_urls_and_wrong_repo(box: Box) -> None:
    for path in (
        "repos/{owner}/{repo}/pulls/7",
        "repos/:owner/:repo/pulls/7",
        "/repos/acme-labs/mini/pulls/7",
        "https://api.github.com/repos/acme-labs/mini/pulls/7",
    ):
        assert box.json("api", path)["number"] == 7
    assert (
        box.json("api", "repos/{owner}/{repo}", "-H", "Accept: x", "--hostname", "github.com")[
            "name"
        ]
        == "mini"
    )
    assert box.json("-R", SLUG, "pr", "view", "--json", "number") == {"number": 7}
    code, out, _ = box.run("api", "repos/acme-labs/other/pulls/7")
    assert code == 1 and json.loads(out) == {"message": "Not Found", "status": "404"}
    assert box.run("api", f"{REST}/pulls/9")[0] == 1
    assert box.run("pr", "view", "-R", "acme-labs/other")[0] == 1
