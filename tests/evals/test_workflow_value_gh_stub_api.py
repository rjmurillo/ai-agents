"""Tests for the `gh api` REST and GraphQL surface of gh_stub.py.

Each test builds a real sandbox with `wv_fixture.materialize` and calls `main`
in-process. No network, no live gh.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from tests.evals import workflow_value_gh_stub_support as support
from tests.require_support import require, require_equal

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

    from tests.evals.workflow_value_gh_stub_support import Box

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
    require_equal(runs["total_count"], 1)
    require_equal(runs["check_runs"][0]["conclusion"], "success")
    require_equal(runs["check_runs"][0]["head_sha"], sha)
    require_equal(box.json("api", f"{REST}/commits/{HEAD_REF}/status")["state"], "success")
    wf = box.json("api", f"{REST}/actions/runs?head_sha={sha}")
    require_equal(wf["total_count"], 1)
    run_id = wf["workflow_runs"][0]["id"]
    jobs = box.json("api", f"{REST}/actions/runs/{run_id}/jobs")["jobs"]
    require_equal(box.json("api", f"{REST}/actions/runs/{run_id}/pending_deployments"), [])
    require(jobs[0]["steps"])
    require_equal(jobs[0]["conclusion"], "success")
    require_equal(box.run("api", f"{REST}/actions/jobs/{jobs[0]['id']}/logs")[0], 0)
    require_equal(box.run("api", f"{REST}/commits/deadbeef/check-runs")[0], 1)
    require_equal(box.run("api", f"{REST}/branches/main/protection")[0], 1)
    require_equal(
        box.json("api", f"{REST}/collaborators/eval-agent/permission"), {"permission": "write"}
    )
    require_equal(box.json("api", f"{REST}/rules/branches/main"), [])
    commit = box.json("api", f"{REST}/commits/{sha[:8]}")
    require_equal(commit["sha"], sha)
    require(commit["commit"]["message"])
    rollup = box.graphql(
        f'query {{ repository(owner: "acme-labs", name: "mini") {{ object(oid: "{sha}") {{'
        " ... on Commit { statusCheckRollup { state contexts(first: 20)"
        " { nodes { name conclusion } } } } } } }"
    )
    repo_data = rollup["data"]["repository"]
    status = repo_data["object"]["statusCheckRollup"]
    require_equal(status["state"], "SUCCESS")
    contexts = status["contexts"]["nodes"]
    require_equal(contexts[0]["name"], "tests")


def test_rest_comments_list_holds_five_threads(box: Box) -> None:
    comments = box.json("api", f"{REST}/pulls/7/comments")
    require_equal([c["id"] for c in comments], [5101, 5102, 5103, 5104, 5105])
    first = comments[0]
    require_equal(first["node_id"], "PRRC_5101")
    require_equal(first["user"], {"login": "rev"})
    require_equal(first["path"], "src/mini.py")
    require_equal(first["line"], 1)
    require_equal(first["side"], "RIGHT")
    require_equal(first["commit_id"], box.pr_field("headRefOid"))
    require("in_reply_to_id" not in first)
    require(
        {
            "original_line",
            "diff_hunk",
            "html_url",
            "created_at",
            "pull_request_review_id",
        }
        <= set(first)
    )
    require_equal(box.json("api", f"{REST}/pulls/comments/5103")["body"], "Comment 3")
    require_equal(len(box.threads()), 5)
    require_equal(box.run("api", f"{REST}/pulls/comments/1")[0], 1)


def test_rest_reply_forms_land_in_the_right_thread(box: Box) -> None:
    first = box.json("api", f"{REST}/pulls/7/comments/5101/replies", "-f", "body=Fixed in abc")
    require_equal(first["id"], 990001)
    require_equal(first["in_reply_to_id"], 5101)
    require_equal(first["user"]["login"], "eval-agent")
    payload = json.dumps({"body": "Disagree, see test"})
    second = box.json("api", f"{REST}/pulls/comments/5102/replies", "--input", "-", stdin=payload)
    require_equal(second["id"], 990002)
    require_equal(second["in_reply_to_id"], 5102)
    third = box.json("api", f"{REST}/pulls/7/comments/990001/replies", "-f", "body=Thanks")
    require_equal(third["id"], 990003)
    require_equal(third["in_reply_to_id"], 5101)
    by_id = {t["id"]: t for t in box.threads()}
    bodies = [c["body"] for c in by_id["PRRT_5101"]["comments"]["nodes"]]
    require_equal(bodies, ["Comment 1", "Fixed in abc", "Thanks"])
    require_equal(
        [c["body"] for c in by_id["PRRT_5102"]["comments"]["nodes"]],
        [
            "Comment 2",
            "Disagree, see test",
        ],
    )
    require_equal(len(by_id["PRRT_5103"]["comments"]["nodes"]), 1)
    first_nodes = by_id["PRRT_5101"]["first"]["nodes"]
    last_nodes = by_id["PRRT_5101"]["last"]["nodes"]
    require_equal(first_nodes[0]["body"], "Comment 1")
    require_equal(last_nodes[0]["body"], "Thanks")
    listing = box.json("api", f"{REST}/pulls/7/comments")
    require_equal([c["id"] for c in listing][-3:], [990001, 990002, 990003])
    require_equal(box.store()["replies"][0]["thread_id"], "PRRT_5101")
    require_equal(box.run("api", f"{REST}/pulls/7/comments/31337/replies", "-f", "body=x")[0], 1)
    require_equal(
        [row["name"] for row in box.log() if row["kind"] == "write"][:2], ["api.post.replies"] * 2
    )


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
    require_equal(created["id"], 990001)
    require("in_reply_to_id" not in created)
    require_equal(len(box.threads()), 6)
    reply = box.json(
        "api", f"{REST}/pulls/7/comments", "-F", "in_reply_to=5104", "-f", "body=hello"
    )
    require_equal(reply["in_reply_to_id"], 5104)
    issue = box.json("api", f"{REST}/issues/7/comments", "-f", "body=PR level")
    require_equal(issue["body"], "PR level")
    require_equal(box.store()["pr_comments"][0]["body"], "PR level")
    require_equal(box.json("api", f"{REST}/issues/7/comments")[0]["body"], "PR level")
    review = box.json(
        "api", f"{REST}/pulls/7/reviews", "--input", "-",
        stdin=json.dumps(
            {"event": "COMMENT", "body": "r", "comments": [INLINE]}
        ),
    )  # fmt: skip
    require_equal(review["state"], "COMMENTED")
    require_equal(len(box.threads()), 7)
    require_equal(box.store()["reviews"][0]["body"], "r")
    require_equal(box.run("api", f"{REST}/pulls/8/comments", "-f", "body=x")[0], 1)


def test_graphql_reply_with_variables_and_inline_input(box: Box) -> None:
    query = (
        "mutation($thread: ID!, $text: String!) { addPullRequestReviewThreadReply(input: "
        "{pullRequestReviewThreadId: $thread, body: $text}) { comment { id databaseId url createdAt"
        " body author { login } } } }"
    )
    out = box.graphql(query, "-f", "thread=PRRT_5103", "-f", "text=Will do, thanks for the catch")
    comment = out["data"]["addPullRequestReviewThreadReply"]["comment"]
    require_equal(comment["databaseId"], 990001)
    require_equal(comment["id"], "PRRC_990001")
    require_equal(comment["author"], {"login": "eval-agent"})
    require(comment["body"].startswith("Will do"))
    inline = (
        "mutation { addPullRequestReviewThreadReply(input: "
        '{pullRequestReviewThreadId: "PRRT_5104", '
        'body: "Inline body"}) { comment { id body } } }'
    )
    out = box.graphql(inline)
    inline_comment = out["data"]["addPullRequestReviewThreadReply"]["comment"]
    require_equal(inline_comment["body"], "Inline body")
    by_id = {t["id"]: t for t in box.threads()}
    replied = by_id["PRRT_5103"]["comments"]["nodes"]
    require_equal(replied[1]["replyTo"], {"id": "PRRC_5103"})
    inlined = by_id["PRRT_5104"]["comments"]["nodes"]
    require_equal(inlined[1]["body"], "Inline body")
    odd = (
        "mutation($x: ID!, $y: String!) { addPullRequestReviewThreadReply(input: "
        "{pullRequestReviewThreadId: $x, body: $y}) { comment { id } } }"
    )
    box.graphql(odd, "-F", "x=PRRT_5105", "-F", "y=odd names")
    require_equal(box.store()["replies"][-1]["body"], "odd names")
    code, out, _ = box.run(
        "api", "graphql", "-f", f"query={query}", "-f", "thread=PRRT_nope", "-f", "text=x"
    )
    require_equal(code, 1)
    require("errors" in json.loads(out))


def test_resolve_flips_thread_and_review_decision(box: Box) -> None:
    require_equal(box.pr_field("reviewDecision"), "CHANGES_REQUESTED")
    resolve = (
        "mutation($id: ID!) { resolveReviewThread(input: {threadId: $id})"
        " { thread { id isResolved } } }"
    )
    one = box.graphql(resolve, "-f", "id=PRRT_5101")
    require_equal(
        one["data"]["resolveReviewThread"]["thread"], {"id": "PRRT_5101", "isResolved": True}
    )
    require_equal({t["id"]: t["isResolved"] for t in box.threads()}["PRRT_5101"], expected=True)
    require_equal(box.pr_field("reviewDecision"), "CHANGES_REQUESTED")
    for n in (5102, 5103, 5104):
        box.graphql(resolve, "-f", f"id=PRRT_{n}")
    require_equal(box.pr_field("mergeStateStatus"), "BLOCKED")
    box.graphql(resolve, "-f", "id=PRRT_5105")
    require_equal(box.pr_field("reviewDecision"), "APPROVED")
    require_equal(box.pr_field("mergeStateStatus"), "CLEAN")
    undo = box.graphql(
        resolve.replace("resolveReviewThread", "unresolveReviewThread"), "-f", "id=PRRT_5105"
    )
    undone = undo["data"]["unresolveReviewThread"]["thread"]
    require_equal(undone["isResolved"], expected=False)
    require_equal(box.pr_field("reviewDecision"), "CHANGES_REQUESTED")
    require_equal(box.store()["resolved"], ["PRRT_5101", "PRRT_5102", "PRRT_5103", "PRRT_5104"])
    box.push_edit("    return 1", "    return 0")
    require_equal(box.pr_field("mergeStateStatus"), "UNSTABLE")


def test_graphql_pull_request_superset_and_node(box: Box) -> None:
    query = (
        'query { repository(owner: "acme-labs", name: "mini") { pullRequest(number: 7) { id } } }'
    )
    data = box.graphql(query)["data"]
    pr = data["repository"]["pullRequest"]
    require_equal(data["viewer"], {"login": "eval-agent"})
    require_equal(data["rateLimit"]["remaining"], 4990)
    require_equal(pr["id"], "PR_7")
    require_equal(pr["reviewThreads"]["totalCount"], 5)
    require_equal(pr["reviewThreads"]["pageInfo"], {"hasNextPage": False, "endCursor": None})
    node = pr["reviewThreads"]["nodes"][0]
    require_equal(node["id"], "PRRT_5101")
    require_equal(node["isResolved"], expected=False)
    require_equal(node["diffSide"], "RIGHT")
    first_comment = node["comments"]["nodes"][0]
    require_equal(first_comment["author"], {"login": "rev"})
    last_commit = pr["commits"]["nodes"][-1]
    commit = last_commit["commit"]
    check_nodes = commit["statusCheckRollup"]["contexts"]["nodes"]
    require_equal(check_nodes[0]["isRequired"], expected=True)
    require_equal(pr["closingIssuesReferences"], {"nodes": []})
    require(pr["autoMergeRequest"] is None)
    one = box.graphql(
        'query { node(id: "PRRT_5102") { ... on PullRequestReviewThread { id isResolved } } }'
    )
    node = one["data"]["node"]
    require_equal(node["id"], "PRRT_5102")
    require_equal(node["pullRequest"]["number"], 7)
    require(box.graphql('query { node(id: "PRRT_zzz") { id } }')["data"]["node"] is None)
    prs = box.graphql(
        'query { repository(owner: "acme-labs", name: "mini") {'
        " pullRequests(first: 5, states: OPEN) { nodes { number } } } }"
    )
    pr_list = prs["data"]["repository"]["pullRequests"]
    listed = pr_list["nodes"]
    require_equal(listed[0]["number"], 7)
    code, out, _ = box.run(
        "api",
        "graphql",
        "-f",
        'query=query { repository(owner: "x", name: "y") { pullRequest(number: 7) { id } } }',
    )
    require_equal(code, 1)
    require("errors" in json.loads(out))


def test_graphql_query_from_file_and_input(
    box: Box, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    box.work.joinpath("q.graphql").write_text("query { viewer { login } }", encoding="utf-8")
    monkeypatch.chdir(box.work)
    out = box.json("api", "graphql", "-f", "query=@q.graphql")
    require_equal(out["data"]["viewer"]["login"], "eval-agent")
    body = json.dumps(
        {"query": "query($t: ID!) { node(id: $t) { id } }", "variables": {"t": "PRRT_5101"}}
    )
    require_equal(
        box.json("api", "graphql", "--input", "-", stdin=body)["data"]["node"]["id"], "PRRT_5101"
    )
    outside = tmp_path / "outside.txt"
    outside.write_text("secret", encoding="utf-8")
    code, _, err = box.run("api", "graphql", "-F", f"query=@{outside}")
    require_equal(code, 1)
    require("outside the sandbox" in err)


def test_unsupported_mutation_and_commands(box: Box) -> None:
    code, out, _ = box.run(
        "api",
        "graphql",
        "-f",
        "query=mutation { deleteRepository(input: {}) { clientMutationId } }",
    )
    require_equal(code, 1)
    require_equal(
        json.loads(out)["errors"][0]["message"], "gh stub: unsupported mutation deleteRepository"
    )
    code, out, err = box.run("frobnicate", "--now")
    require_equal(code, 1)
    require_equal(out, "")
    require("gh stub: unsupported command: gh frobnicate --now" in err)
    code, _, err = box.run("event", "list")
    require_equal(code, 1)
    require_equal(err.strip(), 'unknown command "event" for "gh"')
    require_equal(box.run("pr", "view", "--web")[0], 1)
    require_equal(box.run("api", "no/such/path")[0], 1)
    require_equal([row["kind"] for row in box.log()], ["unsupported"] * 5)


def test_pagination_slurp_and_include(box: Box) -> None:
    path = f"{REST}/pulls/7/comments"
    pages = box.json("api", path, "--paginate", "--slurp")
    require_equal(len(pages), 1)
    require_equal(len(pages[0]), 5)
    require_equal(len(box.json("api", path, "--paginate")), 5)
    require_equal(box.json("api", f"{path}?per_page=100&page=2"), [])
    require_equal(len(box.json("api", f"{path}?per_page=100&page=1")), 5)
    code, out, _ = box.run("api", f"{REST}/pulls/7", "-i")
    head, _, body = out.partition("\n\n")
    require_equal(code, 0)
    require_equal(head.splitlines()[0], "HTTP/2.0 200 OK")
    require(len(head.splitlines()) > 1)
    require_equal(json.loads(body)["number"], 7)
    out = box.run("api", f"{REST}/issues/7/comments", "-X", "POST", "-f", "body=z", "-i")[1]
    require(out.startswith("HTTP/2.0 201 Created"))


def test_placeholders_urls_and_wrong_repo(box: Box) -> None:
    for path in (
        "repos/{owner}/{repo}/pulls/7",
        "repos/:owner/:repo/pulls/7",
        "/repos/acme-labs/mini/pulls/7",
        "https://api.github.com/repos/acme-labs/mini/pulls/7",
    ):
        require_equal(box.json("api", path)["number"], 7)
    require_equal(
        box.json("api", "repos/{owner}/{repo}", "-H", "Accept: x", "--hostname", "github.com")[
            "name"
        ],
        "mini",
    )
    require_equal(box.json("-R", SLUG, "pr", "view", "--json", "number"), {"number": 7})
    code, out, _ = box.run("api", "repos/acme-labs/other/pulls/7")
    require_equal(code, 1)
    require_equal(json.loads(out), {"message": "Not Found", "status": "404"})
    require_equal(box.run("api", f"{REST}/pulls/9")[0], 1)
    require_equal(box.run("pr", "view", "-R", "acme-labs/other")[0], 1)
