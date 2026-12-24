"""Tests for the --current-branch mode of get_pull_requests.py."""

from __future__ import annotations

import json
from unittest.mock import patch

import pytest

from scripts.github_core.api import RepoInfo
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal
from tests.test_get_pull_requests import (
    GhAuthResult,
    GhAuthStatus,
    _completed,
    _parse_envelope,
    _pr,
    main,
)


def _run_current_branch(argv, completed):
    with (
        patch(
            "get_pull_requests.check_gh_auth",
            return_value=GhAuthResult(GhAuthStatus.AUTHENTICATED),
        ),
        patch("subprocess.run", return_value=completed) as mock_run,
    ):
        rc = main(["--current-branch", *argv, "--output-format", "json"])
    return rc, mock_run


def test_returns_the_branch_pr_and_lets_gh_resolve_it(capsys):
    completed = _completed(stdout=json.dumps(_pr(7, base="release")))
    rc, mock_run = _run_current_branch([], completed)
    verify_equal(rc, 0)
    rows = _parse_envelope(capsys.readouterr().out)["Data"]["PullRequests"]
    verify_equal([(row["number"], row["base"]) for row in rows], [(7, "release")])
    # A --repo or a branch argument turns off gh's own lookup of the branch's
    # PR, which is what finds a PR whose head is a fork.
    command = mock_run.call_args[0][0]
    verify_equal(command[:3], ["gh", "pr", "view"])
    verify_equal(command[3], "--json")
    verify_equal(len(command), 5)


def test_no_pr_is_an_empty_list(capsys):
    completed = _completed(rc=1, stderr='no pull requests found for branch "feature"\n')
    rc, _ = _run_current_branch([], completed)
    verify_equal(rc, 0)
    verify_equal(_parse_envelope(capsys.readouterr().out)["Data"]["PullRequests"], [])


def test_other_failure_is_an_api_error(capsys):
    rc, _ = _run_current_branch([], _completed(rc=1, stderr="could not determine branch"))
    verify_equal(rc, 3)
    envelope = _parse_envelope(capsys.readouterr().out)
    verify_equal(envelope["Error"]["Type"], "ApiError")
    verify("could not determine branch" in envelope["Error"]["Message"])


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
def test_rejects_another_filter(extra, capsys):
    rc, mock_run = _run_current_branch(extra, _completed())
    verify_equal(rc, 2)
    mock_run.assert_not_called()
    envelope = _parse_envelope(capsys.readouterr().out)
    verify_equal(envelope["Error"]["Type"], "InvalidParams")


def test_a_filtered_list_does_not_hide_the_no_pr_text():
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
        verify_equal(main(["--output-format", "json"]), 3)
