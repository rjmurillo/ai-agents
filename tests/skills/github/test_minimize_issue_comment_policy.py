"""Tests for minimize_issue_comment.py when a session policy refuses the mutation.

The REST read of the comment works and the GraphQL mutation is refused with the
recorded session policy text. A retry cannot fix that, so the script exits 2.
Exit 4 wins over exit 2, and exit 2 wins over exit 3, in a mixed batch.

All I/O is mocked at the module's two boundaries, gh_api_get and gh_graphql.
No test starts a process.
"""

import json
from unittest.mock import patch

import pytest
from github_core.api import RepoInfo
from test_helpers import import_skill_script

from tests.gh_auth_refusal_fixtures import PROXY_GRAPHQL_403

mod = import_skill_script("minimize_issue_comment")

_NOT_FOUND = "gh: Not Found (HTTP 404)"
_FORBIDDEN = "GraphQL request failed: someone does not have the correct permissions"
_REASON = ["--reason", "OUTDATED"]


@pytest.fixture
def boundaries():
    """Patch auth, repo resolution, the REST read, and the GraphQL mutation."""
    with (
        patch.object(mod, "assert_gh_authenticated"),
        patch.object(mod, "resolve_repo_params", return_value=RepoInfo("o", "r")),
        patch.object(mod, "gh_api_get") as read,
        patch.object(mod, "gh_graphql") as graphql,
    ):
        read.side_effect = lambda endpoint: ({"node_id": "IC_" + endpoint.rsplit("/", 1)[1]}, "")
        graphql.side_effect = RuntimeError(PROXY_GRAPHQL_403)
        yield {"read": read, "graphql": graphql}


def test_refused_mutation_after_a_good_read_exits_2(boundaries, capsys):
    rc = mod.main(["--comment-id", "11", *_REASON, "--output-format", "json"])
    assert rc == 2
    boundaries["read"].assert_called_once()
    result = json.loads(capsys.readouterr().out)["Data"]["results"][0]
    assert result["error_type"] == "PolicyRefused"


def test_policy_refusal_wins_over_not_found(boundaries):
    boundaries["read"].side_effect = lambda endpoint: (
        (None, _NOT_FOUND) if endpoint.endswith("/11") else ({"node_id": "IC_12"}, "")
    )
    assert mod.main(["--comment-id", "11", "12", *_REASON]) == 2


def test_auth_failure_wins_over_policy_refusal(boundaries):
    boundaries["graphql"].side_effect = [
        RuntimeError(PROXY_GRAPHQL_403),
        RuntimeError(_FORBIDDEN),
    ]
    assert mod.main(["--comment-id", "11", "12", *_REASON]) == 4
