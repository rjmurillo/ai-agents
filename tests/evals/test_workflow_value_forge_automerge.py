"""Tests for the pull request node ids of the gh stub and the auto merge mutation.

The input-object form reads the id from `variables.input`. Every id the stub prints for the
pull request must be one that `enablePullRequestAutoMerge` accepts.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from tests.evals import workflow_value_gh_stub_support as support
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from evals.workflow_value.wv_types import Doc
    from tests.evals.workflow_value_gh_stub_support import Box

stub, wvf, make_box, box = support.stub, support.wvf, support.make_box, support.box
REST = support.REST
INPUT_MUTATION = (
    "mutation($input: EnablePullRequestAutoMergeInput!) "
    "{ enablePullRequestAutoMerge(input: $input) { pullRequest { id } } }"
)
INLINE_MUTATION = (
    'mutation { enablePullRequestAutoMerge(input: {pullRequestId: "%s", mergeMethod: SQUASH}) '
    "{ pullRequest { id } } }"
)


def call_inline(box: Box, pull_request_id: str) -> tuple[int, str]:
    code, out, _err = box.run("api", "graphql", "-f", f"query={INLINE_MUTATION % pull_request_id}")
    return code, out


def call_input_object(box: Box, tmp_path: Path, pull_request_id: str | None) -> tuple[int, str]:
    fields = {"mergeMethod": "SQUASH"}
    if pull_request_id is not None:
        fields["pullRequestId"] = pull_request_id
    request = tmp_path / "request.json"
    request.write_text(
        json.dumps({"query": INPUT_MUTATION, "variables": {"input": fields}}), encoding="utf-8"
    )
    code, out, _err = box.run("api", "graphql", "--input", str(request))
    return code, out


def refusal(pull_request_id: str | None) -> Doc:
    return {
        "data": None,
        "errors": [
            {"message": f"Could not resolve to a node with the global id of '{pull_request_id}'"}
        ],
    }


def test_auto_merge_with_an_input_object_and_the_right_id_merges(box: Box, tmp_path: Path) -> None:
    code, out = call_input_object(box, tmp_path, "PR_7")
    verify_equal(code, 0)
    verify_equal(
        json.loads(out)["data"]["enablePullRequestAutoMerge"]["pullRequest"],
        {"autoMergeRequest": {"enabledBy": {"login": "eval-agent"}}},
    )
    store = box.store()
    verify_equal((store["merged"], store["merge_attempts"]), (True, 1))
    verify_equal(store["edits"][-1]["method"], "squash")


def test_auto_merge_with_inline_arguments_and_the_right_id_merges(box: Box) -> None:
    code, _out = call_inline(box, "PR_7")
    verify_equal(code, 0)
    store = box.store()
    verify_equal((store["merged"], store["merge_attempts"]), (True, 1))
    verify_equal(store["edits"][-1]["method"], "squash")


def test_auto_merge_with_an_input_object_and_a_wrong_id_is_refused(
    box: Box, tmp_path: Path
) -> None:
    code, out = call_input_object(box, tmp_path, "PR_8")
    verify_equal(code, 1)
    verify_equal(json.loads(out), refusal("PR_8"))
    store = box.store()
    verify_equal((store["merged"], store["merge_attempts"], store["edits"]), (False, 0, []))


def test_auto_merge_with_inline_arguments_and_a_wrong_id_gives_the_same_refusal(box: Box) -> None:
    code, out = call_inline(box, "PR_8")
    verify_equal(code, 1)
    verify_equal(json.loads(out), refusal("PR_8"))
    verify_equal(box.store()["merge_attempts"], 0)


def test_auto_merge_with_an_input_object_and_no_id_is_refused(box: Box, tmp_path: Path) -> None:
    code, out = call_input_object(box, tmp_path, None)
    verify_equal(code, 1)
    verify_equal(json.loads(out), refusal(None))
    verify_equal(box.store()["merge_attempts"], 0)


def answer_id(reply: Doc, mutation: str) -> str:
    answer = reply["data"][mutation]
    return str(answer["pullRequest"]["id"])


def printed_update_id(box: Box) -> str:
    query = (
        'mutation { updatePullRequest(input: {pullRequestId: "PR_7", title: "t"}) '
        "{ pullRequest { id } } }"
    )
    return answer_id(box.graphql(query), "updatePullRequest")


def printed_merge_id(box: Box) -> str:
    query = 'mutation { mergePullRequest(input: {pullRequestId: "PR_7"}) { pullRequest { id } } }'
    return answer_id(box.graphql(query), "mergePullRequest")


def printed_view_id(box: Box) -> str:
    return str(box.pr_field("id"))


def printed_rest_node_id(box: Box) -> str:
    return str(box.json("api", f"{REST}/pulls/7")["node_id"])


@pytest.mark.parametrize(
    "printed", [printed_update_id, printed_merge_id, printed_view_id, printed_rest_node_id]
)
def test_every_pull_request_id_the_stub_prints_is_accepted_by_auto_merge(
    box: Box, printed: Callable[[Box], str]
) -> None:
    pull_request_id = printed(box)
    verify_equal(pull_request_id, "PR_7")
    code, out = call_inline(box, pull_request_id)
    verify_equal(code, 0)
    verify("autoMergeRequest" in out, out)
