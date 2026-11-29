"""Tests for minimize_issue_comment.py.

Pins the contract that SKILL.md documents:

- Success: minimize and restore report each comment id
- Missing comment: reported per id, the batch goes on, exit 3
- Authorization failure on the read or on the mutation: exit 4
- Session policy refuses the mutation after the read worked: exit 2
- Mixed batch: exit 4 wins over exit 2, and exit 2 wins over exit 3
- Mutation that does not apply (isMinimized wrong): exit 3
- Dry run: reads each comment, runs no mutation
- Invalid parameters: exit 1

All I/O is mocked at the module's two boundaries, gh_api_get and gh_graphql.
No test starts a process.
"""

import json
import subprocess
from unittest.mock import patch

import pytest
from github_core.api import RepoInfo, resolve_repo_params
from test_helpers import import_skill_script

from tests.gh_auth_refusal_fixtures import PROXY_GRAPHQL_403

mod = import_skill_script("minimize_issue_comment")

_MIN = ["--reason", "OUTDATED"]

_NOT_FOUND = "gh: Not Found (HTTP 404)"
_FORBIDDEN = "gh: Resource not accessible by integration (HTTP 403)"
_GRAPHQL_FORBIDDEN = (
    "GraphQL request failed: someone does not have the correct permissions "
    "to execute `MinimizeComment`"
)


def _minimized(reason: str = "OUTDATED") -> dict:
    return {
        "minimizeComment": {"minimizedComment": {"isMinimized": True, "minimizedReason": reason}}
    }


def _restored() -> dict:
    return {"unminimizeComment": {"unminimizedComment": {"isMinimized": False}}}


def _comment(comment_id: int) -> tuple[dict, str]:
    return {"id": comment_id, "node_id": f"IC_{comment_id}"}, ""


@pytest.fixture
def boundaries():
    """Patch auth, repo resolution, the REST read, and the GraphQL mutation."""
    with (
        patch.object(mod, "assert_gh_authenticated") as auth,
        patch.object(mod, "resolve_repo_params", return_value=RepoInfo("o", "r")),
        patch.object(mod, "gh_api_get") as read,
        patch.object(mod, "gh_graphql") as graphql,
    ):
        read.side_effect = lambda endpoint: _comment(int(endpoint.rsplit("/", 1)[1]))
        graphql.return_value = _minimized()
        yield {"auth": auth, "read": read, "graphql": graphql}


def _run(capsys, *argv: str) -> tuple[int, dict]:
    rc = mod.main([*argv, "--output-format", "json"])
    out = capsys.readouterr().out
    return rc, json.loads(out)["Data"]


class TestMinimize:
    def test_minimizes_each_comment_with_reason(self, boundaries, capsys):
        rc, data = _run(capsys, "--comment-id", "11", "12", "--reason", "OUTDATED")
        assert rc == 0
        assert data["succeeded"] == 2
        assert [r["comment_id"] for r in data["results"]] == [11, 12]
        assert [r["status"] for r in data["results"]] == ["minimized", "minimized"]
        calls = boundaries["graphql"].call_args_list
        assert [c.args[1] for c in calls] == [
            {"id": "IC_11", "classifier": "OUTDATED"},
            {"id": "IC_12", "classifier": "OUTDATED"},
        ]
        assert "minimizeComment" in calls[0].args[0]

    def test_reason_is_case_insensitive(self, boundaries, capsys):
        rc, _ = _run(capsys, "--comment-id", "11", "--reason", "off_topic")
        assert rc == 0
        assert boundaries["graphql"].call_args.args[1]["classifier"] == "OFF_TOPIC"

    def test_reads_the_repo_scoped_endpoint(self, boundaries, capsys):
        _run(capsys, "--comment-id", "11", "--reason", "RESOLVED")
        boundaries["read"].assert_called_once_with("repos/o/r/issues/comments/11")

    def test_repeated_id_is_minimized_once(self, boundaries, capsys):
        rc, data = _run(capsys, "--comment-id", "11", "11", "--reason", "SPAM")
        assert rc == 0
        assert data["total_count"] == 1
        assert boundaries["graphql"].call_count == 1

    def test_mutation_that_did_not_apply_exits_3(self, boundaries, capsys):
        boundaries["graphql"].return_value = {
            "minimizeComment": {"minimizedComment": {"isMinimized": False}}
        }
        rc = mod.main(["--comment-id", "11", "--reason", "OUTDATED", "--output-format", "json"])
        assert rc == 3
        data = json.loads(capsys.readouterr().out)["Data"]
        assert data["results"][0]["error_type"] == "VerificationFailed"

    def test_empty_mutation_payload_exits_3(self, boundaries):
        boundaries["graphql"].return_value = {}
        assert mod.main(["--comment-id", "11", "--reason", "ABUSE"]) == 3

    def test_api_error_on_mutation_exits_3(self, boundaries):
        boundaries["graphql"].side_effect = RuntimeError("GraphQL request failed: boom")
        assert mod.main(["--comment-id", "11", "--reason", "ABUSE"]) == 3

    def test_mutation_timeout_exits_3(self, boundaries, capsys):
        boundaries["graphql"].side_effect = subprocess.TimeoutExpired(cmd=["gh"], timeout=30)
        rc = mod.main(["--comment-id", "11", "--reason", "ABUSE", "--output-format", "json"])
        assert rc == 3
        data = json.loads(capsys.readouterr().out)["Data"]
        assert data["results"][0]["error_type"] == "Timeout"

    def test_comment_without_node_id_exits_3(self, boundaries):
        boundaries["read"].side_effect = None
        boundaries["read"].return_value = ({"id": 11}, "")
        assert mod.main(["--comment-id", "11", "--reason", "ABUSE"]) == 3
        boundaries["graphql"].assert_not_called()


class TestRestore:
    def test_restores_each_comment(self, boundaries, capsys):
        boundaries["graphql"].return_value = _restored()
        rc, data = _run(capsys, "--comment-id", "11", "--restore")
        assert rc == 0
        assert data["action"] == "restore"
        assert data["results"][0]["status"] == "restored"
        query, variables = boundaries["graphql"].call_args.args
        assert "unminimizeComment" in query
        assert variables == {"id": "IC_11"}

    def test_comment_still_minimized_after_restore_exits_3(self, boundaries):
        boundaries["graphql"].return_value = {
            "unminimizeComment": {"unminimizedComment": {"isMinimized": True}}
        }
        assert mod.main(["--comment-id", "11", "--restore"]) == 3

    def test_restore_of_missing_comment_exits_3(self, boundaries):
        boundaries["read"].side_effect = None
        boundaries["read"].return_value = (None, _NOT_FOUND)
        assert mod.main(["--comment-id", "11", "--restore"]) == 3
        boundaries["graphql"].assert_not_called()


class TestMissingComment:
    def test_missing_comment_is_reported_and_batch_continues(self, boundaries, capsys):
        boundaries["read"].side_effect = lambda endpoint: (
            (None, _NOT_FOUND) if endpoint.endswith("/11") else _comment(12)
        )
        rc = mod.main(
            ["--comment-id", "11", "12", "--reason", "OUTDATED", "--output-format", "json"]
        )
        assert rc == 3
        data = json.loads(capsys.readouterr().out)["Data"]
        assert [r["status"] for r in data["results"]] == ["not_found", "minimized"]
        assert data["results"][0]["error_type"] == "NotFound"
        assert data["succeeded"] == 1
        assert data["failed"] == 1
        assert boundaries["graphql"].call_count == 1

    def test_read_timeout_is_typed_timeout(self, boundaries, capsys):
        boundaries["read"].side_effect = None
        boundaries["read"].return_value = (None, "gh api GET timed out after 30s")
        rc, data = _run(capsys, "--comment-id", "11", "--reason", "OUTDATED")
        assert rc == 3
        assert data["results"][0]["error_type"] == "Timeout"
        boundaries["graphql"].assert_not_called()

    def test_human_failure_message_names_the_failed_id(self, boundaries, capsys):
        boundaries["read"].side_effect = lambda endpoint: (
            (None, _NOT_FOUND) if endpoint.endswith("/11") else _comment(12)
        )
        rc = mod.main(
            ["--comment-id", "11", "12", "--reason", "OUTDATED", "--output-format", "human"]
        )
        assert rc == 3
        captured = capsys.readouterr()
        assert "1 of 2 comment(s) failed: 11 NotFound" in captured.out + captured.err


class TestAuthorization:
    def test_auth_failure_on_read_exits_4(self, boundaries):
        boundaries["read"].side_effect = None
        boundaries["read"].return_value = (None, _FORBIDDEN)
        assert mod.main(["--comment-id", "11", "--reason", "OUTDATED"]) == 4
        boundaries["graphql"].assert_not_called()

    def test_auth_failure_on_mutation_exits_4(self, boundaries, capsys):
        boundaries["graphql"].side_effect = RuntimeError(_GRAPHQL_FORBIDDEN)
        rc = mod.main(["--comment-id", "11", "--reason", "OUTDATED", "--output-format", "json"])
        assert rc == 4
        data = json.loads(capsys.readouterr().out)["Data"]
        assert data["results"][0]["status"] == "auth_error"

    def test_fine_grained_token_refusal_exits_4(self, boundaries):
        boundaries["graphql"].side_effect = RuntimeError(
            "Resource not accessible by personal access token (minimizeComment)"
        )
        assert mod.main(["--comment-id", "11", "--reason", "OUTDATED"]) == 4

    def test_credential_failure_exits_4(self, boundaries):
        boundaries["graphql"].side_effect = RuntimeError("Bad credentials")
        assert mod.main(["--comment-id", "11", "--restore"]) == 4

    def test_auth_failure_wins_over_not_found(self, boundaries):
        boundaries["read"].side_effect = lambda endpoint: (
            (None, _NOT_FOUND) if endpoint.endswith("/11") else (None, _FORBIDDEN)
        )
        assert mod.main(["--comment-id", "11", "12", "--reason", "OUTDATED"]) == 4

    def test_unauthenticated_session_exits_before_any_read(self, boundaries):
        boundaries["auth"].side_effect = SystemExit(4)
        with pytest.raises(SystemExit) as exc:
            mod.main(["--comment-id", "11", "--reason", "OUTDATED"])
        assert exc.value.code == 4
        boundaries["read"].assert_not_called()

    def test_rate_limit_text_is_not_auth(self, boundaries):
        boundaries["graphql"].side_effect = RuntimeError("API rate limit exceeded (HTTP 403)")
        assert mod.main(["--comment-id", "11", "--reason", "OUTDATED"]) == 3


class TestSessionPolicyRefusal:
    def test_refused_mutation_after_a_good_read_exits_2(self, boundaries, capsys):
        boundaries["graphql"].side_effect = RuntimeError(PROXY_GRAPHQL_403)
        rc = mod.main(["--comment-id", "11", "--reason", "OUTDATED", "--output-format", "json"])
        assert rc == 2
        boundaries["read"].assert_called_once()
        result = json.loads(capsys.readouterr().out)["Data"]["results"][0]
        assert result["error_type"] == "PolicyRefused"

    def test_policy_refusal_wins_over_not_found(self, boundaries):
        boundaries["read"].side_effect = lambda endpoint: (
            (None, _NOT_FOUND) if endpoint.endswith("/11") else _comment(12)
        )
        boundaries["graphql"].side_effect = RuntimeError(PROXY_GRAPHQL_403)
        assert mod.main(["--comment-id", "11", "12", "--reason", "OUTDATED"]) == 2

    def test_auth_failure_wins_over_policy_refusal(self, boundaries):
        boundaries["graphql"].side_effect = [
            RuntimeError(PROXY_GRAPHQL_403),
            RuntimeError(_GRAPHQL_FORBIDDEN),
        ]
        assert mod.main(["--comment-id", "11", "12", "--reason", "OUTDATED"]) == 4


class TestDryRun:
    def test_dry_run_reads_but_never_mutates(self, boundaries, capsys):
        rc, data = _run(capsys, "--comment-id", "11", "12", "--reason", "OUTDATED", "--dry-run")
        assert rc == 0
        assert data["dry_run"] is True
        assert [r["status"] for r in data["results"]] == ["would_minimize", "would_minimize"]
        assert boundaries["read"].call_count == 2
        boundaries["graphql"].assert_not_called()

    def test_dry_run_restore_reports_would_restore(self, boundaries, capsys):
        rc, data = _run(capsys, "--comment-id", "11", "--restore", "--dry-run")
        assert rc == 0
        assert data["results"][0]["status"] == "would_restore"
        boundaries["graphql"].assert_not_called()

    def test_dry_run_missing_comment_exits_3(self, boundaries):
        boundaries["read"].side_effect = None
        boundaries["read"].return_value = (None, _NOT_FOUND)
        assert mod.main(["--comment-id", "11", "--reason", "OUTDATED", "--dry-run"]) == 3

    def test_dry_run_auth_failure_exits_4(self, boundaries):
        boundaries["read"].side_effect = None
        boundaries["read"].return_value = (None, _FORBIDDEN)
        assert mod.main(["--comment-id", "11", "--reason", "OUTDATED", "--dry-run"]) == 4


class TestInvalidParameters:
    def test_missing_reason_exits_1(self, boundaries):
        assert mod.main(["--comment-id", "11"]) == 1
        boundaries["read"].assert_not_called()

    def test_reason_with_restore_exits_1(self, boundaries):
        assert mod.main(["--comment-id", "11", "--restore", "--reason", "OUTDATED"]) == 1

    @pytest.mark.parametrize("bad_id", ["0", "-5"])
    def test_non_positive_id_exits_1(self, boundaries, bad_id):
        assert mod.main(["--comment-id", bad_id, "--reason", "OUTDATED"]) == 1

    def test_unknown_reason_is_rejected_by_the_parser(self, boundaries):
        with pytest.raises(SystemExit) as exc:
            mod.main(["--comment-id", "11", "--reason", "BORING"])
        assert exc.value.code == 2

    def test_invalid_owner_exits_2_before_any_call(self, boundaries):
        with patch.object(mod, "resolve_repo_params", resolve_repo_params):
            with pytest.raises(SystemExit) as exc:
                mod.main(["--owner", "bad owner", "--repo", "r", "--comment-id", "11"] + _MIN)
        assert exc.value.code == 2
        boundaries["read"].assert_not_called()
        boundaries["graphql"].assert_not_called()

    def test_no_comment_id_is_rejected_by_the_parser(self, boundaries):
        with pytest.raises(SystemExit) as exc:
            mod.main(["--reason", "OUTDATED"])
        assert exc.value.code == 2
