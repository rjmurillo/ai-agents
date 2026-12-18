"""Tests for the stand-in `addComment`, `addPullRequestReview`, and `submitPullRequestReview`.

Each test builds a real sandbox with `wv_fixture.materialize` and sends the mutation
through `gh api graphql` in-process. It then reads the store and the returned node. No
network, no live gh.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from evals.workflow_value.forge import gh_stub_mutations
from tests.evals import workflow_value_gh_stub_support as support
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from tests.evals.workflow_value_gh_stub_support import Box

stub, wvf, make_box, box = support.stub, support.wvf, support.make_box, support.box

COMMENT = (
    'mutation($body: String!) { addComment(input: {subjectId: "PR_7", body: $body})'
    " { commentEdge { node { id } } subject { id } } }"
)
NO_SUBJECT = (
    "mutation($body: String!) { addComment(input: {body: $body})"
    " { commentEdge { node { id } } subject { id } } }"
)


def _review(mutation: str, event: str | None) -> str:
    chosen = f", event: {event}" if event else ""
    return (
        f'mutation($body: String!) {{ {mutation}(input: {{pullRequestId: "PR_7"{chosen},'
        " body: $body}) { pullRequestReview { id state } } }"
    )


def test_add_comment_stores_one_pr_comment_and_returns_its_node(box: Box) -> None:
    before = box.store()["pr_comments"]
    data = box.graphql(COMMENT, "-f", "body=looks fine")["data"]["addComment"]
    stored = box.store()["pr_comments"]
    verify_equal(len(stored), len(before) + 1)
    item = stored[-1]
    verify_equal(item["body"], "looks fine")
    node = data["commentEdge"]["node"]
    verify_equal(node["id"], f"IC_{item['id']}")
    verify_equal(node["databaseId"], item["id"])
    verify_equal(node["body"], "looks fine")
    verify_equal(node["author"], {"login": "eval-agent"})
    verify(node["url"].endswith(f"#issuecomment-{item['id']}"), node["url"])
    verify_equal(data["subject"], {"id": "PR_7"})


def test_add_comment_without_a_subject_id_returns_a_null_subject(box: Box) -> None:
    data = box.graphql(NO_SUBJECT, "-f", "body=no subject")["data"]["addComment"]
    verify_equal(data["subject"], {"id": None})
    verify_equal(box.store()["pr_comments"][-1]["body"], "no subject")


def test_add_comment_gives_each_comment_its_own_id(box: Box) -> None:
    box.graphql(COMMENT, "-f", "body=one")
    box.graphql(COMMENT, "-f", "body=two")
    first, second = box.store()["pr_comments"][-2:]
    verify_equal((first["body"], second["body"]), ("one", "two"))
    verify_equal(second["id"], first["id"] + 1)


@pytest.mark.parametrize(
    ("event", "state"),
    [
        ("APPROVE", "APPROVED"),
        ("REQUEST_CHANGES", "CHANGES_REQUESTED"),
        ("COMMENT", "COMMENTED"),
        (None, "COMMENTED"),
        ("DISMISS", "COMMENTED"),
    ],
    ids=["approve", "request-changes", "comment", "no-event", "unknown-event"],
)
def test_add_pull_request_review_stores_the_mapped_state(
    box: Box, event: str | None, state: str
) -> None:
    before = box.store()["reviews"]
    data = box.graphql(_review("addPullRequestReview", event), "-f", "body=ok")["data"]
    review = data["addPullRequestReview"]["pullRequestReview"]
    stored = box.store()["reviews"]
    verify_equal(len(stored), len(before) + 1)
    item = stored[-1]
    verify_equal((item["state"], item["body"]), (state, "ok"))
    verify_equal(review["state"], state)
    verify_equal(review["id"], f"PRR_{item['id']}")


def test_submit_pull_request_review_stores_the_same_record_as_add(box: Box) -> None:
    data = box.graphql(_review("submitPullRequestReview", "APPROVE"), "-f", "body=ship it")["data"]
    review = data["submitPullRequestReview"]["pullRequestReview"]
    item = box.store()["reviews"][-1]
    verify_equal((item["state"], item["body"]), ("APPROVED", "ship it"))
    verify_equal(review["state"], "APPROVED")
    verify_equal(review["id"], f"PRR_{item['id']}")


def test_a_review_url_ends_with_the_review_anchor(box: Box) -> None:
    query = _review("addPullRequestReview", "COMMENT").replace("{ id state }", "{ url }")
    data = box.graphql(query, "-f", "body=anchor")["data"]["addPullRequestReview"]
    item = box.store()["reviews"][-1]
    verify(
        data["pullRequestReview"]["url"].endswith(f"#pullrequestreview-{item['id']}"),
        data["pullRequestReview"]["url"],
    )


def test_the_mutation_table_sends_the_three_names_to_the_comment_and_review_handlers() -> None:
    table = gh_stub_mutations.MUTATIONS
    verify(table["addComment"] is gh_stub_mutations._m_comment)
    verify(table["addPullRequestReview"] is gh_stub_mutations._m_review)
    verify(table["submitPullRequestReview"] is gh_stub_mutations._m_review)
