"""Tests for the --current-branch mode of get_pull_requests.py."""

from __future__ import annotations

import json
from unittest.mock import patch

import pytest

from scripts.github_core.api import RepoInfo
from tests.test_get_pull_requests import (
    GhAuthResult,
    GhAuthStatus,
    _completed,
    _parse_envelope,
    _pr,
    main,
)


def _run_current_branch(argv, completed):
    """Run main with --current-branch and return (rc, subprocess.run mock)."""
    with (
        patch(
            "get_pull_requests.check_gh_auth",
            return_value=GhAuthResult(GhAuthStatus.AUTHENTICATED),
        ),
        patch("subprocess.run", return_value=completed) as mock_run,
    ):
        rc = main(["--current-branch", *argv, "--output-format", "json"])
    return rc, mock_run


class TestCurrentBranch:
    def test_returns_the_branch_pr_and_lets_gh_resolve_it(self, capsys):
        completed = _completed(stdout=json.dumps(_pr(7, base="release")))
        rc, mock_run = _run_current_branch([], completed)
        assert rc == 0
        rows = _parse_envelope(capsys.readouterr().out)["Data"]["PullRequests"]
        assert [(row["number"], row["base"]) for row in rows] == [(7, "release")]
        # A --repo or a branch argument turns off gh's own lookup of the branch's
        # PR, which is what finds a PR whose head is a fork.
        command = mock_run.call_args[0][0]
        assert command[:3] == ["gh", "pr", "view"]
        assert command[3] == "--json" and len(command) == 5

    def test_no_pr_is_an_empty_list(self, capsys):
        completed = _completed(rc=1, stderr='no pull requests found for branch "feature"\n')
        rc, _ = _run_current_branch([], completed)
        assert rc == 0
        assert _parse_envelope(capsys.readouterr().out)["Data"]["PullRequests"] == []

    def test_other_failure_is_an_api_error(self, capsys):
        rc, _ = _run_current_branch([], _completed(rc=1, stderr="could not determine branch"))
        assert rc == 3
        envelope = _parse_envelope(capsys.readouterr().out)
        assert envelope["Error"]["Type"] == "ApiError"
        assert "could not determine branch" in envelope["Error"]["Message"]

    @pytest.mark.parametrize(
        "extra",
        [
            ["--owner", "o"],
            ["--repo", "r"],
            ["--label", "bug"],
            ["--author", "a"],
            ["--base", "main"],
            ["--head", "feature"],
            ["--search", "x"],
            ["--state", "all"],
        ],
    )
    def test_rejects_another_filter(self, extra, capsys):
        rc, mock_run = _run_current_branch(extra, _completed())
        assert rc == 2
        mock_run.assert_not_called()
        envelope = _parse_envelope(capsys.readouterr().out)
        assert envelope["Error"]["Type"] == "InvalidParams"

    def test_a_filtered_list_does_not_hide_the_no_pr_text(self):
        """The empty-list reading belongs to --current-branch alone."""
        with (
            patch(
                "get_pull_requests.check_gh_auth",
                return_value=GhAuthResult(GhAuthStatus.AUTHENTICATED),
            ),
            patch(
                "get_pull_requests.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "subprocess.run",
                return_value=_completed(rc=1, stderr="no pull requests found"),
            ),
        ):
            assert main(["--output-format", "json"]) == 3
