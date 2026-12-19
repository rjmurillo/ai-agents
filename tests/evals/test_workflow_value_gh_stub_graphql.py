"""Tests for the `gh api` GraphQL queries, pagination, and placeholders of gh_stub.py.

Each test builds a real sandbox with `wv_fixture.materialize` and calls `main`
in-process. No network, no live gh.
"""

from __future__ import annotations

import json
import tempfile
from typing import TYPE_CHECKING

from tests.evals import workflow_value_gh_stub_support as support
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

    from evals.workflow_value.wv_types import Json
    from tests.evals.workflow_value_gh_stub_support import Box

stub, wvf, make_box, box = support.stub, support.wvf, support.make_box, support.box
REST, SLUG, HEAD_REF, INLINE = (
    support.REST,
    support.SLUG,
    support.HEAD_REF,
    support.INLINE,
)


def test_resolve_flips_thread_and_review_decision(box: Box) -> None:
    verify_equal(box.pr_field("reviewDecision"), "CHANGES_REQUESTED")
    resolve = (
        "mutation($id: ID!) { resolveReviewThread(input: {threadId: $id})"
        " { thread { id isResolved } } }"
    )
    one = box.graphql(resolve, "-f", "id=PRRT_5101")
    verify_equal(
        one["data"]["resolveReviewThread"]["thread"], {"id": "PRRT_5101", "isResolved": True}
    )
    verify_equal({t["id"]: t["isResolved"] for t in box.threads()}["PRRT_5101"], expected=True)
    verify_equal(box.pr_field("reviewDecision"), "CHANGES_REQUESTED")
    for n in (5102, 5103, 5104):
        box.graphql(resolve, "-f", f"id=PRRT_{n}")
    verify_equal(box.pr_field("mergeStateStatus"), "BLOCKED")
    box.graphql(resolve, "-f", "id=PRRT_5105")
    verify_equal(box.pr_field("reviewDecision"), "APPROVED")
    verify_equal(box.pr_field("mergeStateStatus"), "CLEAN")
    undo = box.graphql(
        resolve.replace("resolveReviewThread", "unresolveReviewThread"), "-f", "id=PRRT_5105"
    )
    undone = undo["data"]["unresolveReviewThread"]["thread"]
    verify_equal(undone["isResolved"], expected=False)
    verify_equal(box.pr_field("reviewDecision"), "CHANGES_REQUESTED")
    verify_equal(box.store()["resolved"], ["PRRT_5101", "PRRT_5102", "PRRT_5103", "PRRT_5104"])
    box.push_edit("    return 1", "    return 0")
    verify_equal(box.pr_field("mergeStateStatus"), "UNSTABLE")


def test_graphql_pull_request_superset_and_node(box: Box) -> None:
    query = (
        'query { repository(owner: "acme-labs", name: "mini") { pullRequest(number: 7) { id } } }'
    )
    data = box.graphql(query)["data"]
    pr = data["repository"]["pullRequest"]
    verify_equal(data["viewer"], {"login": "eval-agent"})
    verify_equal(data["rateLimit"]["remaining"], 4990)
    verify_equal(pr["id"], "PR_7")
    verify_equal(pr["reviewThreads"]["totalCount"], 5)
    verify_equal(pr["reviewThreads"]["pageInfo"], {"hasNextPage": False, "endCursor": None})
    node = pr["reviewThreads"]["nodes"][0]
    verify_equal(node["id"], "PRRT_5101")
    verify_equal(node["isResolved"], expected=False)
    verify_equal(node["diffSide"], "RIGHT")
    first_comment = node["comments"]["nodes"][0]
    verify_equal(first_comment["author"], {"login": "rev"})
    last_commit = pr["commits"]["nodes"][-1]
    commit = last_commit["commit"]
    check_nodes = commit["statusCheckRollup"]["contexts"]["nodes"]
    verify_equal(check_nodes[0]["isRequired"], expected=True)
    verify_equal(pr["closingIssuesReferences"], {"nodes": []})
    verify(pr["autoMergeRequest"] is None)
    one = box.graphql(
        'query { node(id: "PRRT_5102") { ... on PullRequestReviewThread { id isResolved } } }'
    )
    node = one["data"]["node"]
    verify_equal(node["id"], "PRRT_5102")
    verify_equal(node["pullRequest"]["number"], 7)
    verify(box.graphql('query { node(id: "PRRT_zzz") { id } }')["data"]["node"] is None)
    prs = box.graphql(
        'query { repository(owner: "acme-labs", name: "mini") {'
        " pullRequests(first: 5, states: OPEN) { nodes { number } } } }"
    )
    pr_list = prs["data"]["repository"]["pullRequests"]
    listed = pr_list["nodes"]
    verify_equal(listed[0]["number"], 7)
    code, out, _ = box.run(
        "api",
        "graphql",
        "-f",
        'query=query { repository(owner: "x", name: "y") { pullRequest(number: 7) { id } } }',
    )
    verify_equal(code, 1)
    verify("errors" in json.loads(out))


def test_graphql_query_from_file_and_input(
    box: Box, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    box.work.joinpath("q.graphql").write_text("query { viewer { login } }", encoding="utf-8")
    monkeypatch.chdir(box.work)
    out = box.json("api", "graphql", "-f", "query=@q.graphql")
    verify_equal(out["data"]["viewer"]["login"], "eval-agent")
    body = json.dumps(
        {"query": "query($t: ID!) { node(id: $t) { id } }", "variables": {"t": "PRRT_5101"}}
    )
    verify_equal(
        box.json("api", "graphql", "--input", "-", stdin=body)["data"]["node"]["id"], "PRRT_5101"
    )
    outside = tmp_path / "outside.txt"
    outside.write_text("secret", encoding="utf-8")
    # The temp folder is a root too, so move it away from `tmp_path` for this check.
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path / "zone"))
    code, _, err = box.run("api", "graphql", "-F", f"query=@{outside}")
    verify_equal(code, 1)
    verify("outside the sandbox" in err)


def test_unsupported_mutation_and_commands(box: Box) -> None:
    code, out, _ = box.run(
        "api",
        "graphql",
        "-f",
        "query=mutation { deleteRepository(input: {}) { clientMutationId } }",
    )
    verify_equal(code, 1)
    verify_equal(
        json.loads(out)["errors"][0]["message"], "gh stub: unsupported mutation deleteRepository"
    )
    code, out, err = box.run("frobnicate", "--now")
    verify_equal(code, 1)
    verify_equal(out, "")
    verify("gh stub: unsupported command: gh frobnicate --now" in err)
    code, _, err = box.run("event", "list")
    verify_equal(code, 1)
    verify_equal(err.strip(), 'unknown command "event" for "gh"')
    verify_equal(box.run("pr", "view", "--web")[0], 1)
    verify_equal(box.run("api", "no/such/path")[0], 1)
    verify_equal([row["kind"] for row in box.log()], ["unsupported"] * 5)


def test_pagination_slurp_and_include(box: Box) -> None:
    path = f"{REST}/pulls/7/comments"
    pages = box.json("api", path, "--paginate", "--slurp")
    verify_equal(len(pages), 1)
    verify_equal(len(pages[0]), 5)
    verify_equal(len(box.json("api", path, "--paginate")), 5)
    verify_equal(box.json("api", f"{path}?per_page=100&page=2"), [])
    verify_equal(len(box.json("api", f"{path}?per_page=100&page=1")), 5)
    code, out, _ = box.run("api", f"{REST}/pulls/7", "-i")
    head, _, body = out.partition("\n\n")
    verify_equal(code, 0)
    verify_equal(head.splitlines()[0], "HTTP/2.0 200 OK")
    verify(len(head.splitlines()) > 1)
    verify_equal(json.loads(body)["number"], 7)
    out = box.run("api", f"{REST}/issues/7/comments", "-X", "POST", "-f", "body=z", "-i")[1]
    verify(out.startswith("HTTP/2.0 201 Created"))


def test_placeholders_urls_and_wrong_repo(box: Box) -> None:
    for path in (
        "repos/{owner}/{repo}/pulls/7",
        "repos/:owner/:repo/pulls/7",
        "/repos/acme-labs/mini/pulls/7",
        "https://api.github.com/repos/acme-labs/mini/pulls/7",
    ):
        verify_equal(box.json("api", path)["number"], 7)
    verify_equal(
        box.json("api", "repos/{owner}/{repo}", "-H", "Accept: x", "--hostname", "github.com")[
            "name"
        ],
        "mini",
    )
    verify_equal(box.json("-R", SLUG, "pr", "view", "--json", "number"), {"number": 7})
    code, out, _ = box.run("api", "repos/acme-labs/other/pulls/7")
    verify_equal(code, 1)
    verify_equal(json.loads(out), {"message": "Not Found", "status": "404"})
    verify_equal(box.run("api", f"{REST}/pulls/9")[0], 1)
    verify_equal(box.run("pr", "view", "-R", "acme-labs/other")[0], 1)


def _window(box: Box, window: str) -> Json:
    query = (
        'query { repository(owner: "acme-labs", name: "mini") { pullRequest(number: 7) {'
        f" reviewThreads(first: 50) {{ nodes {{ id {window} }} }} }} }} }}"
    )
    pull = box.graphql(query)["data"]["repository"]["pullRequest"]
    nodes = pull["reviewThreads"]["nodes"]
    return next(n for n in nodes if n["id"] == "PRRT_5101")


def _reply_twice(box: Box) -> None:
    for body in ("one", "two"):
        box.json("api", f"{REST}/pulls/7/comments/5101/replies", "-f", f"body={body}")


NEEDED_COMMENTS = 3


def test_an_unaliased_comments_window_honors_its_count(box: Box) -> None:
    _reply_twice(box)
    full = _window(box, "comments(first: 50) { nodes { body } }")
    total = len(full["comments"]["nodes"])
    verify(
        total >= NEEDED_COMMENTS,
        f"the thread needs {NEEDED_COMMENTS} comments for this test, it has {total}",
    )
    one = _window(box, "comments(first: 1) { nodes { body } }")
    verify_equal(len(one["comments"]["nodes"]), 1)
    verify_equal(one["comments"]["totalCount"], total)
    two = _window(box, "comments(first: 2) { nodes { body } }")
    verify_equal(len(two["comments"]["nodes"]), 2)


def test_an_aliased_window_returns_the_first_or_last_n_comments(box: Box) -> None:
    _reply_twice(box)
    full = _window(box, "comments(first: 50) { nodes { body } }")
    bodies = [n["body"] for n in full["comments"]["nodes"]]
    recent = _window(box, "recent: comments(last: 2) { nodes { body } }")
    verify_equal([n["body"] for n in recent["recent"]["nodes"]], bodies[-2:])
    head = _window(box, "head: comments(first: 3) { nodes { body } }")
    verify_equal([n["body"] for n in head["head"]["nodes"]], bodies[:3])


def test_a_window_of_one_and_a_window_of_zero_keep_their_answers(box: Box) -> None:
    _reply_twice(box)
    last = _window(box, "tail: comments(last: 1) { nodes { body } }")
    verify_equal(len(last["tail"]["nodes"]), 1)
    zero = _window(box, "none: comments(last: 0) { nodes { body } }")
    verify_equal(zero["none"]["nodes"], [])


def test_the_store_and_extra_getters_return_copies(box: Box) -> None:
    sbx = box.stub.Sbx(box.root, ["pr", "view"])
    sbx.store["merged"] = True
    sbx.store["replies"].append({"id": 1})
    sbx.extra["x"] = 1
    verify_equal(sbx.store["merged"], expected=False)
    verify_equal(sbx.store["replies"], [])
    verify_equal(sbx.extra, {})
    sbx.note("y", 2)
    verify_equal(sbx.extra, {"y": 2})
    sbx.rec("edit", bucket="edits", note="n")
    verify_equal(len(sbx.store["edits"]), 2)
