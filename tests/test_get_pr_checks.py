"""Tests for get_pr_checks.py skill script."""

from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import pytest

from scripts.github_core.api import RepoInfo
from tests.skills.claude_skills_import import import_skill_script

_mod = import_skill_script(".claude/skills/github/scripts/pr/get_pr_checks.py")
main = _mod.main
build_parser = _mod.build_parser
normalize_check = _mod.normalize_check
fetch_checks = _mod.fetch_checks
build_output = _mod.build_output
dedupe_checks = _mod.dedupe_checks
_exit_code = _mod._exit_code

from scripts.github_core.checks_rollup import (  # noqa: E402
    current_run_keys,
    extract_workflow_run_id,
    partition_rows_by_run,
)


@pytest.fixture(autouse=True)
def _default_ruleset_contexts(monkeypatch):
    monkeypatch.setattr(
        _mod,
        "fetch_ruleset_required_contexts",
        lambda _owner, _repo, _branch: [],
    )


# ---------------------------------------------------------------------------
# Test helpers
# ---------------------------------------------------------------------------


def _check(
    name: str,
    *,
    passing=False,
    failing=False,
    pending=False,
    required=True,
    state="COMPLETED",
    conclusion="",
    details="",
    run_id=None,
    run_attempt=None,
    event=None,
):
    """Build a normalized check dict for dedupe tests."""
    return {
        "WorkflowEvent": event,
        "Name": name,
        "Type": "CheckRun",
        "State": state,
        "Conclusion": conclusion,
        "DetailsUrl": details,
        "WorkflowRunId": run_id,
        "WorkflowRunAttempt": run_attempt,
        "IsRequired": required,
        "IsPending": pending,
        "IsPassing": passing,
        "IsFailing": failing,
    }


def _check_run_node(name, status, conclusion, *, required=True):
    return {
        "__typename": "CheckRun",
        "name": name,
        "status": status,
        "conclusion": conclusion,
        "detailsUrl": "",
        "isRequired": required,
    }


def _rollup_response(
    nodes,
    state="FAILURE",
    number=2201,
    *,
    oid="abc123",
    page_info=None,
    total_count=None,
    mergeable="MERGEABLE",
    merge_state_status="CLEAN",
    base_branch="main",
):
    contexts = {
        "nodes": nodes,
    }
    if page_info is not None:
        contexts["pageInfo"] = page_info
    if total_count is not None:
        contexts["totalCount"] = total_count
    return {
        "repository": {
            "pullRequest": {
                "number": number,
                "baseRefName": base_branch,
                "mergeable": mergeable,
                "mergeStateStatus": merge_state_status,
                "commits": {
                    "nodes": [
                        {
                            "commit": {
                                "statusCheckRollup": {
                                    "state": state,
                                    "contexts": contexts,
                                }
                            }
                        },
                    ],
                },
            },
        },
    }


def _rollup_response_with_commit_oid(
    nodes,
    state="FAILURE",
    number=2201,
    *,
    oid="abc123",
    page_info=None,
    total_count=None,
):
    response = _rollup_response(
        nodes,
        state,
        number,
        oid=oid,
        page_info=page_info,
        total_count=total_count,
    )
    commit = response["repository"]["pullRequest"]["commits"]["nodes"][0]["commit"]
    commit["oid"] = oid
    return response


def _contexts_page_response(nodes, *, has_next=False, end_cursor=None):
    return {
        "repository": {
            "object": {
                "statusCheckRollup": {
                    "contexts": {
                        "pageInfo": {
                            "hasNextPage": has_next,
                            "endCursor": end_cursor,
                        },
                        "nodes": nodes,
                    },
                },
            },
        },
    }


# ---------------------------------------------------------------------------
# Tests: build_parser
# ---------------------------------------------------------------------------


class TestBuildParser:
    def test_pull_request_required(self):
        with pytest.raises(SystemExit):
            build_parser().parse_args([])

    def test_valid_args(self):
        args = build_parser().parse_args(["--pull-request", "42"])
        assert args.pull_request == 42

    def test_wait_and_timeout(self):
        args = build_parser().parse_args(
            [
                "--pull-request",
                "1",
                "--wait",
                "--timeout-seconds",
                "60",
            ]
        )
        assert args.wait is True
        assert args.timeout_seconds == 60

    def test_output_format_default_is_auto(self):
        args = build_parser().parse_args(["--pull-request", "1"])
        assert args.output_format == "auto"

    def test_output_format_json(self):
        args = build_parser().parse_args(
            [
                "--pull-request",
                "1",
                "--output-format",
                "json",
            ]
        )
        assert args.output_format == "json"

    def test_output_format_invalid_rejected(self):
        with pytest.raises(SystemExit):
            build_parser().parse_args(
                [
                    "--pull-request",
                    "1",
                    "--output-format",
                    "xml",
                ]
            )

    def test_base_branch_empty_string_is_accepted(self):
        args = build_parser().parse_args(["--pull-request", "1", "--base-branch", ""])
        assert args.base_branch == ""


# ---------------------------------------------------------------------------
# Tests: normalize_check
# ---------------------------------------------------------------------------


class TestNormalizeCheck:
    def test_check_run_success(self):
        ctx = {
            "__typename": "CheckRun",
            "name": "build",
            "status": "COMPLETED",
            "conclusion": "SUCCESS",
            "detailsUrl": "https://example.com",
            "isRequired": True,
        }
        result = normalize_check(ctx)
        assert result["Name"] == "build"
        assert result["IsPassing"] is True
        assert result["IsFailing"] is False
        assert result["IsPending"] is False

    def test_check_run_failure(self):
        ctx = {
            "__typename": "CheckRun",
            "name": "test",
            "status": "COMPLETED",
            "conclusion": "FAILURE",
            "detailsUrl": "",
            "isRequired": False,
        }
        result = normalize_check(ctx)
        assert result["IsFailing"] is True
        assert result["IsPassing"] is False

    def test_check_run_pending(self):
        ctx = {
            "__typename": "CheckRun",
            "name": "lint",
            "status": "IN_PROGRESS",
            "conclusion": "",
            "detailsUrl": "",
            "isRequired": True,
        }
        result = normalize_check(ctx)
        assert result["IsPending"] is True

    @pytest.mark.parametrize("conclusion", ["STALE", "STARTUP_FAILURE"])
    def test_check_run_stale_and_startup_failure_are_failing(self, conclusion):
        ctx = {
            "__typename": "CheckRun",
            "name": "build",
            "status": "COMPLETED",
            "conclusion": conclusion,
            "detailsUrl": "",
            "isRequired": True,
        }
        result = normalize_check(ctx)
        assert result["IsFailing"] is True
        assert result["IsPassing"] is False

    def test_status_context(self):
        ctx = {
            "__typename": "StatusContext",
            "context": "ci/travis",
            "state": "SUCCESS",
            "targetUrl": "https://example.com",
            "isRequired": True,
        }
        result = normalize_check(ctx)
        assert result["Name"] == "ci/travis"
        assert result["IsPassing"] is True

    def test_unknown_typename_returns_none(self):
        result = normalize_check({"__typename": "Unknown"})
        assert result is None


# ---------------------------------------------------------------------------
# Tests: build_output
# ---------------------------------------------------------------------------


class TestBuildOutput:
    @pytest.mark.parametrize("state", ["SUCCESS", "FAILURE", "UNKNOWN"])
    def test_deprecated_overall_state_alias_mirrors_all_state(self, state):
        output = build_output(
            {"Number": 1, "HasChecks": False, "AllState": state, "Checks": []}, "o", "r"
        )
        assert output["OverallState"] == state
        assert output["OverallState"] == output["AllState"]

    def test_overall_state_alias_defaults_to_unknown(self):
        output = build_output({"Number": 1, "HasChecks": False, "Checks": []}, "o", "r")
        assert output["OverallState"] == "UNKNOWN"

    def test_all_passing(self):
        check_data = {
            "Number": 42,
            "HasChecks": True,
            "AllState": "SUCCESS",
            "Checks": [
                {
                    "Name": "build",
                    "IsPassing": True,
                    "IsFailing": False,
                    "IsPending": False,
                    "IsRequired": True,
                    "State": "COMPLETED",
                    "Conclusion": "SUCCESS",
                    "DetailsUrl": "",
                },
            ],
        }
        output = build_output(check_data, "o", "r")
        assert output["AllPassing"] is True
        assert output["FailedCount"] == 0

    def test_with_failures(self):
        check_data = {
            "Number": 42,
            "HasChecks": True,
            "AllState": "FAILURE",
            "Checks": [
                {
                    "Name": "build",
                    "IsPassing": False,
                    "IsFailing": True,
                    "IsPending": False,
                    "IsRequired": True,
                    "State": "COMPLETED",
                    "Conclusion": "FAILURE",
                    "DetailsUrl": "",
                },
            ],
        }
        output = build_output(check_data, "o", "r")
        assert output["AllPassing"] is False
        assert output["FailedCount"] == 1

    def test_required_only_filter(self):
        check_data = {
            "Number": 42,
            "HasChecks": True,
            "AllState": "SUCCESS",
            "Checks": [
                {
                    "Name": "required",
                    "IsPassing": True,
                    "IsFailing": False,
                    "IsPending": False,
                    "IsRequired": True,
                    "State": "COMPLETED",
                    "Conclusion": "SUCCESS",
                    "DetailsUrl": "",
                },
                {
                    "Name": "optional",
                    "IsPassing": False,
                    "IsFailing": True,
                    "IsPending": False,
                    "IsRequired": False,
                    "State": "COMPLETED",
                    "Conclusion": "FAILURE",
                    "DetailsUrl": "",
                },
            ],
        }
        output = build_output(check_data, "o", "r", required_only=True)
        assert len(output["Checks"]) == 1
        assert output["Checks"][0]["Name"] == "required"


# ---------------------------------------------------------------------------
# Tests: main
# ---------------------------------------------------------------------------


class TestMain:
    def test_not_authenticated_exits_4(self):
        with patch(
            "get_pr_checks.assert_gh_authenticated",
            side_effect=SystemExit(4),
        ):
            with pytest.raises(SystemExit) as exc:
                main(["--pull-request", "1"])
            assert exc.value.code == 4

    def test_pr_not_found_returns_3(self, capsys):
        with (
            patch(
                "get_pr_checks.assert_gh_authenticated",
            ),
            patch(
                "get_pr_checks.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "get_pr_checks.gh_graphql",
                side_effect=RuntimeError(
                    "Could not resolve to a PullRequest with the number of 999."
                ),
            ),
        ):
            rc = main(["--pull-request", "999"])
        assert rc == 3
        envelope = json.loads(capsys.readouterr().out)
        assert envelope["Error"]["Type"] == "NotFound"
        assert envelope["Error"]["Code"] == 3

    def test_transport_fault_returns_3(self, capsys):
        """'Could not resolve host' is a network fault, not a missing PR."""
        with (
            patch("get_pr_checks.assert_gh_authenticated"),
            patch(
                "get_pr_checks.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "get_pr_checks.gh_graphql",
                side_effect=RuntimeError("Could not resolve host: api.github.com"),
            ),
        ):
            rc = main(["--pull-request", "999"])
        assert rc == 3

    def test_all_passing_returns_0(self, capsys):
        gql_data = {
            "repository": {
                "pullRequest": {
                    "mergeable": "MERGEABLE",
                    "mergeStateStatus": "CLEAN",
                    "number": 42,
                    "commits": {
                        "nodes": [
                            {
                                "commit": {
                                    "statusCheckRollup": {
                                        "state": "SUCCESS",
                                        "contexts": {
                                            "nodes": [
                                                {
                                                    "__typename": "CheckRun",
                                                    "name": "build",
                                                    "status": "COMPLETED",
                                                    "conclusion": "SUCCESS",
                                                    "detailsUrl": "",
                                                    "isRequired": True,
                                                },
                                            ],
                                        },
                                    },
                                },
                            },
                        ],
                    },
                },
            },
        }
        with (
            patch(
                "get_pr_checks.assert_gh_authenticated",
            ),
            patch(
                "get_pr_checks.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "get_pr_checks.gh_graphql",
                return_value=gql_data,
            ),
        ):
            rc = main(["--pull-request", "42"])
        assert rc == 0
        output = json.loads(capsys.readouterr().out)
        assert output["Data"]["AllPassing"] is True

    def test_output_format_json_suppresses_stderr(self, capsys):
        gql_data = {
            "repository": {
                "pullRequest": {
                    "mergeable": "MERGEABLE",
                    "mergeStateStatus": "CLEAN",
                    "number": 42,
                    "commits": {
                        "nodes": [
                            {
                                "commit": {
                                    "statusCheckRollup": {
                                        "state": "SUCCESS",
                                        "contexts": {
                                            "nodes": [
                                                {
                                                    "__typename": "CheckRun",
                                                    "name": "build",
                                                    "status": "COMPLETED",
                                                    "conclusion": "SUCCESS",
                                                    "detailsUrl": "",
                                                    "isRequired": True,
                                                },
                                            ],
                                        },
                                    },
                                },
                            },
                        ],
                    },
                },
            },
        }
        with (
            patch(
                "get_pr_checks.assert_gh_authenticated",
            ),
            patch(
                "get_pr_checks.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "get_pr_checks.gh_graphql",
                return_value=gql_data,
            ),
        ):
            rc = main(["--pull-request", "42", "--output-format", "json"])
        assert rc == 0
        captured = capsys.readouterr()
        assert captured.err == ""
        output = json.loads(captured.out)
        assert output["Data"]["AllPassing"] is True

    def test_output_format_human_includes_summary(self, capsys):
        gql_data = {
            "repository": {
                "pullRequest": {
                    "mergeable": "MERGEABLE",
                    "mergeStateStatus": "CLEAN",
                    "number": 42,
                    "commits": {
                        "nodes": [
                            {
                                "commit": {
                                    "statusCheckRollup": {
                                        "state": "SUCCESS",
                                        "contexts": {
                                            "nodes": [
                                                {
                                                    "__typename": "CheckRun",
                                                    "name": "build",
                                                    "status": "COMPLETED",
                                                    "conclusion": "SUCCESS",
                                                    "detailsUrl": "",
                                                    "isRequired": True,
                                                },
                                            ],
                                        },
                                    },
                                },
                            },
                        ],
                    },
                },
            },
        }
        with (
            patch(
                "get_pr_checks.assert_gh_authenticated",
            ),
            patch(
                "get_pr_checks.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "get_pr_checks.gh_graphql",
                return_value=gql_data,
            ),
        ):
            rc = main(["--pull-request", "42", "--output-format", "human"])
        assert rc == 0
        captured = capsys.readouterr()
        assert "All 1 check(s) passing" in captured.out

    def test_output_format_json_suppresses_stderr_on_failure(self, capsys):
        gql_data = {
            "repository": {
                "pullRequest": {
                    "mergeable": "MERGEABLE",
                    "mergeStateStatus": "CLEAN",
                    "number": 42,
                    "commits": {
                        "nodes": [
                            {
                                "commit": {
                                    "statusCheckRollup": {
                                        "state": "FAILURE",
                                        "contexts": {
                                            "nodes": [
                                                {
                                                    "__typename": "CheckRun",
                                                    "name": "test",
                                                    "status": "COMPLETED",
                                                    "conclusion": "FAILURE",
                                                    "detailsUrl": "",
                                                    "isRequired": True,
                                                },
                                            ],
                                        },
                                    },
                                },
                            },
                        ],
                    },
                },
            },
        }
        with (
            patch(
                "get_pr_checks.assert_gh_authenticated",
            ),
            patch(
                "get_pr_checks.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "get_pr_checks.gh_graphql",
                return_value=gql_data,
            ),
        ):
            rc = main(["--pull-request", "42", "--output-format", "json"])
        assert rc == 1
        captured = capsys.readouterr()
        assert captured.err == ""
        output = json.loads(captured.out)
        assert output["Data"]["FailedCount"] == 1

    def test_failed_check_returns_1(self, capsys):
        gql_data = {
            "repository": {
                "pullRequest": {
                    "mergeable": "MERGEABLE",
                    "mergeStateStatus": "CLEAN",
                    "number": 42,
                    "commits": {
                        "nodes": [
                            {
                                "commit": {
                                    "statusCheckRollup": {
                                        "state": "FAILURE",
                                        "contexts": {
                                            "nodes": [
                                                {
                                                    "__typename": "CheckRun",
                                                    "name": "test",
                                                    "status": "COMPLETED",
                                                    "conclusion": "FAILURE",
                                                    "detailsUrl": "",
                                                    "isRequired": True,
                                                },
                                            ],
                                        },
                                    },
                                },
                            },
                        ],
                    },
                },
            },
        }
        with (
            patch(
                "get_pr_checks.assert_gh_authenticated",
            ),
            patch(
                "get_pr_checks.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "get_pr_checks.gh_graphql",
                return_value=gql_data,
            ),
        ):
            rc = main(["--pull-request", "42"])
        assert rc == 1

    def test_api_error_returns_3(self, capsys):
        """Generic RuntimeError (not 'not found') returns exit code 3."""
        with (
            patch(
                "get_pr_checks.assert_gh_authenticated",
            ),
            patch(
                "get_pr_checks.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "get_pr_checks.gh_graphql",
                side_effect=RuntimeError("internal server error"),
            ),
        ):
            rc = main(["--pull-request", "42"])
        assert rc == 3
        output = json.loads(capsys.readouterr().out)
        assert output["Success"] is False
        assert "internal server error" in output["Error"]["Message"]

    def test_no_commits_returns_unknown(self, capsys):
        """PR with no commits returns UNKNOWN state."""
        gql_data = {
            "repository": {
                "pullRequest": {
                    "mergeable": "MERGEABLE",
                    "mergeStateStatus": "CLEAN",
                    "number": 42,
                    "commits": {"nodes": []},
                },
            },
        }
        with (
            patch(
                "get_pr_checks.assert_gh_authenticated",
            ),
            patch(
                "get_pr_checks.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "get_pr_checks.gh_graphql",
                return_value=gql_data,
            ),
        ):
            rc = main(["--pull-request", "42"])
        assert rc == 0
        output = json.loads(capsys.readouterr().out)
        assert output["Data"]["HasChecks"] is False
        assert output["Data"]["AllState"] == "UNKNOWN"

    def test_no_rollup_returns_unknown(self, capsys):
        """PR with no statusCheckRollup returns UNKNOWN state."""
        gql_data = {
            "repository": {
                "pullRequest": {
                    "mergeable": "MERGEABLE",
                    "mergeStateStatus": "CLEAN",
                    "number": 42,
                    "commits": {
                        "nodes": [{"commit": {"statusCheckRollup": None}}],
                    },
                },
            },
        }
        with (
            patch(
                "get_pr_checks.assert_gh_authenticated",
            ),
            patch(
                "get_pr_checks.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "get_pr_checks.gh_graphql",
                return_value=gql_data,
            ),
        ):
            rc = main(["--pull-request", "42"])
        assert rc == 0
        output = json.loads(capsys.readouterr().out)
        assert output["Data"]["HasChecks"] is False

    def test_pr_not_in_response_returns_3(self, capsys):
        """PR not found in GraphQL response returns exit code 3 with Type NotFound."""
        gql_data = {"repository": {"pullRequest": None}}
        with (
            patch(
                "get_pr_checks.assert_gh_authenticated",
            ),
            patch(
                "get_pr_checks.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "get_pr_checks.gh_graphql",
                return_value=gql_data,
            ),
        ):
            rc = main(["--pull-request", "42"])
        assert rc == 3
        output = json.loads(capsys.readouterr().out)
        assert output["Success"] is False
        assert output["Error"]["Type"] == "NotFound"

    def test_pending_checks_returns_0(self, capsys):
        """Pending checks (no --wait) return exit code 0 with pending count in output."""
        gql_data = {
            "repository": {
                "pullRequest": {
                    "mergeable": "MERGEABLE",
                    "mergeStateStatus": "CLEAN",
                    "number": 42,
                    "commits": {
                        "nodes": [
                            {
                                "commit": {
                                    "statusCheckRollup": {
                                        "state": "PENDING",
                                        "contexts": {
                                            "nodes": [
                                                {
                                                    "__typename": "CheckRun",
                                                    "name": "build",
                                                    "status": "IN_PROGRESS",
                                                    "conclusion": "",
                                                    "detailsUrl": "",
                                                    "isRequired": True,
                                                },
                                            ],
                                        },
                                    },
                                },
                            },
                        ],
                    },
                },
            },
        }
        with (
            patch(
                "get_pr_checks.assert_gh_authenticated",
            ),
            patch(
                "get_pr_checks.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "get_pr_checks.gh_graphql",
                return_value=gql_data,
            ),
        ):
            rc = main(["--pull-request", "42"])
        assert rc == 0
        output = json.loads(capsys.readouterr().out)
        assert output["Data"]["PendingCount"] > 0

    def test_wait_timeout_returns_7(self, capsys):
        """--wait with timeout returns exit code 7."""
        gql_data = {
            "repository": {
                "pullRequest": {
                    "mergeable": "MERGEABLE",
                    "mergeStateStatus": "CLEAN",
                    "number": 42,
                    "commits": {
                        "nodes": [
                            {
                                "commit": {
                                    "statusCheckRollup": {
                                        "state": "PENDING",
                                        "contexts": {
                                            "nodes": [
                                                {
                                                    "__typename": "CheckRun",
                                                    "name": "build",
                                                    "status": "IN_PROGRESS",
                                                    "conclusion": "",
                                                    "detailsUrl": "",
                                                    "isRequired": True,
                                                },
                                            ],
                                        },
                                    },
                                },
                            },
                        ],
                    },
                },
            },
        }
        with (
            patch(
                "get_pr_checks.assert_gh_authenticated",
            ),
            patch(
                "get_pr_checks.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "get_pr_checks.gh_graphql",
                return_value=gql_data,
            ),
            patch(
                "get_pr_checks.time.monotonic",
                side_effect=[0.0, 999.0],
            ),
            patch(
                "get_pr_checks.time.sleep",
            ),
        ):
            rc = main(
                [
                    "--pull-request",
                    "42",
                    "--wait",
                    "--timeout-seconds",
                    "10",
                    "--output-format",
                    "human",
                ]
            )
        assert rc == 7
        captured = capsys.readouterr()
        assert "Timeout" in captured.out

    def test_wait_timeout_json_suppresses_stderr(self, capsys):
        """--wait timeout with --output-format json suppresses stderr."""
        gql_data = {
            "repository": {
                "pullRequest": {
                    "mergeable": "MERGEABLE",
                    "mergeStateStatus": "CLEAN",
                    "number": 42,
                    "commits": {
                        "nodes": [
                            {
                                "commit": {
                                    "statusCheckRollup": {
                                        "state": "PENDING",
                                        "contexts": {
                                            "nodes": [
                                                {
                                                    "__typename": "CheckRun",
                                                    "name": "build",
                                                    "status": "IN_PROGRESS",
                                                    "conclusion": "",
                                                    "detailsUrl": "",
                                                    "isRequired": True,
                                                },
                                            ],
                                        },
                                    },
                                },
                            },
                        ],
                    },
                },
            },
        }
        with (
            patch(
                "get_pr_checks.assert_gh_authenticated",
            ),
            patch(
                "get_pr_checks.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "get_pr_checks.gh_graphql",
                return_value=gql_data,
            ),
            patch(
                "get_pr_checks.time.monotonic",
                side_effect=[0.0, 999.0],
            ),
            patch(
                "get_pr_checks.time.sleep",
            ),
        ):
            rc = main(
                [
                    "--pull-request",
                    "42",
                    "--wait",
                    "--timeout-seconds",
                    "10",
                    "--output-format",
                    "json",
                ]
            )
        assert rc == 7
        captured = capsys.readouterr()
        assert captured.err == ""

    def test_wait_transient_empty_tags_incomplete(self, capsys):
        """#2304: --wait that exhausts its budget while the rollup is empty
        returns 7 and tags ChecksIncomplete, not a premature PASS."""
        empty_gql = {
            "repository": {
                "pullRequest": {
                    "mergeable": "MERGEABLE",
                    "mergeStateStatus": "CLEAN",
                    "number": 42,
                    "commits": {
                        "nodes": [
                            {
                                "commit": {
                                    "statusCheckRollup": {
                                        "state": "PENDING",
                                        "contexts": {"nodes": []},
                                    },
                                },
                            },
                        ],
                    },
                },
            },
        }
        with (
            patch("get_pr_checks.assert_gh_authenticated"),
            patch(
                "get_pr_checks.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "get_pr_checks.gh_graphql",
                return_value=empty_gql,
            ),
            patch(
                "get_pr_checks.time.monotonic",
                side_effect=[0.0, 999.0],
            ),
            patch("get_pr_checks.time.sleep"),
        ):
            rc = main(
                [
                    "--pull-request",
                    "42",
                    "--wait",
                    "--timeout-seconds",
                    "10",
                    "--output-format",
                    "json",
                ]
            )
        assert rc == 7
        output = json.loads(capsys.readouterr().out)
        assert output["Data"]["ChecksIncomplete"] is True
        assert output["Data"]["RequiredState"] == "UNKNOWN"

    @staticmethod
    def _optional_only_gql() -> dict:
        return {
            "repository": {
                "pullRequest": {
                    "mergeable": "MERGEABLE",
                    "mergeStateStatus": "UNSTABLE",
                    "baseRefName": "main",
                    "number": 42,
                    "commits": {
                        "nodes": [
                            {
                                "commit": {
                                    "statusCheckRollup": {
                                        "state": "PENDING",
                                        "contexts": {
                                            "nodes": [
                                                {
                                                    "__typename": "CheckRun",
                                                    "name": "smoke",
                                                    "status": "WAITING",
                                                    "conclusion": None,
                                                    "detailsUrl": "",
                                                    "isRequired": False,
                                                },
                                            ],
                                        },
                                    },
                                },
                            },
                        ],
                    },
                },
            },
        }

    def _run_required_only_wait(self, ruleset: list[str], capsys) -> tuple[int, dict, object]:
        with (
            patch("get_pr_checks.assert_gh_authenticated"),
            patch(
                "get_pr_checks.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch("get_pr_checks.gh_graphql", return_value=self._optional_only_gql()),
            patch("get_pr_checks.fetch_ruleset_required_contexts", return_value=ruleset),
            patch("get_pr_checks.time.monotonic", side_effect=[0.0, 999.0]),
            patch("get_pr_checks.time.sleep") as sleep_mock,
        ):
            rc = main(
                [
                    "--pull-request",
                    "42",
                    "--wait",
                    "--required-only",
                    "--timeout-seconds",
                    "10",
                    "--output-format",
                    "json",
                ]
            )
        return rc, json.loads(capsys.readouterr().out)["Data"], sleep_mock

    def test_required_only_wait_settles_when_branch_requires_no_checks(self, capsys):
        """A waiting optional check must not stall --wait --required-only.

        With no required check, the filtered list is empty by design, not a
        rollup race, so the wait settles at once with an empty required set.
        """
        rc, data, sleep_mock = self._run_required_only_wait([], capsys)

        assert rc == 0
        sleep_mock.assert_not_called()
        assert data["Checks"] == []
        assert data["ChecksIncomplete"] is False
        assert data["RequiredState"] == "SUCCESS"
        assert data["AllPassing"] is False

    def test_required_only_wait_still_reports_a_missing_required_check(self, capsys):
        """Control: when the ruleset requires a check that never reported, the
        settled empty set is not green."""
        rc, data, _ = self._run_required_only_wait(["build"], capsys)

        assert data["Checks"] == []
        assert data["RequiredState"] in ("PENDING", "FAILURE")
        assert data["AllPassing"] is False
        assert rc != 0

    def test_wait_genuine_no_checks_settles_immediately(self, capsys):
        """#2304: --wait settles missing rollups as real no-check PRs."""
        no_checks_gql = {
            "repository": {
                "pullRequest": {
                    "mergeable": "MERGEABLE",
                    "mergeStateStatus": "CLEAN",
                    "number": 42,
                    "commits": {"nodes": [{"commit": {"statusCheckRollup": None}}]},
                },
            },
        }
        with (
            patch("get_pr_checks.assert_gh_authenticated"),
            patch(
                "get_pr_checks.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "get_pr_checks.gh_graphql",
                return_value=no_checks_gql,
            ),
            patch("get_pr_checks.time.sleep") as sleep_mock,
        ):
            rc = main(
                [
                    "--pull-request",
                    "42",
                    "--wait",
                    "--timeout-seconds",
                    "10",
                    "--output-format",
                    "json",
                ]
            )
        assert rc == 0
        sleep_mock.assert_not_called()
        output = json.loads(capsys.readouterr().out)["Data"]
        assert output["HasChecks"] is False
        assert output["ChecksIncomplete"] is False

    def test_wait_empty_then_populated_settles(self, capsys):
        """#2304: a transient empty poll must not terminate --wait; once the
        rollup populates, the populated result wins (no false 'no checks')."""
        empty_gql = {
            "repository": {
                "pullRequest": {
                    "mergeable": "MERGEABLE",
                    "mergeStateStatus": "CLEAN",
                    "number": 42,
                    "commits": {
                        "nodes": [
                            {
                                "commit": {
                                    "statusCheckRollup": {
                                        "state": "PENDING",
                                        "contexts": {"nodes": []},
                                    },
                                },
                            },
                        ],
                    },
                },
            },
        }
        passing_gql = {
            "repository": {
                "pullRequest": {
                    "mergeable": "MERGEABLE",
                    "mergeStateStatus": "CLEAN",
                    "number": 42,
                    "commits": {
                        "nodes": [
                            {
                                "commit": {
                                    "statusCheckRollup": {
                                        "state": "SUCCESS",
                                        "contexts": {
                                            "nodes": [
                                                {
                                                    "__typename": "CheckRun",
                                                    "name": "build",
                                                    "status": "COMPLETED",
                                                    "conclusion": "SUCCESS",
                                                    "detailsUrl": "",
                                                    "isRequired": True,
                                                },
                                            ],
                                        },
                                    },
                                },
                            },
                        ],
                    },
                },
            },
        }
        with (
            patch("get_pr_checks.assert_gh_authenticated"),
            patch(
                "get_pr_checks.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "get_pr_checks.gh_graphql",
                side_effect=[empty_gql, passing_gql],
            ),
            patch(
                "get_pr_checks.time.monotonic",
                side_effect=[0.0, 1.0],
            ),
            patch("get_pr_checks.time.sleep"),
        ):
            rc = main(
                [
                    "--pull-request",
                    "42",
                    "--wait",
                    "--timeout-seconds",
                    "60",
                    "--output-format",
                    "json",
                ]
            )
        assert rc == 0
        output = json.loads(capsys.readouterr().out)["Data"]
        assert output["ChecksIncomplete"] is False
        assert output["PassedCount"] == 1
        assert output["AllPassing"] is True

    def test_no_checks_without_wait_not_incomplete(self, capsys):
        """#2304: without --wait, an empty rollup is reported immediately as a
        genuine no-checks PR (ChecksIncomplete False), unchanged behavior."""
        empty_gql = {
            "repository": {
                "pullRequest": {
                    "mergeable": "MERGEABLE",
                    "mergeStateStatus": "CLEAN",
                    "number": 42,
                    "commits": {"nodes": [{"commit": {"statusCheckRollup": None}}]},
                },
            },
        }
        with (
            patch("get_pr_checks.assert_gh_authenticated"),
            patch(
                "get_pr_checks.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch("get_pr_checks.gh_graphql", return_value=empty_gql),
        ):
            rc = main(["--pull-request", "42", "--output-format", "json"])
        assert rc == 0
        output = json.loads(capsys.readouterr().out)["Data"]
        assert output["HasChecks"] is False
        assert output["ChecksIncomplete"] is False


# ---------------------------------------------------------------------------
# Tests: normalize_check - additional coverage
# ---------------------------------------------------------------------------


class TestNormalizeCheckAdditional:
    def test_status_context_pending(self):
        ctx = {
            "__typename": "StatusContext",
            "context": "ci/pending",
            "state": "PENDING",
            "targetUrl": "",
            "isRequired": False,
        }
        result = normalize_check(ctx)
        assert result["IsPending"] is True
        assert result["IsPassing"] is False

    def test_status_context_expected(self):
        ctx = {
            "__typename": "StatusContext",
            "context": "ci/expected",
            "state": "EXPECTED",
            "targetUrl": "",
            "isRequired": False,
        }
        result = normalize_check(ctx)
        assert result["IsPending"] is True

    def test_status_context_failure(self):
        ctx = {
            "__typename": "StatusContext",
            "context": "ci/failing",
            "state": "FAILURE",
            "targetUrl": "",
            "isRequired": True,
        }
        result = normalize_check(ctx)
        assert result["IsFailing"] is True

    def test_status_context_error(self):
        ctx = {
            "__typename": "StatusContext",
            "context": "ci/error",
            "state": "ERROR",
            "targetUrl": "",
            "isRequired": True,
        }
        result = normalize_check(ctx)
        assert result["IsFailing"] is True

    def test_check_run_cancelled(self):
        ctx = {
            "__typename": "CheckRun",
            "name": "cancelled",
            "status": "COMPLETED",
            "conclusion": "CANCELLED",
            "detailsUrl": "",
            "isRequired": False,
        }
        result = normalize_check(ctx)
        assert result["IsFailing"] is True

    def test_check_run_neutral(self):
        ctx = {
            "__typename": "CheckRun",
            "name": "neutral",
            "status": "COMPLETED",
            "conclusion": "NEUTRAL",
            "detailsUrl": "",
            "isRequired": False,
        }
        result = normalize_check(ctx)
        assert result["IsPassing"] is True

    def test_check_run_skipped(self):
        ctx = {
            "__typename": "CheckRun",
            "name": "skipped",
            "status": "COMPLETED",
            "conclusion": "SKIPPED",
            "detailsUrl": "",
            "isRequired": False,
        }
        result = normalize_check(ctx)
        assert result["IsPassing"] is True

    def test_check_run_missing_fields(self):
        """Handles missing optional fields gracefully."""
        ctx = {"__typename": "CheckRun"}
        result = normalize_check(ctx)
        assert result["Name"] == ""
        assert result["State"] == ""
        assert result["Conclusion"] == ""

    def test_no_typename_returns_none(self):
        result = normalize_check({})
        assert result is None


# ---------------------------------------------------------------------------
# Tests: fetch_checks - unit tests
# ---------------------------------------------------------------------------


class TestFetchChecks:
    def test_not_found_error(self):
        with patch(
            "get_pr_checks.gh_graphql",
            side_effect=RuntimeError("Could not resolve to a PullRequest"),
        ):
            result = fetch_checks("o", "r", 999)
        assert result["Error"] == "NotFound"

    def test_generic_api_error(self):
        with patch(
            "get_pr_checks.gh_graphql",
            side_effect=RuntimeError("upstream exploded"),
        ):
            result = fetch_checks("o", "r", 1)
        assert result["Error"] == "ApiError"
        assert "upstream exploded" in result["Message"]

    def test_pr_none_in_response(self):
        with patch(
            "get_pr_checks.gh_graphql",
            return_value={"repository": {"pullRequest": None}},
        ):
            result = fetch_checks("o", "r", 1)
        assert result["Error"] == "NotFound"

    def test_fetch_checks_reports_earliest_suite_created_at_as_push_time(self):
        resp = _rollup_response([_check_run_node("test", "COMPLETED", "SUCCESS")])
        commit = resp["repository"]["pullRequest"]["commits"]["nodes"][0]["commit"]
        commit["checkSuites"] = {
            "nodes": [
                {"createdAt": "2026-10-12T10:05:00Z"},
                {"createdAt": "2026-10-12T10:01:00Z"},
                {"createdAt": None},
            ]
        }
        with patch("get_pr_checks.gh_graphql", return_value=resp):
            result = fetch_checks("o", "r", 42)
        assert result["HeadPushedAt"] == "2026-10-12T10:01:00Z"

    def test_fetch_checks_push_time_none_without_suites(self):
        resp = _rollup_response([_check_run_node("test", "COMPLETED", "SUCCESS")])
        with patch("get_pr_checks.gh_graphql", return_value=resp):
            result = fetch_checks("o", "r", 42)
        assert result["HeadPushedAt"] is None

    def test_fetch_checks_includes_merge_state(self):
        nodes = [_check_run_node("test", "COMPLETED", "SUCCESS")]
        with patch(
            "get_pr_checks.gh_graphql",
            return_value=_rollup_response(nodes, mergeable="CONFLICTING"),
        ):
            result = fetch_checks("o", "r", 42)
        assert result["MergeState"] == "CONFLICTING"

    def test_empty_commits(self):
        with patch(
            "get_pr_checks.gh_graphql",
            return_value={
                "repository": {
                    "pullRequest": {
                        "mergeable": "MERGEABLE",
                        "number": 1,
                        "commits": {"nodes": []},
                    },
                },
            },
        ):
            result = fetch_checks("o", "r", 1)
        assert result["HasChecks"] is False
        assert result["AllState"] == "UNKNOWN"

    def test_no_rollup(self):
        with patch(
            "get_pr_checks.gh_graphql",
            return_value={
                "repository": {
                    "pullRequest": {
                        "mergeable": "MERGEABLE",
                        "number": 1,
                        "commits": {
                            "nodes": [
                                {"commit": {"statusCheckRollup": None}},
                            ],
                        },
                    },
                },
            },
        ):
            result = fetch_checks("o", "r", 1)
        assert result["HasChecks"] is False


# ---------------------------------------------------------------------------
# Tests: build_output - additional coverage
# ---------------------------------------------------------------------------


class TestBuildOutputAdditional:
    def test_conflicting_merge_ref_blocks_all_passing(self):
        check_data = {
            "Number": 42,
            "HasChecks": True,
            "AllState": "SUCCESS",
            "MergeState": "CONFLICTING",
            "Checks": [
                _check("test", passing=True, required=True, conclusion="SUCCESS"),
            ],
        }

        output = build_output(check_data, "o", "r")

        assert output["AllPassing"] is False
        assert output["MergeRefUsable"] is False
        assert output["MergeState"] == "CONFLICTING"
        assert "merge ref cannot be built" in output["MergeStateWarning"]

    def test_unknown_merge_ref_blocks_all_passing(self):
        check_data = {
            "Number": 42,
            "HasChecks": True,
            "AllState": "SUCCESS",
            "MergeState": "UNKNOWN",
            "Checks": [
                _check("test", passing=True, required=True, conclusion="SUCCESS"),
            ],
        }

        output = build_output(check_data, "o", "r")

        assert output["AllPassing"] is False
        assert output["MergeRefUsable"] is False
        assert "unknown" in output["MergeStateWarning"].lower()

    def test_dirty_merge_state_status_blocks_all_passing(self):
        check_data = {
            "Number": 42,
            "HasChecks": True,
            "AllState": "SUCCESS",
            "MergeState": "MERGEABLE",
            "MergeStateStatus": "DIRTY",
            "Checks": [
                _check("test", passing=True, required=True, conclusion="SUCCESS"),
            ],
        }

        output = build_output(check_data, "o", "r")

        assert output["AllPassing"] is False
        assert output["MergeRefUsable"] is False
        assert "dirty merge state" in output["MergeStateWarning"]

    def test_null_merge_state_status_blocks_all_passing(self):
        """An explicit null mergeStateStatus is unknown, so it must fail closed."""
        check_data = {
            "Number": 42,
            "HasChecks": True,
            "AllState": "SUCCESS",
            "MergeState": "MERGEABLE",
            "MergeStateStatus": None,
            "Checks": [
                _check("test", passing=True, required=True, conclusion="SUCCESS"),
            ],
        }

        output = build_output(check_data, "o", "r")

        assert output["MergeStateStatus"] == "UNKNOWN"
        assert output["MergeRefUsable"] is False
        assert output["AllPassing"] is False
        assert "merge state status is unknown" in output["MergeStateWarning"]

    def test_absent_merge_state_status_defaults_to_clean(self):
        """A legacy payload that never queried the field keeps the CLEAN default."""
        check_data = {
            "Number": 42,
            "HasChecks": True,
            "AllState": "SUCCESS",
            "MergeState": "MERGEABLE",
            "Checks": [
                _check("test", passing=True, required=True, conclusion="SUCCESS"),
            ],
        }

        output = build_output(check_data, "o", "r")

        assert output["MergeStateStatus"] == "CLEAN"
        assert output["MergeRefUsable"] is True
        assert output["AllPassing"] is True
        assert output["MergeStateWarning"] == ""

    def test_no_checks_not_all_passing(self):
        """No checks means AllPassing is False."""
        check_data = {
            "Number": 42,
            "HasChecks": True,
            "AllState": "SUCCESS",
            "Checks": [],
        }
        output = build_output(check_data, "o", "r")
        assert output["AllPassing"] is False

    def test_pending_count(self):
        check_data = {
            "Number": 42,
            "HasChecks": True,
            "AllState": "PENDING",
            "Checks": [
                {
                    "Name": "build",
                    "IsPassing": False,
                    "IsFailing": False,
                    "IsPending": True,
                    "IsRequired": True,
                    "State": "IN_PROGRESS",
                    "Conclusion": "",
                    "DetailsUrl": "",
                },
            ],
        }
        output = build_output(check_data, "o", "r")
        assert output["PendingCount"] == 1
        assert output["AllPassing"] is False

    def test_failed_pending_duplicate_counts_as_failed_and_pending(self):
        checks = dedupe_checks(
            [
                _check("build", failing=True, conclusion="FAILURE"),
                _check("build", pending=True, state="IN_PROGRESS"),
            ]
        )
        check_data = {
            "Number": 42,
            "HasChecks": True,
            "AllState": "FAILURE",
            "Checks": checks,
        }
        output = build_output(check_data, "o", "r")
        assert output["FailedCount"] == 1
        assert output["PendingCount"] == 1
        assert output["FailedRequiredChecks"] == ["build"]
        assert output["PendingRequiredChecks"] == ["build"]
        assert output["AllPassing"] is False

    def test_passing_pending_duplicate_counts_as_pending_not_all_passing(self):
        checks = dedupe_checks(
            [
                _check("build", passing=True, conclusion="SUCCESS"),
                _check("build", pending=True, state="IN_PROGRESS"),
            ]
        )
        check_data = {
            "Number": 42,
            "HasChecks": True,
            "AllState": "PENDING",
            "Checks": checks,
        }
        output = build_output(check_data, "o", "r")
        assert output["FailedCount"] == 0
        assert output["PendingCount"] == 1
        assert output["AllPassing"] is False

    def test_has_checks_false(self):
        check_data = {
            "Number": 42,
            "HasChecks": False,
            "AllState": "UNKNOWN",
            "Checks": [],
        }
        output = build_output(check_data, "o", "r")
        assert output["AllPassing"] is False

    def test_null_checks_list_is_empty(self):
        check_data = {
            "Number": 42,
            "HasChecks": True,
            "AllState": "UNKNOWN",
            "Checks": None,
        }
        output = build_output(check_data, "o", "r")
        assert output["Checks"] == []
        assert output["AllPassing"] is False

    def test_malformed_checks_payload_is_rejected(self):
        check_data = {
            "Number": 42,
            "HasChecks": True,
            "AllState": "UNKNOWN",
            "Checks": {"Name": "build"},
        }
        with pytest.raises(ValueError, match="Checks must be a list"):
            build_output(check_data, "o", "r")


# ---------------------------------------------------------------------------
# Tests: dedupe_checks (superseded check runs, Issue #2208)
# ---------------------------------------------------------------------------


class TestDedupeChecks:
    def test_empty_list_returns_empty(self):
        assert dedupe_checks([]) == []

    def test_single_check_passes_through(self):
        checks = [_check("build", passing=True)]
        assert dedupe_checks(checks) == checks

    def test_distinct_names_preserved_in_order(self):
        checks = [
            _check("build", passing=True),
            _check("test", failing=True),
            _check("lint", pending=True),
        ]
        result = dedupe_checks(checks)
        assert [c["Name"] for c in result] == ["build", "test", "lint"]

    def test_passing_supersedes_earlier_failure(self):
        """A re-run SUCCESS wins over a stale FAILURE for the same name."""
        checks = [
            _check("Validate PR", failing=True, conclusion="FAILURE"),
            _check("Validate PR", passing=True, conclusion="SUCCESS"),
        ]
        result = dedupe_checks(checks)
        assert len(result) == 1
        assert result[0]["IsPassing"] is True
        assert result[0]["IsFailing"] is False

    def test_passing_supersedes_later_failure(self):
        """Order does not matter: a passing run wins even when seen first."""
        checks = [
            _check("Validate PR", passing=True, conclusion="SUCCESS"),
            _check("Validate PR", failing=True, conclusion="FAILURE"),
        ]
        result = dedupe_checks(checks)
        assert len(result) == 1
        assert result[0]["IsPassing"] is True

    def test_non_required_duplicate_cannot_override_required_failure(self):
        checks = [
            _check("security", passing=True, conclusion="SUCCESS", required=False),
            _check("security", failing=True, conclusion="FAILURE", required=True),
        ]
        result = dedupe_checks(checks)
        assert len(result) == 1
        assert result[0]["IsFailing"] is True
        assert result[0]["IsRequired"] is True

    def test_null_name_collapses_to_empty_name(self):
        """Explicit null names dedupe through the empty-name bucket."""
        checks = [
            {**_check("ignored", failing=True, conclusion="FAILURE"), "Name": None},
            {**_check("", passing=True, conclusion="SUCCESS"), "Name": ""},
        ]
        result = dedupe_checks(checks)
        assert len(result) == 1
        assert result[0]["Name"] == ""
        assert result[0]["IsPassing"] is True

    def test_real_failure_with_no_passing_run_survives(self):
        """No passing run means the failing entry is kept (true failure)."""
        checks = [
            _check("test", failing=True, conclusion="FAILURE"),
            _check("test", failing=True, conclusion="TIMED_OUT"),
        ]
        result = dedupe_checks(checks)
        assert len(result) == 1
        assert result[0]["IsFailing"] is True

    def test_failure_supersedes_unknown_conclusion(self):
        """Unknown conclusions do not hide real failures."""
        checks = [
            _check("test", conclusion="UNKNOWN"),
            _check("test", failing=True, conclusion="FAILURE"),
        ]
        result = dedupe_checks(checks)
        assert len(result) == 1
        assert result[0]["Conclusion"] == "FAILURE"
        assert result[0]["IsFailing"] is True

    def test_failure_supersedes_pending_but_keeps_pending_signal(self):
        """A pending re-run keeps wait polling active after a failure."""
        checks = [
            _check("build", failing=True, conclusion="FAILURE"),
            _check("build", pending=True, state="IN_PROGRESS"),
        ]
        result = dedupe_checks(checks)
        assert len(result) == 1
        assert result[0]["IsFailing"] is True
        assert result[0]["IsPending"] is True

    def test_passing_supersedes_pending_but_keeps_pending_signal(self):
        """A same-name pending run keeps wait polling active."""
        checks = [
            _check("build", pending=True, state="IN_PROGRESS"),
            _check("build", passing=True, conclusion="SUCCESS"),
        ]
        result = dedupe_checks(checks)
        assert len(result) == 1
        assert result[0]["IsPassing"] is True
        assert result[0]["IsPending"] is True

    def test_status_context_dedupes_by_name(self):
        """StatusContext entries dedupe by Name like CheckRun entries."""
        checks = [
            {
                "Name": "ci/travis",
                "Type": "StatusContext",
                "State": "FAILURE",
                "Conclusion": "FAILURE",
                "DetailsUrl": "",
                "IsRequired": True,
                "IsPending": False,
                "IsPassing": False,
                "IsFailing": True,
            },
            {
                "Name": "ci/travis",
                "Type": "StatusContext",
                "State": "SUCCESS",
                "Conclusion": "SUCCESS",
                "DetailsUrl": "",
                "IsRequired": True,
                "IsPending": False,
                "IsPassing": True,
                "IsFailing": False,
            },
        ]
        result = dedupe_checks(checks)
        assert len(result) == 1
        assert result[0]["IsPassing"] is True

    def test_check_run_preferred_over_same_name_status_context(self):
        """A StatusContext duplicate cannot mask a failing CheckRun."""
        checks = [
            {
                "Name": "build",
                "Type": "StatusContext",
                "State": "SUCCESS",
                "Conclusion": "SUCCESS",
                "DetailsUrl": "",
                "IsRequired": True,
                "IsPending": False,
                "IsPassing": True,
                "IsFailing": False,
            },
            _check("build", failing=True, conclusion="FAILURE"),
        ]
        result = dedupe_checks(checks)
        assert len(result) == 1
        assert result[0]["Type"] == "CheckRun"
        assert result[0]["IsFailing"] is True


# ---------------------------------------------------------------------------
# Tests: fetch_checks + main with superseded runs (Issue #2208 scenario)
# ---------------------------------------------------------------------------


class TestSupersededCheckRuns:
    def test_fetch_checks_collapses_superseded_failure(self):
        """fetch_checks dedupes a stale FAILURE against a fresh SUCCESS."""
        nodes = [
            _check_run_node("Validate PR", "COMPLETED", "FAILURE"),
            _check_run_node("Validate PR", "COMPLETED", "SUCCESS"),
        ]
        with patch(
            "get_pr_checks.gh_graphql",
            return_value=_rollup_response(nodes),
        ):
            result = fetch_checks("o", "r", 2201)
        assert len(result["Checks"]) == 1
        assert result["Checks"][0]["IsPassing"] is True

    def test_main_conflicting_merge_ref_returns_1(self, capsys):
        nodes = [_check_run_node("Validate PR", "COMPLETED", "SUCCESS")]
        with (
            patch(
                "get_pr_checks.assert_gh_authenticated",
            ),
            patch(
                "get_pr_checks.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "get_pr_checks.gh_graphql",
                return_value=_rollup_response(nodes, mergeable="CONFLICTING"),
            ),
        ):
            rc = main(["--pull-request", "3478"])
        assert rc == 1
        data = json.loads(capsys.readouterr().out)["Data"]
        assert data["AllPassing"] is False
        assert data["MergeRefUsable"] is False
        assert data["MergeState"] == "CONFLICTING"

    def test_main_unknown_merge_ref_returns_1(self, capsys):
        nodes = [_check_run_node("Validate PR", "COMPLETED", "SUCCESS")]
        with (
            patch(
                "get_pr_checks.assert_gh_authenticated",
            ),
            patch(
                "get_pr_checks.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "get_pr_checks.gh_graphql",
                return_value=_rollup_response(nodes, mergeable="UNKNOWN"),
            ),
        ):
            rc = main(["--pull-request", "3478"])
        assert rc == 1
        data = json.loads(capsys.readouterr().out)["Data"]
        assert data["AllPassing"] is False
        assert data["MergeRefUsable"] is False
        assert data["MergeState"] == "UNKNOWN"

    def test_main_superseded_failure_returns_0(self, capsys):
        """End-to-end: PR #2201 shape (stale FAILURE + fresh SUCCESS) is ready.

        Reproduces Issue #2208: an older Validate PR run failed while a newer
        run succeeded on the same commit. Before the fix, FailedCount was 1
        and the exit code was 1; after dedupe it is 0.
        """
        nodes = [
            _check_run_node("Validate PR", "COMPLETED", "FAILURE"),
            _check_run_node("Validate PR", "COMPLETED", "SUCCESS"),
        ]
        with (
            patch(
                "get_pr_checks.assert_gh_authenticated",
            ),
            patch(
                "get_pr_checks.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "get_pr_checks.gh_graphql",
                return_value=_rollup_response(nodes),
            ),
        ):
            rc = main(["--pull-request", "2201"])
        assert rc == 0
        output = json.loads(capsys.readouterr().out)
        assert output["Data"]["FailedCount"] == 0
        assert output["Data"]["PassedCount"] == 1
        assert output["Data"]["AllPassing"] is True

    def test_main_genuine_failure_still_returns_1(self, capsys):
        """A name with only failing runs still blocks (no false PASS)."""
        nodes = [
            _check_run_node("test", "COMPLETED", "FAILURE"),
            _check_run_node("test", "COMPLETED", "FAILURE"),
        ]
        with (
            patch(
                "get_pr_checks.assert_gh_authenticated",
            ),
            patch(
                "get_pr_checks.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "get_pr_checks.gh_graphql",
                return_value=_rollup_response(nodes),
            ),
        ):
            rc = main(["--pull-request", "42"])
        assert rc == 1
        output = json.loads(capsys.readouterr().out)
        assert output["Data"]["FailedCount"] == 1

    def test_main_cancelled_then_success_required_only_returns_0(self, capsys):
        """Regression for issue #2308: stale CANCELLED + fresh SUCCESS on a
        required check should exit 0 under --required-only.

        Reproduces PR #2289: ``Validate PR`` and ``Validate PR title`` each had
        a stale CANCELLED run alongside a fresh SUCCESS, both required. Before
        the fix this exited 1 and reported AllState=FAILURE; after dedupe
        the SUCCESS wins and the script reports AllPassing=true.
        """
        nodes = [
            _check_run_node("Validate PR", "COMPLETED", "CANCELLED"),
            _check_run_node("Validate PR", "COMPLETED", "SUCCESS"),
            _check_run_node("Validate PR title", "COMPLETED", "CANCELLED"),
            _check_run_node("Validate PR title", "COMPLETED", "SUCCESS"),
        ]
        with (
            patch(
                "get_pr_checks.assert_gh_authenticated",
            ),
            patch(
                "get_pr_checks.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "get_pr_checks.gh_graphql",
                return_value=_rollup_response(nodes),
            ),
        ):
            rc = main(["--pull-request", "2289", "--required-only"])
        assert rc == 0
        output = json.loads(capsys.readouterr().out)
        data = output["Data"]
        assert data["FailedCount"] == 0
        assert data["PassedCount"] == 2
        assert data["AllPassing"] is True
        # Each required check name appears exactly once after dedupe.
        names = [c["Name"] for c in data["Checks"]]
        assert names.count("Validate PR") == 1
        assert names.count("Validate PR title") == 1

    def test_skipped_winner_with_pending_sibling_excluded_from_required(self, capsys):
        """Issue #2614: a required check whose dedupe winner is COMPLETED with
        Conclusion=SKIPPED must be excluded from PendingRequiredChecks, even
        when a stale sibling row for the same name is PENDING.

        Reproduces PR #2611: ``Run Python Tests`` published a CheckRun
        (COMPLETED/SKIPPED) and a StatusContext (PENDING) on the same commit.
        dedupe_checks ORs IsPending onto the winner, so the SKIPPED winner
        carried IsPending=true; before the fix the name was listed in
        PendingRequiredChecks while test_pr_merge_ready.py treated the same
        skipped check as non-blocking, so the two helpers disagreed. After the
        fix, extract_required_check_lists classifies a passing (including
        SKIPPED) required check as non-pending. The IsPending OR on the row is
        retained for wait polling, so the aggregate PendingCount still reflects
        the stale sibling; the acceptance criterion is PendingRequiredChecks.
        """
        nodes = [
            _check_run_node("Run Python Tests", "COMPLETED", "SKIPPED"),
            {
                "__typename": "StatusContext",
                "context": "Run Python Tests",
                "state": "PENDING",
                "targetUrl": "",
                "isRequired": True,
            },
        ]
        with (
            patch(
                "get_pr_checks.assert_gh_authenticated",
            ),
            patch(
                "get_pr_checks.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "get_pr_checks.gh_graphql",
                return_value=_rollup_response(nodes),
            ),
        ):
            rc = main(["--pull-request", "2611", "--required-only"])
        output = json.loads(capsys.readouterr().out)
        data = output["Data"]
        # The skipped required check is no longer reported as pending-required.
        assert data["PendingRequiredChecks"] == []
        # Exit code does not block on the stale pending sibling: no required
        # check is failing and none is pending-required.
        assert rc == 0

    def test_dual_row_required_or_semantics(self, capsys):
        """Issue #2325: When a check name has both CheckRun (not required) and
        StatusContext (required), --required-only should include it because any
        row carries isRequired=true.

        Reproduces scenario: Analyst and QA checks publish both a CheckRun and a
        StatusContext; the CheckRun is isRequired=false but the StatusContext is
        isRequired=true. The name should be treated as required.
        """
        nodes = [
            {
                "__typename": "CheckRun",
                "name": "Analyst",
                "status": "IN_PROGRESS",
                "conclusion": "",
                "detailsUrl": "",
                "isRequired": False,
            },
            {
                "__typename": "StatusContext",
                "context": "Analyst",
                "state": "PENDING",
                "targetUrl": "",
                "isRequired": True,
            },
            {
                "__typename": "CheckRun",
                "name": "QA",
                "status": "IN_PROGRESS",
                "conclusion": "",
                "detailsUrl": "",
                "isRequired": False,
            },
            {
                "__typename": "StatusContext",
                "context": "QA",
                "state": "PENDING",
                "targetUrl": "",
                "isRequired": True,
            },
        ]
        with (
            patch(
                "get_pr_checks.assert_gh_authenticated",
            ),
            patch(
                "get_pr_checks.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "get_pr_checks.gh_graphql",
                return_value=_rollup_response(nodes),
            ),
        ):
            main(["--pull-request", "2325", "--required-only"])
        output = json.loads(capsys.readouterr().out)
        data = output["Data"]
        assert data["PendingCount"] == 2
        names = [c["Name"] for c in data["Checks"]]
        assert "Analyst" in names
        assert "QA" in names
        assert data["PendingRequiredChecks"] == ["Analyst", "QA"]
        checks = {c["Name"]: c for c in data["Checks"]}
        assert checks["Analyst"]["IsRequired"] is True
        assert checks["QA"]["IsRequired"] is True

    def test_failed_required_check_required_only_includes_failed_list(self, capsys):
        """Issue #2325: --required-only output should expose FailedRequiredChecks
        list so downstream agents can distinguish pending vs. failed required checks.

        When a required check fails, it must appear in both Checks[] and
        FailedRequiredChecks[] (new field).
        """
        nodes = [
            _check_run_node("CI/lint", "COMPLETED", "FAILURE", required=True),
            _check_run_node("CI/test", "IN_PROGRESS", "", required=True),
        ]
        with (
            patch(
                "get_pr_checks.assert_gh_authenticated",
            ),
            patch(
                "get_pr_checks.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "get_pr_checks.gh_graphql",
                return_value=_rollup_response(nodes),
            ),
        ):
            main(["--pull-request", "2325", "--required-only"])
        output = json.loads(capsys.readouterr().out)
        data = output["Data"]
        # Should have both failed and pending required checks visible.
        assert data["FailedCount"] == 1
        assert data["PendingCount"] == 1
        # New fields for structured output to downstream agents.
        assert "FailedRequiredChecks" in data, (
            "Expected FailedRequiredChecks list in --required-only output"
        )
        assert "PendingRequiredChecks" in data, (
            "Expected PendingRequiredChecks list in --required-only output"
        )
        assert "CI/lint" in data["FailedRequiredChecks"], (
            "Expected failed required check in FailedRequiredChecks list"
        )
        assert "CI/test" in data["PendingRequiredChecks"], (
            "Expected pending required check in PendingRequiredChecks list"
        )

    def test_required_only_paginates_pending_review_checks(self, capsys):
        """Issue #2325: required review checks after the first 100 contexts
        must stay visible to --required-only callers."""
        first_page = _rollup_response_with_commit_oid(
            [_check_run_node("Validate PR", "COMPLETED", "SUCCESS", required=True)],
            state="PENDING",
            page_info={"hasNextPage": True, "endCursor": "cursor-1"},
            total_count=102,
        )
        second_page = _contexts_page_response(
            [
                {
                    "__typename": "CheckRun",
                    "name": "Analyst Review",
                    "status": "QUEUED",
                    "conclusion": "",
                    "detailsUrl": "",
                    "isRequired": True,
                },
                {
                    "__typename": "CheckRun",
                    "name": "QA Review",
                    "status": "QUEUED",
                    "conclusion": "",
                    "detailsUrl": "",
                    "isRequired": True,
                },
            ]
        )
        with (
            patch(
                "get_pr_checks.assert_gh_authenticated",
            ),
            patch(
                "get_pr_checks.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "get_pr_checks.gh_graphql",
                side_effect=[first_page, second_page],
            ),
        ):
            rc = main(["--pull-request", "2325", "--required-only"])

        output = json.loads(capsys.readouterr().out)
        data = output["Data"]
        assert rc == 0
        assert data["PendingRequiredChecks"] == ["Analyst Review", "QA Review"]
        assert data["PendingCount"] == 2
        assert data["AllPassing"] is False

    def test_required_only_fails_closed_when_contexts_page_missing(self, capsys):
        first_page = _rollup_response_with_commit_oid(
            [_check_run_node("Validate PR", "COMPLETED", "SUCCESS", required=True)],
            state="PENDING",
            page_info={"hasNextPage": True, "endCursor": None},
            total_count=101,
        )
        with (
            patch(
                "get_pr_checks.assert_gh_authenticated",
            ),
            patch(
                "get_pr_checks.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "get_pr_checks.gh_graphql",
                return_value=first_page,
            ),
        ):
            rc = main(["--pull-request", "2325", "--required-only"])

        output = json.loads(capsys.readouterr().out)
        data = output["Data"]
        assert rc == 7
        assert data["ChecksIncomplete"] is True
        assert data["AllPassing"] is False


# ---------------------------------------------------------------------------
# Tests: MissingRequired (issue #4359)
# ---------------------------------------------------------------------------


class TestMissingRequired:
    """Required checks that never reported are invisible to isRequired logic.

    fetch_ruleset_required_contexts + find_missing_required bridge that gap.
    """

    def _green_rollup(self, check_name: str = "Run Python Tests"):
        """A single passing required check -- looks green to isRequired logic."""
        return _rollup_response(
            [_check_run_node(check_name, "COMPLETED", "SUCCESS", required=True)],
            state="SUCCESS",
            mergeable="MERGEABLE",
            merge_state_status="CLEAN",
        )

    def test_missing_required_returned_when_ruleset_contexts_provided(self, capsys):
        """MissingRequiredChecks lists checks in the ruleset but absent from rollup."""
        rollup = self._green_rollup("Run Python Tests")
        ruleset = ["Run Python Tests", "Validate PR", "PR Validation"]

        with (
            patch("get_pr_checks.assert_gh_authenticated"),
            patch(
                "get_pr_checks.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch("get_pr_checks.gh_graphql", return_value=rollup),
            patch(
                "get_pr_checks.fetch_ruleset_required_contexts",
                return_value=ruleset,
            ),
        ):
            rc = main(["--pull-request", "4009", "--output-format", "json"])

        output = json.loads(capsys.readouterr().out)
        data = output["Data"]
        assert rc == 1, "exit 1 when missing required checks"
        assert set(data["MissingRequiredChecks"]) == {"Validate PR", "PR Validation"}
        assert data["AllPassing"] is False

    def _run_human(self, rollup, ruleset, capsys):
        with (
            patch("get_pr_checks.assert_gh_authenticated"),
            patch(
                "get_pr_checks.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch("get_pr_checks.gh_graphql", return_value=rollup),
            patch(
                "get_pr_checks.fetch_ruleset_required_contexts",
                return_value=ruleset,
            ),
        ):
            rc = main(["--pull-request", "4009", "--output-format", "human"])
        captured = capsys.readouterr()
        return rc, captured.out + captured.err

    def test_missing_required_human_summary_includes_recovery_hint(self, capsys):
        """Issue #5162: MISSING output points the operator at close/reopen."""
        rc, text = self._run_human(
            self._green_rollup("Run Python Tests"),
            ["Run Python Tests", "Validate PR"],
            capsys,
        )

        assert rc == 1
        assert "never reported" in text
        assert "MISSING: Validate PR" in text
        assert "close and reopen the PR" in text
        assert "Required check never reported" in text

    def test_missing_required_hint_follows_truncated_name_list(self, capsys):
        """The hint survives the 3-name truncation of the MISSING list."""
        names = [f"Check {i}" for i in range(5)]
        _, text = self._run_human(
            self._green_rollup("Run Python Tests"),
            ["Run Python Tests", *names],
            capsys,
        )

        assert "5 required check(s) never reported" in text
        assert "...)" in text
        assert "close and reopen the PR" in text

    def test_all_required_present_has_no_recovery_hint(self, capsys):
        """Positive control: nothing is missing, so no recovery hint appears."""
        rc, text = self._run_human(
            self._green_rollup("Run Python Tests"),
            ["Run Python Tests"],
            capsys,
        )

        assert rc == 0
        assert "close and reopen" not in text

    def test_failed_check_has_no_recovery_hint(self, capsys):
        """A failing (reported) check needs a code fix, not close/reopen."""
        rollup = _rollup_response(
            [_check_run_node("Run Python Tests", "COMPLETED", "FAILURE", required=True)],
            state="FAILURE",
            mergeable="MERGEABLE",
            merge_state_status="BLOCKED",
        )
        rc, text = self._run_human(rollup, ["Run Python Tests"], capsys)

        assert rc == 1
        assert "close and reopen" not in text

    def test_ruleset_fetch_failure_exits_3(self, capsys):
        """Ruleset API failure cannot report passing checks."""
        rollup = self._green_rollup()
        with (
            patch("get_pr_checks.assert_gh_authenticated"),
            patch(
                "get_pr_checks.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch("get_pr_checks.gh_graphql", return_value=rollup),
            patch(
                "get_pr_checks.fetch_ruleset_required_contexts",
                return_value=None,
            ),
        ):
            rc = main(["--pull-request", "4009", "--output-format", "json"])

        output = json.loads(capsys.readouterr().out)
        assert rc == 3
        assert output["Success"] is False
        assert output["Error"]["Type"] == "ApiError"

    def test_missing_required_empty_when_all_reported(self, capsys):
        """MissingRequiredChecks is [] when every ruleset check reported."""
        rollup = self._green_rollup("Run Python Tests")
        ruleset = ["Run Python Tests"]
        with (
            patch("get_pr_checks.assert_gh_authenticated"),
            patch(
                "get_pr_checks.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch("get_pr_checks.gh_graphql", return_value=rollup),
            patch(
                "get_pr_checks.fetch_ruleset_required_contexts",
                return_value=ruleset,
            ),
        ):
            rc = main(["--pull-request", "4009", "--output-format", "json"])

        output = json.loads(capsys.readouterr().out)
        data = output["Data"]
        assert rc == 0
        assert data["MissingRequiredChecks"] == []

    def test_non_required_same_name_does_not_satisfy_ruleset(self, capsys):
        rollup = _rollup_response(
            [
                _check_run_node(
                    "Validate PR",
                    "COMPLETED",
                    "SUCCESS",
                    required=False,
                )
            ],
            state="SUCCESS",
        )
        with (
            patch("get_pr_checks.assert_gh_authenticated"),
            patch(
                "get_pr_checks.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch("get_pr_checks.gh_graphql", return_value=rollup),
            patch(
                "get_pr_checks.fetch_ruleset_required_contexts",
                return_value=["Validate PR"],
            ),
        ):
            rc = main(["--pull-request", "4009", "--output-format", "json"])

        data = json.loads(capsys.readouterr().out)["Data"]
        assert rc == 1
        assert data["MissingRequiredChecks"] == ["Validate PR"]

    def test_uses_pr_base_branch_by_default(self, capsys):
        rollup = _rollup_response(
            [
                _check_run_node(
                    "Release Validation",
                    "COMPLETED",
                    "SUCCESS",
                    required=True,
                )
            ],
            state="SUCCESS",
            base_branch="release/1.0",
        )
        with (
            patch("get_pr_checks.assert_gh_authenticated"),
            patch(
                "get_pr_checks.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch("get_pr_checks.gh_graphql", return_value=rollup),
            patch(
                "get_pr_checks.fetch_ruleset_required_contexts",
                return_value=["Release Validation"],
            ) as mock_fetch,
        ):
            rc = main(["--pull-request", "4009", "--output-format", "json"])

        assert rc == 0
        mock_fetch.assert_called_once_with("o", "r", "release/1.0")
        assert json.loads(capsys.readouterr().out)["Data"]["BaseBranch"] == "release/1.0"

    def test_base_branch_empty_skips_ruleset_fetch(self, capsys):
        """Passing --base-branch '' skips ruleset fetch entirely."""
        rollup = self._green_rollup()
        with (
            patch("get_pr_checks.assert_gh_authenticated"),
            patch(
                "get_pr_checks.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch("get_pr_checks.gh_graphql", return_value=rollup),
            patch("get_pr_checks.fetch_ruleset_required_contexts") as mock_fetch,
        ):
            rc = main(
                [
                    "--pull-request",
                    "4009",
                    "--base-branch",
                    "",
                    "--output-format",
                    "json",
                ]
            )

        mock_fetch.assert_not_called()
        output = json.loads(capsys.readouterr().out)
        assert output["Data"]["MissingRequiredChecks"] is None
        assert rc == 0

    def test_skipped_ruleset_exits_zero_but_required_state_is_unknown(self, capsys):
        """Exit 0 and Status PASS do not prove the required set; RequiredState does.

        The module docstring tells a gating caller to read RequiredState. This
        pins both halves so a change to either one is a deliberate contract edit.
        """
        rollup = self._green_rollup()
        with (
            patch("get_pr_checks.assert_gh_authenticated"),
            patch(
                "get_pr_checks.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch("get_pr_checks.gh_graphql", return_value=rollup),
            patch("get_pr_checks.fetch_ruleset_required_contexts"),
        ):
            rc_json = main(
                ["--pull-request", "4009", "--base-branch", "", "--output-format", "json"]
            )
            json_out = capsys.readouterr().out
            rc_human = main(
                ["--pull-request", "4009", "--base-branch", "", "--output-format", "human"]
            )
            human_out = capsys.readouterr().out

        assert rc_json == 0
        assert rc_human == 0
        assert json.loads(json_out)["Data"]["RequiredState"] == "UNKNOWN"
        assert "[PASS]" in human_out

    def test_ruleset_read_with_green_checks_reports_required_state_success(self, capsys):
        """Control: with the ruleset read and every context reported, RequiredState is SUCCESS."""
        rollup = self._green_rollup("Run Python Tests")
        with (
            patch("get_pr_checks.assert_gh_authenticated"),
            patch(
                "get_pr_checks.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch("get_pr_checks.gh_graphql", return_value=rollup),
            patch(
                "get_pr_checks.fetch_ruleset_required_contexts",
                return_value=["Run Python Tests"],
            ),
        ):
            rc = main(["--pull-request", "4009", "--output-format", "json"])

        output = json.loads(capsys.readouterr().out)
        assert rc == 0
        assert output["Data"]["RequiredState"] == "SUCCESS"

    def test_missing_required_summary_names_checks(self, capsys):
        """Human summary names the missing checks by count and sample."""
        rollup = self._green_rollup("Run Python Tests")
        ruleset = ["Run Python Tests", "A", "B", "C", "D"]
        with (
            patch("get_pr_checks.assert_gh_authenticated"),
            patch(
                "get_pr_checks.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch("get_pr_checks.gh_graphql", return_value=rollup),
            patch(
                "get_pr_checks.fetch_ruleset_required_contexts",
                return_value=ruleset,
            ),
        ):
            rc = main(["--pull-request", "4009", "--output-format", "human"])

        out = capsys.readouterr().out
        assert rc == 1
        assert "MISSING" in out or "missing" in out.lower()
        assert "4" in out  # 4 missing (A, B, C, D)


class TestExitCodePriority:
    def test_incomplete_checks_take_precedence_over_missing_required(self):
        output = {
            "FailedCount": 0,
            "MissingRequiredChecks": ["Validate PR"],
            "MergeRefUsable": True,
        }
        assert _exit_code(output, checks_incomplete=True, timed_out_pending=False) == 7

    def test_timed_out_pending_checks_take_precedence_over_missing_required(self):
        output = {
            "FailedCount": 0,
            "MissingRequiredChecks": ["Validate PR"],
            "MergeRefUsable": True,
        }
        assert _exit_code(output, checks_incomplete=False, timed_out_pending=True) == 7


# ---------------------------------------------------------------------------
# Tests: find_missing_required and fetch_ruleset_required_contexts
# ---------------------------------------------------------------------------


class TestChecksRollupRulesetHelpers:
    """Unit tests for the two new helpers in github_core.checks_rollup."""

    def test_find_missing_required_all_absent(self):
        from github_core.checks_rollup import find_missing_required

        missing = find_missing_required(["A", "B", "C"], set())
        assert missing == ["A", "B", "C"]

    def test_find_missing_required_all_reported(self):
        from github_core.checks_rollup import find_missing_required

        missing = find_missing_required(["A", "B"], {"A", "B", "C"})
        assert missing == []

    def test_find_missing_required_partial(self):
        from github_core.checks_rollup import find_missing_required

        missing = find_missing_required(["A", "B", "C"], {"B"})
        assert missing == ["A", "C"]

    def test_find_missing_required_returns_sorted(self):
        from github_core.checks_rollup import find_missing_required

        missing = find_missing_required(["C", "A", "B"], set())
        assert missing == ["A", "B", "C"]

    def test_fetch_ruleset_required_contexts_parses_api_response(self):
        """Correctly extracts context names from a realistic API payload."""
        import json as _json
        import subprocess

        from github_core.checks_rollup import fetch_ruleset_required_contexts

        payload = [
            {
                "type": "required_status_checks",
                "parameters": {
                    "required_status_checks": [
                        {"context": "Run Python Tests", "integration_id": 1},
                        {"context": "Validate PR", "integration_id": 2},
                    ]
                },
            },
            {
                "type": "pull_request",
                "parameters": {"required_approving_review_count": 1},
            },
        ]

        mock_result = subprocess.CompletedProcess(
            args=["gh", "api", "repos/o/r/rules/branches/main"],
            returncode=0,
            stdout=_json.dumps(payload),
            stderr="",
        )
        with patch("github_core.branch_rules.subprocess.run", return_value=mock_result):
            contexts = fetch_ruleset_required_contexts("o", "r", "main")

        assert contexts == ["Run Python Tests", "Validate PR"]

    def test_fetch_ruleset_required_contexts_flattens_all_pages(self):
        import json as _json
        import subprocess

        from github_core.checks_rollup import fetch_ruleset_required_contexts

        pages = [
            [
                {
                    "type": "required_status_checks",
                    "parameters": {"required_status_checks": [{"context": "Validate PR"}]},
                }
            ],
            [
                {
                    "type": "required_status_checks",
                    "parameters": {"required_status_checks": [{"context": "Run Python Tests"}]},
                }
            ],
        ]
        mock_result = subprocess.CompletedProcess(
            args=[],
            returncode=0,
            stdout=_json.dumps(pages),
            stderr="",
        )
        with patch(
            "github_core.branch_rules.subprocess.run",
            return_value=mock_result,
        ) as mock_run:
            contexts = fetch_ruleset_required_contexts("o", "r", "main")

        assert contexts == ["Run Python Tests", "Validate PR"]
        command = mock_run.call_args.args[0]
        assert "--paginate" in command
        assert "--slurp" in command
        assert command[-1].endswith("?per_page=100")

    def test_fetch_ruleset_required_contexts_returns_none_on_api_error(self):
        """Returns None when gh api exits non-zero."""
        import subprocess

        from github_core.checks_rollup import fetch_ruleset_required_contexts

        mock_result = subprocess.CompletedProcess(
            args=[],
            returncode=1,
            stdout="",
            stderr="Not Found",
        )
        with patch("github_core.branch_rules.subprocess.run", return_value=mock_result):
            result = fetch_ruleset_required_contexts("o", "r", "main")

        assert result is None

    @pytest.mark.parametrize(
        "error",
        [
            subprocess.TimeoutExpired(cmd=["gh", "api"], timeout=30),
            FileNotFoundError("gh"),
            PermissionError("gh"),
        ],
        ids=["timeout", "gh-missing", "gh-not-executable"],
    )
    def test_fetch_ruleset_required_contexts_returns_none_when_gh_cannot_complete(self, error):
        """A timeout or unlaunchable gh is an unknown result, not an exception."""
        from github_core.checks_rollup import fetch_ruleset_required_contexts

        with patch("github_core.branch_rules.subprocess.run", side_effect=error):
            result = fetch_ruleset_required_contexts("o", "r", "main")

        assert result is None

    def test_fetch_ruleset_required_contexts_does_not_swallow_other_errors(self):
        """Only timeout and launch failures map to None; a bug still surfaces."""
        from github_core.checks_rollup import fetch_ruleset_required_contexts

        with (
            patch("github_core.branch_rules.subprocess.run", side_effect=ValueError("bug")),
            pytest.raises(ValueError),
        ):
            fetch_ruleset_required_contexts("o", "r", "main")

    def test_fetch_ruleset_required_contexts_returns_none_on_bad_json(self):
        """Returns None when gh api returns invalid JSON."""
        import subprocess

        from github_core.checks_rollup import fetch_ruleset_required_contexts

        mock_result = subprocess.CompletedProcess(
            args=[],
            returncode=0,
            stdout="not-json",
            stderr="",
        )
        with patch("github_core.branch_rules.subprocess.run", return_value=mock_result):
            result = fetch_ruleset_required_contexts("o", "r", "main")

        assert result is None

    def test_fetch_ruleset_deduplicates_contexts(self):
        """Duplicate context names in the payload are deduplicated."""
        import json as _json
        import subprocess

        from github_core.checks_rollup import fetch_ruleset_required_contexts

        payload = [
            {
                "type": "required_status_checks",
                "parameters": {
                    "required_status_checks": [
                        {"context": "Run Python Tests"},
                        {"context": "Run Python Tests"},
                    ]
                },
            }
        ]
        mock_result = subprocess.CompletedProcess(
            args=[],
            returncode=0,
            stdout=_json.dumps(payload),
            stderr="",
        )
        with patch("github_core.branch_rules.subprocess.run", return_value=mock_result):
            contexts = fetch_ruleset_required_contexts("o", "r", "main")

        assert contexts == ["Run Python Tests"]


def _rules_result(payload, *, returncode: int = 0) -> subprocess.CompletedProcess:
    return subprocess.CompletedProcess(
        args=[], returncode=returncode, stdout=json.dumps(payload), stderr=""
    )


_PULL_REQUEST_RULE = {"type": "pull_request", "parameters": {"required_approving_review_count": 1}}
_STATUS_RULE = {
    "type": "required_status_checks",
    "parameters": {"required_status_checks": [{"context": "Validate PR"}]},
}


class TestRulesRequirePullRequest:
    """Unit tests for the pure rules_require_pull_request extractor."""

    @staticmethod
    def _check(rules):
        from github_core.branch_rules import rules_require_pull_request

        return rules_require_pull_request(rules)

    def test_pull_request_rule_present_returns_true(self):
        assert self._check([_STATUS_RULE, _PULL_REQUEST_RULE]) is True

    def test_rules_without_pull_request_returns_false(self):
        assert self._check([_STATUS_RULE, {"type": "deletion"}]) is False

    def test_empty_rule_list_returns_false(self):
        assert self._check([]) is False

    def test_non_dict_entries_are_ignored(self):
        assert self._check(["pull_request", 3, None, _PULL_REQUEST_RULE]) is True

    def test_only_non_dict_entries_returns_false(self):
        assert self._check(["pull_request", 3, None]) is False

    def test_zero_approving_review_count_still_returns_true(self):
        """Pins the script's policy (rule presence counts), not a claim about GitHub."""
        rule = {"type": "pull_request", "parameters": {"required_approving_review_count": 0}}
        assert self._check([rule]) is True


class TestFetchBranchRules:
    """Unit tests for fetch_branch_rules and its branch path safety."""

    @staticmethod
    def _call(branch="main", **run_kwargs):
        from github_core.branch_rules import fetch_branch_rules

        with patch("github_core.branch_rules.subprocess.run", **run_kwargs) as mock_run:
            result = fetch_branch_rules("o", "r", branch)
        return result, mock_run

    def test_non_zero_exit_returns_none(self):
        result, _ = self._call(return_value=_rules_result([[_PULL_REQUEST_RULE]], returncode=1))
        assert result is None

    @pytest.mark.parametrize(
        "error",
        [
            subprocess.TimeoutExpired(cmd=["gh", "api"], timeout=30),
            OSError("gh"),
            FileNotFoundError("gh"),
        ],
        ids=["timeout", "oserror", "gh-missing"],
    )
    def test_gh_cannot_complete_returns_none(self, error):
        result, _ = self._call(side_effect=error)
        assert result is None

    def test_invalid_json_returns_none(self):
        bad = subprocess.CompletedProcess(args=[], returncode=0, stdout="not-json", stderr="")
        result, _ = self._call(return_value=bad)
        assert result is None

    @pytest.mark.parametrize("payload", [{"type": "pull_request"}, "pull_request", 7, None])
    def test_non_list_payload_returns_none(self, payload):
        result, _ = self._call(return_value=_rules_result(payload))
        assert result is None

    def test_slurped_pages_are_flattened(self):
        pages = [[_STATUS_RULE], [{"type": "deletion"}], [_PULL_REQUEST_RULE]]
        result, _ = self._call(return_value=_rules_result(pages))
        assert result == [_STATUS_RULE, {"type": "deletion"}, _PULL_REQUEST_RULE]

    def test_flat_list_payload_is_accepted(self):
        result, _ = self._call(return_value=_rules_result([_STATUS_RULE, _PULL_REQUEST_RULE]))
        assert result == [_STATUS_RULE, _PULL_REQUEST_RULE]

    def test_empty_page_flattens_to_empty_list(self):
        result, _ = self._call(return_value=_rules_result([[]]))
        assert result == []

    def test_uses_the_branch_rules_endpoint(self):
        _, mock_run = self._call(return_value=_rules_result([[]]))
        command = mock_run.call_args.args[0]
        assert command == [
            "gh",
            "api",
            "--paginate",
            "--slurp",
            "repos/o/r/rules/branches/main?per_page=100",
        ]

    def test_other_errors_are_not_swallowed(self):
        from github_core.branch_rules import fetch_branch_rules

        with (
            patch("github_core.branch_rules.subprocess.run", side_effect=ValueError("bug")),
            pytest.raises(ValueError),
        ):
            fetch_branch_rules("o", "r", "main")

    def test_slash_in_branch_is_kept(self):
        _, mock_run = self._call("release/1.2", return_value=_rules_result([[]]))
        assert mock_run.call_args.args[0][-1] == "repos/o/r/rules/branches/release/1.2?per_page=100"

    @pytest.mark.parametrize(
        ("branch", "encoded"),
        [("a#b", "a%23b"), ("a?b", "a%3Fb"), ("a b", "a%20b")],
    )
    def test_reserved_characters_are_percent_encoded(self, branch, encoded):
        _, mock_run = self._call(branch, return_value=_rules_result([[]]))
        endpoint = mock_run.call_args.args[0][-1]
        assert endpoint == f"repos/o/r/rules/branches/{encoded}?per_page=100"

    @pytest.mark.parametrize("branch", ["..", "x/../y", "", "x//y", ".", "./x", "x/"])
    def test_unsafe_branch_returns_none_without_running_gh(self, branch):
        result, mock_run = self._call(branch, return_value=_rules_result([[]]))
        assert result is None
        mock_run.assert_not_called()


class TestRequiredContextsFromRules:
    """Unit tests for the pure extractor and the contexts contract it backs."""

    def test_extracts_sorted_unique_contexts(self):
        from github_core.branch_rules import required_contexts_from_rules

        rules = [_STATUS_RULE, "junk", _STATUS_RULE, {"type": "required_status_checks"}]
        assert required_contexts_from_rules(rules) == ["Validate PR"]

    def test_empty_rules_return_empty_list(self):
        from github_core.branch_rules import required_contexts_from_rules

        assert required_contexts_from_rules([]) == []

    def test_required_contexts_unchanged_for_mixed_payload(self):
        """Regression guard: the shared helper keeps the contexts contract."""
        from github_core.checks_rollup import fetch_ruleset_required_contexts

        pages = [
            [
                _PULL_REQUEST_RULE,
                "junk",
                {
                    "type": "required_status_checks",
                    "parameters": {
                        "required_status_checks": [
                            {"context": "b"},
                            {"context": "a"},
                            {"context": ""},
                            {"nocontext": 1},
                            "x",
                        ]
                    },
                },
            ],
            [_STATUS_RULE, {"type": "required_status_checks"}],
        ]
        with patch("github_core.branch_rules.subprocess.run", return_value=_rules_result(pages)):
            contexts = fetch_ruleset_required_contexts("o", "r", "main")
        assert contexts == ["Validate PR", "a", "b"]

    @pytest.mark.parametrize("payload", [{"a": 1}, "x"])
    def test_required_contexts_none_for_non_list_payload(self, payload):
        from github_core.checks_rollup import fetch_ruleset_required_contexts

        with patch("github_core.branch_rules.subprocess.run", return_value=_rules_result(payload)):
            assert fetch_ruleset_required_contexts("o", "r", "main") is None


_RUN_A = "https://github.com/o/r/actions/runs/30827748904/job/91733674289"
_RUN_A2 = "https://github.com/o/r/actions/runs/30827748904/job/91733675289"
_RUN_B = "https://github.com/o/r/actions/runs/30826833314/job/91730700818"
_RUN_B2 = "https://github.com/o/r/actions/runs/30826833314/job/91730702341"


class TestExtractWorkflowRunId:
    """Refs issue #4499: run identity comes from the details URL."""

    def test_actions_url_yields_run_id(self):
        assert extract_workflow_run_id(_RUN_A) == "30827748904"

    def test_non_actions_url_yields_none(self):
        assert extract_workflow_run_id("https://example.com/build/17") is None

    def test_empty_string_yields_none(self):
        assert extract_workflow_run_id("") is None

    def test_none_yields_none(self):
        assert extract_workflow_run_id(None) is None

    def test_non_numeric_run_segment_yields_none(self):
        assert extract_workflow_run_id("https://github.com/o/r/actions/runs/abc") is None


class TestPartitionRowsByRun:
    def test_same_run_rows_group_together(self):
        rows = [{"u": _RUN_A}, {"u": _RUN_A2}]
        groups = partition_rows_by_run(rows, "u")
        assert len(groups) == 1
        assert len(groups[0]) == 2

    def test_distinct_runs_stay_separate(self):
        groups = partition_rows_by_run([{"u": _RUN_A}, {"u": _RUN_B}], "u")
        assert [len(g) for g in groups] == [1, 1]

    def test_distinct_attempts_stay_separate(self):
        rows = [
            {"u": _RUN_A, "run": 30827748904, "attempt": 1},
            {"u": _RUN_A2, "run": 30827748904, "attempt": 2},
        ]
        groups = partition_rows_by_run(rows, "u", "run", "attempt")
        assert [len(group) for group in groups] == [1, 1]

    def test_unknown_provenance_rows_are_singletons(self):
        """Rows with no run id must not be grouped with each other."""
        groups = partition_rows_by_run([{"u": ""}, {"u": ""}], "u")
        assert [len(g) for g in groups] == [1, 1]

    def test_empty_input_yields_no_groups(self):
        assert partition_rows_by_run([], "u") == []


class TestCrossEventAggregation:
    """Refs issue #6408: pull_request and push runs of one SHA are both current."""

    def test_older_push_failure_beats_newer_pull_request_success(self):
        checks = [
            _check(
                "Run Python Tests", failing=True, conclusion="FAILURE", run_id=100, event="push"
            ),
            _check(
                "Run Python Tests",
                passing=True,
                conclusion="SUCCESS",
                run_id=101,
                event="pull_request",
            ),
        ]
        result = dedupe_checks(checks)
        assert len(result) == 1
        assert result[0]["IsFailing"] is True
        assert result[0]["WorkflowRunId"] == 100
        assert result[0]["WorkflowEvent"] == "push"

    def test_older_pull_request_pending_beats_newer_push_success(self):
        checks = [
            _check(
                "Run Python Tests",
                pending=True,
                state="IN_PROGRESS",
                run_id=100,
                event="pull_request",
            ),
            _check(
                "Run Python Tests", passing=True, conclusion="SUCCESS", run_id=101, event="push"
            ),
        ]
        result = dedupe_checks(checks)
        assert result[0]["IsPending"] is True
        assert result[0]["IsPassing"] is False

    def test_failing_beats_pending_across_events(self):
        checks = [
            _check("Run Python Tests", pending=True, state="IN_PROGRESS", run_id=101, event="push"),
            _check(
                "Run Python Tests",
                failing=True,
                conclusion="CANCELLED",
                run_id=100,
                event="pull_request",
            ),
        ]
        result = dedupe_checks(checks)
        assert result[0]["IsFailing"] is True

    def test_rerun_within_one_event_supersedes_stale_failure(self):
        checks = [
            _check(
                "Run Python Tests", failing=True, conclusion="FAILURE", run_id=100, event="push"
            ),
            _check(
                "Run Python Tests", passing=True, conclusion="SUCCESS", run_id=102, event="push"
            ),
            _check(
                "Run Python Tests",
                passing=True,
                conclusion="SUCCESS",
                run_id=101,
                event="pull_request",
            ),
        ]
        result = dedupe_checks(checks)
        assert len(result) == 1
        assert result[0]["IsPassing"] is True
        assert result[0]["IsFailing"] is False

    def test_missing_event_keeps_latest_run_precedence(self):
        checks = [
            _check("Run Python Tests", failing=True, conclusion="FAILURE", run_id=100),
            _check("Run Python Tests", passing=True, conclusion="SUCCESS", run_id=101),
        ]
        result = dedupe_checks(checks)
        assert result[0]["IsPassing"] is True

    def test_normalize_check_carries_workflow_event(self):
        ctx = {
            "__typename": "CheckRun",
            "name": "Run Python Tests",
            "status": "COMPLETED",
            "conclusion": "FAILURE",
            "checkSuite": {"workflowRun": {"databaseId": 7, "runAttempt": 1, "event": "push"}},
        }
        assert normalize_check(ctx)["WorkflowEvent"] == "push"


class TestCurrentRunKeys:
    def test_newest_key_per_event(self):
        keys = current_run_keys(
            [((1, 1), "push"), ((3, 1), "push"), ((2, 1), "pull_request"), ((2, 2), "pull_request")]
        )
        assert keys == {(3, 1), (2, 2)}

    def test_none_event_shares_one_bucket(self):
        assert current_run_keys([((1, 1), None), ((2, 1), None)]) == {(2, 1)}

    def test_empty_input_yields_empty_set(self):
        assert current_run_keys([]) == set()


class TestSameRunSiblingAggregation:
    """Refs issue #4499: two jobs of one run must not mask each other."""

    def test_failing_sibling_beats_skipped_sibling_in_same_run(self):
        checks = [
            _check("Run Python Tests", failing=True, conclusion="FAILURE", details=_RUN_A),
            _check("Run Python Tests", passing=True, conclusion="SKIPPED", details=_RUN_A2),
        ]
        result = dedupe_checks(checks)
        assert len(result) == 1
        assert result[0]["IsFailing"] is True
        assert result[0]["Conclusion"] == "FAILURE"

    def test_pr_4463_shape_two_runs_each_failure_plus_skipped(self):
        """The exact live shape that reported FailedCount=0 on a red PR."""
        checks = [
            _check("Run Python Tests", failing=True, conclusion="FAILURE", details=_RUN_A),
            _check("Run Python Tests", failing=True, conclusion="FAILURE", details=_RUN_B),
            _check("Run Python Tests", passing=True, conclusion="SKIPPED", details=_RUN_A2),
            _check("Run Python Tests", passing=True, conclusion="SKIPPED", details=_RUN_B2),
        ]
        result = dedupe_checks(checks)
        assert len(result) == 1
        assert result[0]["IsFailing"] is True
        assert sum(1 for c in result if c["IsFailing"]) == 1

    def test_later_rerun_success_still_supersedes_stale_failure_across_runs(self):
        """Issue #2208 must not regress: a newer run's SUCCESS still wins."""
        checks = [
            _check("Validate PR", failing=True, conclusion="FAILURE", details=_RUN_B),
            _check("Validate PR", passing=True, conclusion="SUCCESS", details=_RUN_A),
        ]
        result = dedupe_checks(checks)
        assert len(result) == 1
        assert result[0]["IsPassing"] is True

    def test_later_run_failure_beats_older_success_across_runs(self):
        checks = [
            _check("Validate PR", passing=True, conclusion="SUCCESS", details=_RUN_B),
            _check("Validate PR", failing=True, conclusion="FAILURE", details=_RUN_A),
        ]
        result = dedupe_checks(checks)
        assert len(result) == 1
        assert result[0]["IsFailing"] is True
        assert result[0]["Conclusion"] == "FAILURE"

    def test_newer_non_required_run_cannot_hide_required_failure(self):
        checks = [
            _check(
                "Validate PR",
                failing=True,
                required=True,
                conclusion="FAILURE",
                details=_RUN_B,
            ),
            _check(
                "Validate PR",
                passing=True,
                required=False,
                conclusion="SUCCESS",
                details=_RUN_A,
            ),
        ]
        result = dedupe_checks(checks)
        assert result[0]["IsRequired"] is True
        assert result[0]["IsFailing"] is True
        assert result[0]["Conclusion"] == "FAILURE"

    def test_later_attempt_success_beats_earlier_attempt_failure(self):
        checks = [
            _check(
                "Validate PR",
                failing=True,
                conclusion="FAILURE",
                details=_RUN_A,
                run_id=30827748904,
                run_attempt=1,
            ),
            _check(
                "Validate PR",
                passing=True,
                conclusion="SUCCESS",
                details=_RUN_A2,
                run_id=30827748904,
                run_attempt=2,
            ),
        ]
        result = dedupe_checks(checks)
        assert result[0]["IsPassing"] is True
        assert result[0]["Conclusion"] == "SUCCESS"

    def test_status_context_does_not_disable_check_run_recency(self):
        checks = [
            {
                "Name": "Validate PR",
                "Type": "StatusContext",
                "State": "SUCCESS",
                "Conclusion": "SUCCESS",
                "DetailsUrl": "",
                "IsRequired": True,
                "IsPending": False,
                "IsPassing": True,
                "IsFailing": False,
            },
            _check("Validate PR", passing=True, conclusion="SUCCESS", details=_RUN_B),
            _check("Validate PR", failing=True, conclusion="FAILURE", details=_RUN_A),
        ]
        result = dedupe_checks(checks)
        assert len(result) == 1
        assert result[0]["Type"] == "CheckRun"
        assert result[0]["IsFailing"] is True
        assert result[0]["Conclusion"] == "FAILURE"

    def test_all_passing_siblings_in_one_run_stay_passing(self):
        checks = [
            _check("Run Python Tests", passing=True, conclusion="SUCCESS", details=_RUN_A),
            _check("Run Python Tests", passing=True, conclusion="SKIPPED", details=_RUN_A2),
        ]
        result = dedupe_checks(checks)
        assert result[0]["IsPassing"] is True

    def test_rows_without_run_id_keep_cross_run_precedence(self):
        """Unknown provenance must behave exactly as before the fix."""
        checks = [
            _check("legacy", failing=True, conclusion="FAILURE"),
            _check("legacy", passing=True, conclusion="SUCCESS"),
        ]
        result = dedupe_checks(checks)
        assert result[0]["IsPassing"] is True

    def test_required_flag_still_ors_across_same_run_siblings(self):
        checks = [
            _check(
                "Run Python Tests",
                failing=True,
                required=False,
                conclusion="FAILURE",
                details=_RUN_A,
            ),
            _check(
                "Run Python Tests",
                passing=True,
                required=True,
                conclusion="SKIPPED",
                details=_RUN_A2,
            ),
        ]
        result = dedupe_checks(checks)
        assert result[0]["IsRequired"] is True
        assert result[0]["IsFailing"] is True

    def test_pending_sibling_does_not_mask_same_run_failure(self):
        checks = [
            _check("Run Python Tests", failing=True, conclusion="FAILURE", details=_RUN_A),
            _check("Run Python Tests", pending=True, state="IN_PROGRESS", details=_RUN_A2),
        ]
        result = dedupe_checks(checks)
        assert result[0]["IsFailing"] is True
        assert result[0]["IsPending"] is True


# ---------------------------------------------------------------------------
# Tests: RequiredState vs AllState (issue #6396)
# ---------------------------------------------------------------------------


def _state_data(checks, *, all_state="FAILURE", **extra):
    data = {"Number": 42, "HasChecks": True, "AllState": all_state, "Checks": checks}
    data.update(extra)
    return data


class TestRequiredState:
    def test_non_required_failure_keeps_required_state_success(self):
        checks = [
            _check("build", passing=True, required=True, conclusion="SUCCESS"),
            _check("lint", failing=True, required=False, conclusion="FAILURE"),
        ]

        output = build_output(_state_data(checks), "o", "r", ruleset_contexts=["build"])

        assert output["AllState"] == "FAILURE"
        assert output["RequiredState"] == "SUCCESS"
        assert output["FailedRequiredChecks"] == []
        assert output["OverallState"] == output["AllState"]

    def test_unstable_status_with_green_required_checks_stays_usable(self):
        checks = [
            _check("build", passing=True, required=True, conclusion="SUCCESS"),
            _check("lint", failing=True, required=False, conclusion="FAILURE"),
        ]
        data = _state_data(checks, MergeState="MERGEABLE", MergeStateStatus="UNSTABLE")

        output = build_output(data, "o", "r", ruleset_contexts=["build"])

        assert output["RequiredState"] == "SUCCESS"
        assert output["MergeRefUsable"] is True
        assert output["MergeStateWarning"] == ""

    def test_required_failure_sets_required_state_failure(self):
        checks = [
            _check("build", failing=True, required=True, conclusion="FAILURE"),
            _check("lint", passing=True, required=False, conclusion="SUCCESS"),
        ]

        output = build_output(_state_data(checks), "o", "r")

        assert output["RequiredState"] == "FAILURE"
        assert output["FailedRequiredChecks"] == ["build"]

    def test_required_pending_sets_required_state_pending(self):
        checks = [
            _check("build", pending=True, required=True, state="IN_PROGRESS"),
            _check("lint", failing=True, required=False, conclusion="FAILURE"),
        ]

        output = build_output(_state_data(checks, all_state="PENDING"), "o", "r")

        assert output["RequiredState"] == "PENDING"

    def test_required_failure_wins_over_required_pending(self):
        checks = [
            _check("build", failing=True, required=True, conclusion="FAILURE"),
            _check("test", pending=True, required=True, state="IN_PROGRESS"),
        ]

        output = build_output(_state_data(checks), "o", "r")

        assert output["RequiredState"] == "FAILURE"

    def test_missing_required_context_sets_required_state_failure(self):
        checks = [_check("build", passing=True, required=True, conclusion="SUCCESS")]

        output = build_output(
            _state_data(checks, all_state="SUCCESS"),
            "o",
            "r",
            ruleset_contexts=["build", "never-ran"],
        )

        assert output["RequiredState"] == "FAILURE"

    def test_no_checks_sets_required_state_unknown(self):
        data = {"Number": 42, "HasChecks": False, "AllState": "UNKNOWN", "Checks": []}

        output = build_output(data, "o", "r")

        assert output["RequiredState"] == "UNKNOWN"

    def test_incomplete_page_set_sets_required_state_unknown(self):
        checks = [_check("build", passing=True, required=True, conclusion="SUCCESS")]

        output = build_output(_state_data(checks, ChecksIncomplete=True), "o", "r")

        assert output["RequiredState"] == "UNKNOWN"

    def test_only_non_required_checks_sets_required_state_success(self):
        checks = [_check("lint", failing=True, required=False, conclusion="FAILURE")]

        output = build_output(_state_data(checks), "o", "r", ruleset_contexts=[])

        assert output["RequiredState"] == "SUCCESS"

    def test_unread_ruleset_sets_required_state_unknown(self):
        """Issue #6506: a skipped ruleset fetch (None) is not an empty list."""
        checks = [_check("build", passing=True, required=True, conclusion="SUCCESS")]

        output = build_output(_state_data(checks, all_state="SUCCESS"), "o", "r")

        assert output["RequiredState"] == "UNKNOWN"
        assert output["MissingRequiredChecks"] is None

    def test_empty_ruleset_list_is_a_proven_success(self):
        checks = [_check("build", passing=True, required=True, conclusion="SUCCESS")]

        output = build_output(
            _state_data(checks, all_state="SUCCESS"), "o", "r", ruleset_contexts=[]
        )

        assert output["RequiredState"] == "SUCCESS"

    def test_unread_ruleset_does_not_hide_a_required_failure(self):
        checks = [_check("build", failing=True, required=True, conclusion="FAILURE")]

        output = build_output(_state_data(checks), "o", "r")

        assert output["RequiredState"] == "FAILURE"

    def test_unread_ruleset_does_not_hide_a_pending_required_check(self):
        checks = [_check("build", pending=True, required=True, state="IN_PROGRESS")]

        output = build_output(_state_data(checks, all_state="PENDING"), "o", "r")

        assert output["RequiredState"] == "PENDING"

    @pytest.mark.parametrize(
        ("merge_state", "merge_state_status"),
        [("CONFLICTING", "DIRTY"), ("MERGEABLE", "DIRTY"), ("CONFLICTING", "CLEAN")],
    )
    def test_unusable_merge_ref_sets_required_state_unknown(self, merge_state, merge_state_status):
        """Issue #6506: green required checks on a dead merge ref are not proof."""
        checks = [_check("build", passing=True, required=True, conclusion="SUCCESS")]
        data = _state_data(
            checks,
            all_state="SUCCESS",
            MergeState=merge_state,
            MergeStateStatus=merge_state_status,
        )

        output = build_output(data, "o", "r", ruleset_contexts=["build"])

        assert output["MergeRefUsable"] is False
        assert output["RequiredState"] == "UNKNOWN"

    def test_unusable_merge_ref_does_not_hide_a_required_failure(self):
        checks = [_check("build", failing=True, required=True, conclusion="FAILURE")]
        data = _state_data(checks, MergeState="CONFLICTING", MergeStateStatus="DIRTY")

        output = build_output(data, "o", "r", ruleset_contexts=["build"])

        assert output["RequiredState"] == "FAILURE"

    def test_derive_required_state_defaults_keep_the_merge_ref_usable(self):
        state = _mod.derive_required_state(
            has_checks=True,
            checks_incomplete=False,
            failed_required=[],
            pending_required=[],
            missing_required=[],
        )

        assert state == "SUCCESS"

    def test_all_state_defaults_to_unknown_when_absent(self):
        output = build_output({"Number": 42, "HasChecks": True, "Checks": []}, "o", "r")

        assert output["AllState"] == "UNKNOWN"


# Tests: queued vs absent required checks (issue #6389)
# ---------------------------------------------------------------------------


def _committed_at(age_seconds: int) -> str:
    """ISO 8601 committedDate for a head commit made age_seconds ago."""
    when = datetime.now(timezone.utc) - timedelta(seconds=age_seconds)
    return when.strftime("%Y-%m-%dT%H:%M:%SZ")


def _aged_rollup(nodes, age_seconds, *, state="SUCCESS"):
    """A rollup response whose head commit is age_seconds old."""
    response = _rollup_response(nodes, state=state)
    commit = response["repository"]["pullRequest"]["commits"]["nodes"][0]["commit"]
    commit["committedDate"] = _committed_at(age_seconds)
    return response


_RUN_TESTS_OK = _check_run_node("Run Python Tests", "COMPLETED", "SUCCESS")
_VALIDATE_OK = _check_run_node("Validate PR", "COMPLETED", "SUCCESS")
_RULESET = ["Run Python Tests", "Validate PR"]
_FRESH = 120
_STALE = 7200


class TestHeadCommitAge:
    def test_unknown_when_missing_or_malformed(self):
        from github_core.checks_rollup import head_commit_age_seconds

        assert head_commit_age_seconds(None) is None
        assert head_commit_age_seconds("") is None
        assert head_commit_age_seconds("not-a-date") is None
        assert head_commit_age_seconds(12345) is None

    def test_unknown_when_naive_timestamp(self):
        from github_core.checks_rollup import head_commit_age_seconds

        assert head_commit_age_seconds("2026-10-12T10:00:00") is None

    def test_age_from_zulu_timestamp(self):
        from github_core.checks_rollup import head_commit_age_seconds

        now = datetime(2026, 10, 12, 10, 10, 0, tzinfo=timezone.utc)
        assert head_commit_age_seconds("2026-10-12T10:00:00Z", now) == 600.0

    def test_future_date_clamps_to_zero(self):
        from github_core.checks_rollup import head_commit_age_seconds

        now = datetime(2026, 10, 12, 10, 0, 0, tzinfo=timezone.utc)
        assert head_commit_age_seconds("2026-10-12T10:05:00Z", now) == 0.0

    def test_default_grace_is_45_minutes(self):
        from github_core.checks_rollup import MISSING_GRACE_SECONDS

        assert MISSING_GRACE_SECONDS == 2700


class TestMissingChecksQueued:
    NOW = datetime(2026, 10, 12, 10, 0, 0, tzinfo=timezone.utc)

    def test_inside_grace_is_queued(self):
        from github_core.checks_rollup import missing_checks_queued

        assert missing_checks_queued("2026-10-12T09:50:00Z", 2700, self.NOW) is True

    def test_past_grace_is_absent(self):
        from github_core.checks_rollup import missing_checks_queued

        assert missing_checks_queued("2026-10-12T09:00:00Z", 2700, self.NOW) is False

    def test_exact_boundary_is_absent(self):
        from github_core.checks_rollup import missing_checks_queued

        assert missing_checks_queued("2026-10-12T09:15:00Z", 2700, self.NOW) is False

    def test_unknown_age_fails_closed(self):
        from github_core.checks_rollup import missing_checks_queued

        assert missing_checks_queued(None, 2700, self.NOW) is False

    def test_zero_grace_disables_queued(self):
        from github_core.checks_rollup import missing_checks_queued

        assert missing_checks_queued("2026-10-12T09:59:59Z", 0, self.NOW) is False


class TestForgedFutureCommitDate:
    NOW = datetime(2026, 10, 12, 10, 0, 0, tzinfo=timezone.utc)

    def test_far_future_commit_date_closes_the_window(self):
        from github_core.checks_rollup import missing_checks_queued

        assert missing_checks_queued("2099-01-01T00:00:00Z", 2700, self.NOW) is False

    def test_small_clock_skew_still_counts_as_fresh(self):
        from github_core.checks_rollup import missing_checks_queued

        assert missing_checks_queued("2026-10-12T10:01:00Z", 2700, self.NOW) is True

    def test_skew_boundary_is_inclusive(self):
        from github_core.checks_rollup import missing_checks_queued

        assert missing_checks_queued("2026-10-12T10:05:00Z", 2700, self.NOW) is True
        assert missing_checks_queued("2026-10-12T10:05:01Z", 2700, self.NOW) is False

    def test_old_push_caps_a_fresh_looking_commit_date(self):
        from github_core.checks_rollup import missing_checks_queued

        assert (
            missing_checks_queued(
                "2026-10-12T09:59:00Z", 2700, self.NOW, pushed_at="2026-10-12T08:00:00Z"
            )
            is False
        )

    def test_fresh_push_and_commit_stay_queued(self):
        from github_core.checks_rollup import missing_checks_queued

        assert (
            missing_checks_queued(
                "2026-10-12T09:50:00Z", 2700, self.NOW, pushed_at="2026-10-12T09:55:00Z"
            )
            is True
        )

    def test_unparseable_push_time_fails_closed(self):
        from github_core.checks_rollup import missing_checks_queued

        assert (
            missing_checks_queued("2026-10-12T09:50:00Z", 2700, self.NOW, pushed_at="garbage")
            is False
        )

    def test_forged_future_date_ends_in_absent_required_state(self):
        data = {
            "Number": 1,
            "BaseBranch": "main",
            "HasChecks": True,
            "AllState": "SUCCESS",
            "HeadCommittedAt": "2099-01-01T00:00:00Z",
            "Checks": [
                _check("Run Python Tests", passing=True, state="COMPLETED", conclusion="SUCCESS")
            ],
        }
        out = build_output(data, "o", "r", False, _RULESET)
        assert out["MissingRequiredChecks"] == ["Validate PR"]
        assert out["MissingRequiredQueued"] is False


class TestQueuedMissingBuildOutput:
    def _data(self, committed_at, pushed_at=None):
        return {
            "Number": 1,
            "BaseBranch": "main",
            "HasChecks": True,
            "AllState": "SUCCESS",
            "HeadCommittedAt": committed_at,
            "HeadPushedAt": pushed_at,
            "Checks": [
                _check(
                    "Run Python Tests",
                    passing=True,
                    state="COMPLETED",
                    conclusion="SUCCESS",
                )
            ],
        }

    def test_fresh_head_marks_missing_queued(self):
        out = build_output(self._data(_committed_at(_FRESH)), "o", "r", False, _RULESET)
        assert out["MissingRequiredChecks"] == ["Validate PR"]
        assert out["MissingRequiredQueued"] is True
        assert out["AllPassing"] is False

    def test_old_push_overrides_fresh_forged_commit_date(self):
        data = self._data(_committed_at(60), _committed_at(_STALE))
        out = build_output(data, "o", "r", False, _RULESET)
        assert out["MissingRequiredChecks"] == ["Validate PR"]
        assert out["MissingRequiredQueued"] is False
        assert out["HeadPushedAt"] == data["HeadPushedAt"]

    def test_fresh_push_and_fresh_commit_stay_queued(self):
        data = self._data(_committed_at(60), _committed_at(60))
        out = build_output(data, "o", "r", False, _RULESET)
        assert out["MissingRequiredQueued"] is True

    def test_no_push_time_falls_back_to_commit_date_bound(self):
        # REST fallback and suite-less commits carry no push time. The window
        # then rests on committedDate and its future-skew bound alone.
        out = build_output(self._data(_committed_at(60), None), "o", "r", False, _RULESET)
        assert out["MissingRequiredQueued"] is True
        assert out["HeadPushedAt"] is None

    def test_stale_head_marks_missing_absent(self):
        out = build_output(self._data(_committed_at(_STALE)), "o", "r", False, _RULESET)
        assert out["MissingRequiredQueued"] is False

    def test_fresh_head_queued_required_state_is_pending(self):
        out = build_output(self._data(_committed_at(_FRESH)), "o", "r", False, _RULESET)
        assert out["RequiredState"] == "PENDING"

    def test_stale_head_absent_required_state_is_failure(self):
        out = build_output(self._data(_committed_at(_STALE)), "o", "r", False, _RULESET)
        assert out["RequiredState"] == "FAILURE"

    def test_failed_required_beats_queued_missing(self):
        data = self._data(_committed_at(_FRESH))
        data["Checks"].append(_check("build", failing=True, required=True, conclusion="FAILURE"))
        out = build_output(data, "o", "r", False, _RULESET)
        assert out["RequiredState"] == "FAILURE"

    def test_no_missing_is_not_queued(self):
        out = build_output(self._data(_committed_at(_FRESH)), "o", "r", False, ["Run Python Tests"])
        assert out["MissingRequiredChecks"] == []
        assert out["MissingRequiredQueued"] is False

    def test_unknown_ruleset_is_not_queued(self):
        out = build_output(self._data(_committed_at(_FRESH)), "o", "r", False, None)
        assert out["MissingRequiredChecks"] is None
        assert out["MissingRequiredQueued"] is False

    def test_zero_grace_is_absent_even_when_fresh(self):
        out = build_output(
            self._data(_committed_at(_FRESH)),
            "o",
            "r",
            False,
            _RULESET,
            missing_grace_seconds=0,
        )
        assert out["MissingRequiredQueued"] is False

    def test_missing_head_date_is_absent(self):
        out = build_output(self._data(None), "o", "r", False, _RULESET)
        assert out["MissingRequiredQueued"] is False
        assert out["HeadCommittedAt"] is None


class TestFetchChecksHeadDate:
    def test_head_committed_date_is_returned(self):
        response = _aged_rollup([_RUN_TESTS_OK], _FRESH)
        committed = response["repository"]["pullRequest"]["commits"]["nodes"][0]["commit"][
            "committedDate"
        ]
        with patch("get_pr_checks.gh_graphql", return_value=response):
            data = _mod.fetch_checks("o", "r", 1)
        assert data["HeadCommittedAt"] == committed

    def test_head_committed_date_survives_empty_rollup(self):
        response = {
            "repository": {
                "pullRequest": {
                    "number": 1,
                    "baseRefName": "main",
                    "mergeable": "MERGEABLE",
                    "mergeStateStatus": "CLEAN",
                    "commits": {
                        "nodes": [
                            {
                                "commit": {
                                    "committedDate": "2026-10-12T10:00:00Z",
                                    "statusCheckRollup": None,
                                }
                            }
                        ]
                    },
                }
            }
        }
        with patch("get_pr_checks.gh_graphql", return_value=response):
            data = _mod.fetch_checks("o", "r", 1)
        assert data["HasChecks"] is False
        assert data["HeadCommittedAt"] == "2026-10-12T10:00:00Z"

    def test_absent_date_is_none(self):
        response = _rollup_response([_RUN_TESTS_OK], state="SUCCESS")
        with patch("get_pr_checks.gh_graphql", return_value=response):
            data = _mod.fetch_checks("o", "r", 1)
        assert data["HeadCommittedAt"] is None

    def test_query_requests_committed_date(self):
        assert "committedDate" in _mod._CHECKS_QUERY


class TestQueuedMissingMain:
    def _run(self, responses, argv, capsys, *, monotonic=None):
        patches = [
            patch("get_pr_checks.assert_gh_authenticated"),
            patch(
                "get_pr_checks.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch("get_pr_checks.gh_graphql", side_effect=responses),
            patch("get_pr_checks.fetch_ruleset_required_contexts", return_value=_RULESET),
        ]
        sleep = patch("get_pr_checks.time.sleep")
        with patches[0], patches[1], patches[2], patches[3], sleep as sleep_mock:
            if monotonic is not None:
                with patch("get_pr_checks.time.monotonic", side_effect=monotonic):
                    rc = main(argv)
            else:
                rc = main(argv)
        captured = capsys.readouterr()
        return rc, captured.out, captured.err, sleep_mock

    def test_snapshot_fresh_head_says_queued_without_reopen_hint(self, capsys):
        rollup = _aged_rollup([_RUN_TESTS_OK], _FRESH)
        rc, out, _, _ = self._run(
            [rollup], ["--pull-request", "1", "--output-format", "human"], capsys
        )
        assert rc == 1
        assert "not yet reported" in out
        assert "Validate PR" in out
        assert "Recovery: close and reopen" not in out

    def test_snapshot_stale_head_keeps_never_reported_hint(self, capsys):
        rollup = _aged_rollup([_RUN_TESTS_OK], _STALE)
        rc, out, err, _ = self._run(
            [rollup], ["--pull-request", "1", "--output-format", "human"], capsys
        )
        assert rc == 1
        assert "never reported" in out + err
        assert "Recovery: close and reopen" in out + err

    def test_wait_keeps_polling_until_queued_check_reports(self, capsys):
        queued = _aged_rollup([_RUN_TESTS_OK], _FRESH)
        done = _aged_rollup([_RUN_TESTS_OK, _VALIDATE_OK], _FRESH)
        rc, out, _, sleep_mock = self._run(
            [queued, queued, done],
            ["--pull-request", "1", "--wait", "--output-format", "json"],
            capsys,
        )
        data = json.loads(out)["Data"]
        assert rc == 0
        assert sleep_mock.call_count == 2
        assert data["MissingRequiredChecks"] == []
        assert data["AllPassing"] is True

    def test_required_only_wait_holds_for_queued_check_after_optional_reports(self, capsys):
        """An optional check reporting first must not end --wait --required-only.

        The filtered required set is empty while the required checks are still
        queued; the queued hold, not the empty-rollup guard, keeps polling.
        """
        optional = _check_run_node("smoke", "COMPLETED", "SUCCESS", required=False)
        queued = _aged_rollup([optional], _FRESH)
        done = _aged_rollup([optional, _RUN_TESTS_OK, _VALIDATE_OK], _FRESH)
        rc, out, _, sleep_mock = self._run(
            [queued, queued, done],
            ["--pull-request", "1", "--wait", "--required-only", "--output-format", "json"],
            capsys,
        )
        data = json.loads(out)["Data"]
        assert rc == 0
        assert sleep_mock.call_count == 2
        assert data["MissingRequiredChecks"] == []
        assert data["RequiredState"] == "SUCCESS"
        assert data["AllPassing"] is True
        assert {c["Name"] for c in data["Checks"]} == {"Run Python Tests", "Validate PR"}

    def test_wait_times_out_as_queued_not_never_reported(self, capsys):
        queued = _aged_rollup([_RUN_TESTS_OK], _FRESH)
        rc, out, err, sleep_mock = self._run(
            [queued, queued],
            [
                "--pull-request",
                "1",
                "--wait",
                "--timeout-seconds",
                "10",
                "--output-format",
                "human",
            ],
            capsys,
            monotonic=[0.0, 999.0],
        )
        assert rc == 7
        sleep_mock.assert_not_called()
        assert "queued" in out + err
        assert "never reported" not in out + err
        assert "Recovery: close and reopen" not in out + err

    def test_wait_stale_head_fails_at_once(self, capsys):
        stale = _aged_rollup([_RUN_TESTS_OK], _STALE)
        rc, out, err, sleep_mock = self._run(
            [stale],
            ["--pull-request", "1", "--wait", "--output-format", "human"],
            capsys,
        )
        assert rc == 1
        sleep_mock.assert_not_called()
        assert "never reported" in out + err

    def test_wait_zero_grace_restores_immediate_failure(self, capsys):
        fresh = _aged_rollup([_RUN_TESTS_OK], _FRESH)
        rc, _, _, sleep_mock = self._run(
            [fresh],
            [
                "--pull-request",
                "1",
                "--wait",
                "--missing-grace-seconds",
                "0",
                "--output-format",
                "json",
            ],
            capsys,
        )
        assert rc == 1
        sleep_mock.assert_not_called()

    def test_wait_does_not_hold_for_queued_when_a_check_failed(self, capsys):
        failed = _check_run_node("Validate PR", "COMPLETED", "FAILURE")
        rollup = _aged_rollup([_RUN_TESTS_OK, failed], _FRESH, state="FAILURE")
        ruleset = [*_RULESET, "Lint"]
        with (
            patch("get_pr_checks.assert_gh_authenticated"),
            patch(
                "get_pr_checks.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch("get_pr_checks.gh_graphql", return_value=rollup),
            patch("get_pr_checks.fetch_ruleset_required_contexts", return_value=ruleset),
            patch("get_pr_checks.time.sleep") as sleep_mock,
        ):
            rc = main(["--pull-request", "1", "--wait", "--output-format", "json"])
        capsys.readouterr()
        assert rc == 1
        sleep_mock.assert_not_called()

    def test_json_reports_queued_flag_and_head_date(self, capsys):
        rollup = _aged_rollup([_RUN_TESTS_OK], _FRESH)
        rc, out, _, _ = self._run(
            [rollup], ["--pull-request", "1", "--output-format", "json"], capsys
        )
        data = json.loads(out)["Data"]
        assert rc == 1
        assert data["MissingRequiredQueued"] is True
        assert (
            data["HeadCommittedAt"]
            == rollup["repository"]["pullRequest"]["commits"]["nodes"][0]["commit"]["committedDate"]
        )


class TestWaitTimeoutCap:
    def test_parser_default_grace(self):
        args = build_parser().parse_args(["--pull-request", "1"])
        assert args.missing_grace_seconds == 2700

    def test_parser_custom_grace(self):
        args = build_parser().parse_args(["--pull-request", "1", "--missing-grace-seconds", "60"])
        assert args.missing_grace_seconds == 60

    def test_help_documents_tool_cap(self):
        text = build_parser().format_help()
        assert "570" in text

    def _run(self, argv, capsys):
        rollup = _aged_rollup([_RUN_TESTS_OK], _STALE)
        with (
            patch("get_pr_checks.assert_gh_authenticated"),
            patch(
                "get_pr_checks.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch("get_pr_checks.gh_graphql", return_value=rollup),
            patch(
                "get_pr_checks.fetch_ruleset_required_contexts", return_value=["Run Python Tests"]
            ),
            patch("get_pr_checks.time.sleep"),
        ):
            rc = main(argv)
        return rc, capsys.readouterr().err

    def test_wait_over_cap_warns_on_stderr(self, capsys):
        rc, err = self._run(
            [
                "--pull-request",
                "1",
                "--wait",
                "--timeout-seconds",
                "600",
                "--output-format",
                "json",
            ],
            capsys,
        )
        assert rc == 0
        assert "570" in err

    def test_wait_at_cap_does_not_warn(self, capsys):
        _, err = self._run(
            [
                "--pull-request",
                "1",
                "--wait",
                "--timeout-seconds",
                "570",
                "--output-format",
                "json",
            ],
            capsys,
        )
        assert "570" not in err

    def test_snapshot_over_cap_does_not_warn(self, capsys):
        _, err = self._run(
            ["--pull-request", "1", "--timeout-seconds", "900", "--output-format", "json"],
            capsys,
        )
        assert "570" not in err


# ---------------------------------------------------------------------------
# Tests: json failure envelopes keep the success Data schema (issue #6394)
# ---------------------------------------------------------------------------


def _success_data_keys(capsys) -> list[str]:
    """Run a passing PR through main and return the Data keys it emits."""
    rollup = _rollup_response([_check_run_node("build", "COMPLETED", "SUCCESS")])
    with (
        patch("get_pr_checks.assert_gh_authenticated"),
        patch("get_pr_checks.resolve_repo_params", return_value=RepoInfo(owner="o", repo="r")),
        patch("get_pr_checks.gh_graphql", return_value=rollup),
    ):
        rc = main(["--pull-request", "7", "--output-format", "json"])
    assert rc == 0
    return list(json.loads(capsys.readouterr().out)["Data"])


def _fail_with(stderr_text: str, code: object):
    """Build a side effect that writes to stderr then exits, like error_and_exit."""

    def _raise(*_args, **_kwargs):
        if stderr_text:
            print(stderr_text, file=sys.stderr)
        raise SystemExit(code)

    return _raise


class TestFailureEnvelopeSchema:
    def test_failure_data_keys_match_success_data_keys(self, capsys):
        assert list(_mod.failure_data(7)) == _success_data_keys(capsys)

    def test_failure_data_fails_closed(self):
        data = _mod.failure_data(7, "o", "r", "main")
        assert data["Success"] is False
        assert data["AllPassing"] is False
        assert (data["Number"], data["Owner"], data["Repo"], data["BaseBranch"]) == (
            7,
            "o",
            "r",
            "main",
        )
        unknown = {k for k, v in data.items() if v is None}
        assert {
            "Checks",
            "AllState",
            "RequiredState",
            "FailedCount",
            "MissingRequiredChecks",
        } <= unknown

    def test_not_found_envelope_has_every_success_key(self, capsys):
        expected = _success_data_keys(capsys)
        with (
            patch("get_pr_checks.assert_gh_authenticated"),
            patch("get_pr_checks.resolve_repo_params", return_value=RepoInfo(owner="o", repo="r")),
            patch(
                "get_pr_checks.gh_graphql",
                side_effect=RuntimeError(
                    "Could not resolve to a PullRequest with the number of 999."
                ),
            ),
        ):
            rc = main(["--pull-request", "999", "--output-format", "json"])
        captured = capsys.readouterr()
        envelope = json.loads(captured.out)
        assert rc == 3
        assert captured.err == ""
        assert envelope["Error"]["Type"] == "NotFound"
        assert envelope["Error"]["Code"] == 3
        assert list(envelope["Data"]) == expected
        assert envelope["Data"]["Number"] == 999
        assert envelope["Data"]["Owner"] == "o"
        assert envelope["Data"]["Repo"] == "r"
        assert envelope["Data"]["Checks"] is None

    def test_api_error_envelope_has_every_success_key(self, capsys):
        expected = _success_data_keys(capsys)
        with (
            patch("get_pr_checks.assert_gh_authenticated"),
            patch("get_pr_checks.resolve_repo_params", return_value=RepoInfo(owner="o", repo="r")),
            patch("get_pr_checks.gh_graphql", side_effect=RuntimeError("HTTP 502")),
        ):
            rc = main(["--pull-request", "5", "--output-format", "json"])
        envelope = json.loads(capsys.readouterr().out)
        assert rc == 3
        assert envelope["Error"]["Type"] == "ApiError"
        assert list(envelope["Data"]) == expected
        assert envelope["Data"]["AllPassing"] is False

    def test_ruleset_failure_envelope_has_every_success_key(self, capsys):
        expected = _success_data_keys(capsys)
        rollup = _rollup_response([_check_run_node("build", "COMPLETED", "SUCCESS")])
        with (
            patch("get_pr_checks.assert_gh_authenticated"),
            patch("get_pr_checks.resolve_repo_params", return_value=RepoInfo(owner="o", repo="r")),
            patch("get_pr_checks.gh_graphql", return_value=rollup),
            patch("get_pr_checks.fetch_ruleset_required_contexts", return_value=None),
        ):
            rc = main(["--pull-request", "5", "--output-format", "json"])
        envelope = json.loads(capsys.readouterr().out)
        assert rc == 3
        assert list(envelope["Data"]) == expected
        assert envelope["Data"]["BaseBranch"] == "main"
        assert envelope["Data"]["Owner"] == "o"

    def test_wait_loop_fetch_error_envelope_has_every_success_key(self, capsys):
        expected = _success_data_keys(capsys)
        pending = _rollup_response([_check_run_node("build", "IN_PROGRESS", "")])
        with (
            patch("get_pr_checks.assert_gh_authenticated"),
            patch("get_pr_checks.resolve_repo_params", return_value=RepoInfo(owner="o", repo="r")),
            patch(
                "get_pr_checks.gh_graphql",
                side_effect=[
                    pending,
                    RuntimeError("Could not resolve to a PullRequest with the number of 5."),
                ],
            ),
            patch("get_pr_checks.time.sleep"),
        ):
            rc = main(["--pull-request", "5", "--wait", "--output-format", "json"])
        envelope = json.loads(capsys.readouterr().out)
        assert rc == 3
        assert envelope["Error"]["Type"] == "NotFound"
        assert list(envelope["Data"]) == expected


class TestPreflightFailureEnvelope:
    def test_auth_failure_emits_one_envelope_and_keeps_stderr(self, capsys):
        expected = _success_data_keys(capsys)
        with (
            patch(
                "get_pr_checks.assert_gh_authenticated",
                side_effect=_fail_with("gh is not authenticated", 4),
            ),
            pytest.raises(SystemExit) as exc,
        ):
            main(["--pull-request", "9", "--output-format", "json"])
        captured = capsys.readouterr()
        envelope = json.loads(captured.out)
        assert exc.value.code == 4
        assert captured.err == "gh is not authenticated\n"
        assert envelope["Success"] is False
        assert envelope["Error"] == {
            "Message": "gh is not authenticated",
            "Code": 4,
            "Type": "AuthError",
        }
        assert list(envelope["Data"]) == expected
        assert envelope["Data"]["Number"] == 9

    def test_repo_resolution_failure_emits_invalid_params_error(self, capsys):
        with (
            patch("get_pr_checks.assert_gh_authenticated"),
            patch(
                "get_pr_checks.resolve_repo_params",
                side_effect=_fail_with("Invalid GitHub owner name: x y", 2),
            ),
            pytest.raises(SystemExit) as exc,
        ):
            main(["--pull-request", "9", "--owner", "x y", "--output-format", "json"])
        captured = capsys.readouterr()
        envelope = json.loads(captured.out)
        assert exc.value.code == 2
        assert envelope["Error"]["Type"] == "InvalidParams"
        assert envelope["Error"]["Code"] == 2
        assert envelope["Data"]["Owner"] == "x y"
        assert "Invalid GitHub owner name" in captured.err

    def test_blocked_transport_emits_api_error_not_invalid_params(self, capsys):
        with (
            patch(
                "get_pr_checks.assert_gh_authenticated",
                side_effect=_fail_with("GitHub is refused in this session", 2),
            ),
            pytest.raises(SystemExit) as exc,
        ):
            main(["--pull-request", "9", "--output-format", "json"])
        envelope = json.loads(capsys.readouterr().out)
        assert exc.value.code == 2
        assert envelope["Error"]["Type"] == "ApiError"
        assert envelope["Error"]["Code"] == 2

    def test_non_systemexit_failure_still_flushes_captured_stderr(self, capsys):
        def _boom(*_args, **_kwargs):
            print("partial diagnostic", file=sys.stderr)
            raise RuntimeError("boom")

        with (
            patch("get_pr_checks.assert_gh_authenticated", side_effect=_boom),
            pytest.raises(RuntimeError),
        ):
            main(["--pull-request", "9", "--output-format", "json"])
        assert capsys.readouterr().err == "partial diagnostic\n"

    def test_external_failure_maps_to_api_error(self, capsys):
        with (
            patch(
                "get_pr_checks.assert_gh_authenticated",
                side_effect=_fail_with("GitHub returned HTTP 503", 3),
            ),
            pytest.raises(SystemExit) as exc,
        ):
            main(["--pull-request", "9", "--output-format", "json"])
        envelope = json.loads(capsys.readouterr().out)
        assert exc.value.code == 3
        assert envelope["Error"]["Type"] == "ApiError"

    def test_silent_exit_gets_fallback_message(self, capsys):
        with (
            patch("get_pr_checks.assert_gh_authenticated", side_effect=SystemExit(4)),
            pytest.raises(SystemExit) as exc,
        ):
            main(["--pull-request", "9", "--output-format", "json"])
        captured = capsys.readouterr()
        envelope = json.loads(captured.out)
        assert exc.value.code == 4
        assert captured.err == ""
        assert envelope["Error"]["Message"] == "Preflight failed with exit code 4"

    def test_non_integer_exit_code_becomes_exit_1(self, capsys):
        with (
            patch(
                "get_pr_checks.assert_gh_authenticated",
                side_effect=SystemExit("boom"),
            ),
            pytest.raises(SystemExit),
        ):
            main(["--pull-request", "9", "--output-format", "json"])
        envelope = json.loads(capsys.readouterr().out)
        assert envelope["Error"]["Code"] == 1
        assert envelope["Error"]["Type"] == "General"

    def test_human_format_prints_no_envelope(self, capsys):
        with (
            patch(
                "get_pr_checks.assert_gh_authenticated",
                side_effect=_fail_with("gh is not authenticated", 4),
            ),
            pytest.raises(SystemExit) as exc,
        ):
            main(["--pull-request", "9", "--output-format", "human"])
        captured = capsys.readouterr()
        assert exc.value.code == 4
        assert captured.out == ""
        assert captured.err == "gh is not authenticated\n"

    def test_successful_preflight_forwards_stderr_and_keeps_stdout_json(self, capsys):
        rollup = _rollup_response([_check_run_node("build", "COMPLETED", "SUCCESS")])
        with (
            patch(
                "get_pr_checks.assert_gh_authenticated",
                side_effect=lambda: print("auth notice", file=sys.stderr),
            ),
            patch("get_pr_checks.resolve_repo_params", return_value=RepoInfo(owner="o", repo="r")),
            patch("get_pr_checks.gh_graphql", return_value=rollup),
        ):
            rc = main(["--pull-request", "9", "--output-format", "json"])
        captured = capsys.readouterr()
        assert rc == 0
        assert captured.err == "auth notice\n"
        assert json.loads(captured.out)["Success"] is True
